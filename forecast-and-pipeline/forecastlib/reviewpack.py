"""Builds the content of the weekly review pack for one date. Returns plain dicts."""
from collections import defaultdict

from .flags import DEAL_FLAGS, FLAG_NAMES, OWNER_FLAGS
from .forecast import deals_due_in_quarter
from .backtest import context_sentence, horizon_context
from .pullin import bias_note, concentration, pull_in_deals
from .loader import cutoff_ts
from .outcomes import quarter_window, won_in_quarter
from .pushes import push_counts
from .quarters import quarter_bounds, quarter_of, weeks_to_quarter_end


def flag_reason(flag, deal_id, item, engine, as_of, stalled_rows, weights):
    """One plain sentence saying why the deal carries the flag."""
    cfg = engine.cfg
    if flag == "pushed":
        mine = [p for p in engine.pushes if p["deal_id"] == deal_id and p["snapshot_date"] <= as_of]
        last = mine[-1]
        return (f"pushed {len(mine)} times; last move {last['from_date']} to {last['to_date']} "
                f"({last['days']} days)")
    if flag == "stalled":
        r = next(r for r in stalled_rows if r["deal_id"] == deal_id)
        return (f"{r['days_in_stage']:.0f} days in {r['stage']} against a typical {r['typical_days']:.0f} "
                f"({r['ratio']:.1f}x)")
    if flag == "rep_record":
        info = weights["reps"][(item["owner"], item["category"])]
        return f"owner's {item['category']} deals closed in the quarter: {info['wins']} of {info['n']}"
    if flag == "late_early_stage":
        return f"expected to close {item['expected_close']} but still in {item['stage']}"
    return flag


def rep_name(data, rep_id):
    """'R10 Alina Rusu'."""
    return f"{rep_id} {data.reps[rep_id]['name']}"


def build_review(engine, as_of, prev_date, methods, backtest_rows=(), components=()):
    """Everything the pack needs for `as_of` (end of day) compared with `prev_date` (a Monday at 00:00)."""
    data, cfg = engine.data, engine.cfg
    quarter = quarter_of(as_of)
    q_start, q_end = quarter_bounds(*quarter)
    forecasts = {m: engine.forecast(as_of, m) for m in methods}
    previous = {m: engine.forecast(prev_date, m) for m in methods}
    due, stale = deals_due_in_quarter(data, as_of)
    due_prev, _ = deals_due_in_quarter(data, prev_date)
    flags = engine.flags(as_of)
    flags_prev = engine.flags(prev_date)
    weights = engine.weights(as_of)
    stalled_rows = engine.stalled(as_of)
    f_head = forecasts["team_all"]
    p_by_deal = {r["deal_id"]: r["p"] for r in forecasts["team_all"]["deals"]}
    by_id = {d["deal_id"]: d for d in due}

    inspect = []                       # Commit deals only: deal-level flags and the owner record are separate columns
    for deal_id, fl in flags.items():
        item = by_id[deal_id]
        if not fl or item["category"] != "Commit":
            continue
        rec = weights["reps"].get((item["owner"], "Commit"), {"n": 0, "wins": 0})
        inspect.append({
            "deal_id": deal_id, "owner": item["owner"], "stage": item["stage"], "category": item["category"],
            "amount": item["amount"], "expected_close": item["expected_close"], "flags": fl,
            "deal_flags": [f for f in fl if f in DEAL_FLAGS], "owner_flag": any(f in OWNER_FLAGS for f in fl),
            "owner_record": f"{rec['wins']} of {rec['n']}", "overdue_days": max((as_of - item["expected_close"]).days, 0),
            "weighted": item["amount"] * p_by_deal.get(deal_id, 0.0), "p": p_by_deal.get(deal_id, 0.0),
            "reasons": [flag_reason(f, deal_id, item, engine, as_of, stalled_rows, weights) for f in fl if f in DEAL_FLAGS]})
    inspect.sort(key=lambda r: (-r["weighted"], -len(r["flags"])))

    owners = [k for k, r in data.reps.items() if r["annual_quota_eur"]]
    reps = []
    cut = cutoff_ts(data, as_of)
    for rep in owners:
        mine = [r for r in f_head["deals"] if r["owner"] == rep]
        won = sum(d["amount"] for d in data.deals.values()
                  if d["owner"] == rep and won_in_quarter(d, quarter) and d["closed_ts"] < cut)
        quota = data.reps[rep]["annual_quota_eur"] / cfg["quarters_per_year"]
        pipeline = sum(r["amount"] for r in mine)
        info = weights["reps"].get((rep, "Commit"), {})
        bc = weights["reps"].get((rep, "Best Case"), {})
        reps.append({
            "rep": rep, "name": rep_name(data, rep), "won": won, "quota": quota, "attainment": won / quota,
            "pipeline": pipeline, "commit_eur": sum(r["amount"] for r in mine if r["category"] == "Commit"),
            "expected": sum(r["amount"] * r["p"] for r in mine), "n_due": len(mine),
            "n_flagged": sum(1 for r in mine if flags.get(r["deal_id"])),
            "commit": info, "best_case": bc,
            "coverage": pipeline / (quota - won) if quota > won else None})

    closeout = []
    for r in stalled_rows:
        if not r["stalled"]:
            continue
        deal = data.deals[r["deal_id"]]
        row = data.snapshots[as_of][r["deal_id"]]
        overdue = (as_of - row["expected_close"]).days
        if r["days_in_stage"] >= cfg["stalled"]["closeout_days"] or overdue >= cfg["stalled"]["closeout_overdue_days"]:
            closeout.append({**r, "owner": deal["owner"], "amount": row["amount"], "category": row["category"],
                             "expected_close": row["expected_close"], "overdue_days": max(overdue, 0)})
    closeout.sort(key=lambda r: -r["days_in_stage"])

    prev_ids = set(data.snapshots[prev_date])
    cur_ids = set(data.snapshots[as_of])
    start_week = cutoff_ts(data, prev_date)
    won_week = [d for d in data.deals.values() if d["outcome"] == "won" and won_in_quarter(d, quarter)
                and start_week <= d["closed_ts"] < cut]
    lost_week = [data.deals[k] for k in prev_ids - cur_ids if data.deals[k]["outcome"] == "lost"]
    pushed_week = [p for p in engine.pushes if p["snapshot_date"] == as_of]
    entered = [d for d in due if d["deal_id"] not in {x["deal_id"] for x in due_prev}]
    newly_flagged = [k for k, fl in flags.items() if fl and not flags_prev.get(k)]
    ctx = horizon_context(backtest_rows, weeks_to_quarter_end(as_of), as_of, ("raw_commit", "team_cb", "team_all"))
    note = bias_note(components, weeks_to_quarter_end(as_of), as_of)
    pi_deals = pull_in_deals(data, weights["pull_in"]["quarters"])
    return {
        "bias_note": note, "pull_in_term": forecasts["team_all_pullin"]["pull_in_term"],
        "pull_in_basis": {**concentration(pi_deals), "quarters": weights["pull_in"]["quarters"]},
        "as_of": as_of, "prev_date": prev_date, "quarter": quarter, "q_end": q_end, "weeks": weeks_to_quarter_end(as_of),
        "context": {**ctx, "sentence": context_sentence(ctx, {"raw_commit": "raw rep Commit", "team_all": "the challenge figure"})},
        "forecasts": forecasts, "previous": previous, "inspect": inspect, "reps": reps,
        "closeout": closeout, "closeout_total_stalled": sum(1 for r in stalled_rows if r["stalled"]),
        "open_total": len(stalled_rows), "stale": len(stale), "due": due, "flags": flags, "weights": weights,
        "won_week": won_week, "lost_week": lost_week, "pushed_week": pushed_week,
        "entered": entered, "newly_flagged": newly_flagged, "flag_counts": {f: sum(1 for fl in flags.values() if f in fl) for f in FLAG_NAMES}}
