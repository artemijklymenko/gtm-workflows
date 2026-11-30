"""Runs every analysis once and returns plain dicts that the report writers format."""
import copy
from collections import Counter, defaultdict
from datetime import date
from statistics import median

from .backtest import late_pipeline_share, run_backtest, snapshots_in_quarter, summarize
from .coverage import (coverage_at, coverage_series, quarterly_quota, stage_conversion, time_in_stage_by)
from .engine import Engine
from .forecast import METHODS, deals_due_in_quarter
from .loader import cutoff_ts
from .outcomes import actual_bookings
from .pushes import (bulk_edit_snapshots, detect_pushes, push_counts, push_rate_by_weeks, win_rate_by_push_count)
from .quarters import weeks_to_quarter_end
from .stages import completed_stays, stage_summary
from .track import commit_accuracy, finished_quarters
from .warning import (baseline_best_case, build_all_units, flag_share_per_snapshot, lead_time_distribution,
                      precision_recall)

MAIN_METHODS = ("raw_commit", "team_cb", "rep_cal_risk")


def data_checks(data, cfg):
    """Checks on the input itself. Each entry: (what was checked, result, ok)."""
    dates = data.snapshot_dates
    real = [d for d in dates if d != data.current_date]
    gaps = [(b - a).days for a, b in zip(real, real[1:]) if (b - a).days != 7]
    ids_by_snap = [set(data.snapshots[d]) for d in real]
    reappear = 0
    for deal_id in data.deals:
        idx = [i for i, s in enumerate(ids_by_snap) if deal_id in s]
        if idx and idx != list(range(idx[0], idx[-1] + 1)):
            reappear += 1
    mismatch = total = 0
    for d in real:
        cut = cutoff_ts(data, d)
        for deal_id, row in data.snapshots[d].items():
            total += 1
            stage = [h for h in data.history[deal_id] if h[0] < cut][-1][2]
            mismatch += stage != row["stage"]
    short = sum(1 for rows in data.history.values() for a, b in zip(rows, rows[1:])
                if (b[0] - a[0]).total_seconds() < 86400)
    first_not_discovery = sum(1 for rows in data.history.values() if rows[0][2] != cfg["stage_order"][0])
    amount_diff = sum(1 for k, d in data.deals.items() if data.history[k][-1][3] != d["amount"])
    last = real[-1]
    due, stale = deals_due_in_quarter(data, data.current_date or last)
    overdue_all = sum(1 for s in data.snapshots[data.current_date or last].values()
                      if s["expected_close"] < (data.current_date or last))
    return [
        ("Snapshot dates exactly 7 days apart", f"{len(gaps)} gaps in {len(real) - 1} intervals", not gaps),
        ("Deals that vanish from the snapshots and reappear", f"{reappear} of {len(data.deals)}", reappear == 0),
        ("Snapshot stage differs from stage history", f"{mismatch} of {total:,} rows", mismatch == 0),
        ("Stage stays shorter than one day", f"{short}", short == 0),
        ("Deals whose first recorded stage is not Discovery", f"{first_not_discovery}", first_not_discovery == 0),
        ("Final deal amount differs from last history amount", f"{amount_diff}", amount_diff == 0),
        ("Open deals with an expected close date already in the past (latest state)",
         f"{overdue_all} of {len(data.snapshots[data.current_date or last])}", overdue_all == 0),
        ("Open deals with an expected close before the current quarter began", f"{len(stale)}", len(stale) == 0),
    ]


def category_stickiness(data, min_snapshots=6):
    """Share of long-lived deals whose forecast category never changed while open."""
    cats = defaultdict(list)
    for d in data.snapshot_dates:
        if d == data.current_date:
            continue
        for k, r in data.snapshots[d].items():
            cats[k].append(r["category"])
    long = [v for v in cats.values() if len(v) >= min_snapshots]
    return {"deals": len(long), "never_changed": sum(1 for v in long if len(set(v)) == 1)}


def push_analysis(engine):
    """Everything for the push section."""
    data, cfg = engine.data, engine.cfg
    real = {d: s for d, s in data.snapshots.items() if d != data.current_date}
    pushes = detect_pushes(real, cfg["push"]["min_days"])
    return {"pushes": pushes, "deals_pushed": len({p["deal_id"] for p in pushes}),
            "median_days": median(p["days"] for p in pushes), "left_quarter": sum(p["left_quarter"] for p in pushes),
            "by_weeks": push_rate_by_weeks(real, pushes),
            "win_by_pushes": win_rate_by_push_count(data.deals, pushes, exclude_sources=tuple(cfg["new_business_tables_exclude"])),
            "min_move": min(p["days"] for p in detect_pushes(real, 1)),
            "bulk": [{**b, "last_week": weeks_to_quarter_end(b["snapshot_date"]) == 1}
                     for b in bulk_edit_snapshots(real, pushes, cfg["bulk_edit"]["share_of_in_quarter_deals"])]}


def stage_analysis(engine, as_of):
    """Typical stage times, overall and by size band and source."""
    cut = cutoff_ts(engine.data, as_of)
    stays = completed_stays(engine.data, cut, engine.cfg["stage_order"])
    return {"summary": stage_summary(stays), "stays": stays,
            "by_size": time_in_stage_by(stays, "size_band", 20), "by_source": time_in_stage_by(stays, "source", 20),
            "by_owner": time_in_stage_by(stays, "owner", 20)}


def backtest_analysis(engine, quarters):
    """Backtest rows, summaries, and the split of where late wins came from."""
    rows = run_backtest(engine, quarters, METHODS)
    out = {"rows": rows, "all": summarize(rows), "by_quarter": {q: summarize(rows, {q}) for q in quarters},
           "warm": summarize(rows, set(quarters[1:])), "actuals": {q: actual_bookings(engine.data.deals, q) for q in quarters}}
    share = defaultdict(lambda: Counter())
    for q in quarters:
        for s in snapshots_in_quarter(engine.data, q):
            w = late_pipeline_share(engine.data, s)
            for k, v in w.items():
                share[weeks_to_quarter_end(s)][k] += v
    out["late_share"] = {w: dict(v) for w, v in sorted(share.items(), reverse=True)}
    out["quota"] = quarterly_quota(engine.data.reps, engine.cfg["quarters_per_year"])
    return out


def sensitivity(data, cfg, quarters):
    """Re-run the backtest with one setting changed at a time. Headline numbers do not use these."""
    variants = {
        "as configured": lambda c: None,
        "weeks-to-go buckets removed (one bucket)": lambda c: c["forecast"].update(horizon_buckets=[[13, 1]]),
        "rep factor limits 0.1 to 3.0": lambda c: c["rep_calibration"].update(factor_min=0.1, factor_max=3.0),
        "prior strength 3 (data counts more)": lambda c: c["forecast"].update(prior_strength=3),
        "prior strength 30 (prior counts more)": lambda c: c["forecast"].update(prior_strength=30),
        "push threshold 3 days": lambda c: c["push"].update(min_days=3),
        "push threshold 14 days": lambda c: c["push"].update(min_days=14),
        "stalled multiplier 2.0 (first build)": lambda c: c["stalled"].update(multiplier=2.0),
    }
    out = {}
    for name, change in variants.items():
        c = copy.deepcopy(cfg)
        change(c)
        e = Engine(data, c)
        rows = run_backtest(e, quarters, ("team_cb", "rep_cal", "rep_cal_risk"))
        s = summarize(rows)
        out[name] = {m: (s[m]["mape"], s[m]["bias"]) for m in s}
    return out


def early_warning_analysis(engine, quarters):
    """Precision, recall, lift and lead times for the flags."""
    units = build_all_units(engine, quarters)
    leads = engine.cfg["flags"]["lead_weeks"]
    names = ["pushed", "stalled", "rep_record", "late_early_stage"]
    by_snap = {s: engine.flags(s) for q in quarters for s in snapshots_in_quarter(engine.data, q)}
    return {
        "units": units, "failed": sum(u["failed"] for u in units),
        "fail_types": Counter(u["fail_type"] for u in units if u["failed"]),
        "table": [precision_recall(units, L) for L in leads],
        "event_only": [precision_recall(units, L, ignore=("rep_record",)) for L in leads],
        "baseline": [baseline_best_case(units, L) for L in leads],
        "per_flag": {f: precision_recall(units, 4, flag=f) for f in names},
        "commit_only": precision_recall([u for u in units if u["top_category"] == "Commit"], 4),
        "best_case_only": precision_recall([u for u in units if u["top_category"] == "Best Case"], 4),
        "lead": lead_time_distribution(units), "lead_event": lead_time_distribution(units, ignore=("rep_record",)),
        "flag_share": flag_share_per_snapshot(by_snap),
        "by_quarter": {q: precision_recall([u for u in units if u["quarter"] == q], 4) for q in quarters},
        "risk_multipliers": {s: engine.risk(s)["multipliers"] for s in (snapshots_in_quarter(engine.data, quarters[-1])[0],)},
    }


def track_analysis(engine, as_of):
    """Category track record as of a date."""
    w = engine.weights(as_of)
    return {"weights": w, "team": commit_accuracy(w["obs"], by=None)["team"],
            "by_rep": commit_accuracy(w["obs"]), "by_quarter": commit_accuracy(w["obs"], by="quarter"),
            "best_case_by_rep": commit_accuracy(w["obs"], "Best Case"),
            "best_case_team": commit_accuracy(w["obs"], "Best Case", by=None)["team"]}


def coverage_analysis(engine, quarters):
    """Coverage by week for each quarter, with the quarter's final attainment."""
    q = engine.cfg["quarters_per_year"]
    out = {}
    for quarter in quarters:
        series = coverage_series(engine.data, quarter, q)
        final = actual_bookings(engine.data.deals, quarter)
        out[quarter] = {"series": series, "final": final, "quota": series[0]["quota"]}
    return out


def conversion_analysis(engine):
    """Stage conversion overall and by source and segment."""
    order = engine.cfg["stage_order"] + ["Closed Won"]
    skip = tuple(engine.cfg["new_business_tables_exclude"])
    return {"all": stage_conversion(engine.data, order, exclude_sources=skip)["all"],
            "source": stage_conversion(engine.data, order, "source"),
            "segment": stage_conversion(engine.data, order, "segment", exclude_sources=skip)}
