"""Backtest: the forecast at every Monday of a quarter against what the quarter finally booked."""
from collections import defaultdict

from .forecast import deals_due_in_quarter
from .loader import cutoff_ts
from .outcomes import actual_bookings, won_in_quarter
from .quarters import quarter_of


def snapshots_in_quarter(data, quarter):
    """Snapshot Mondays that fall inside the quarter (the extra current-state snapshot is excluded)."""
    return [d for d in data.snapshot_dates if quarter_of(d) == quarter and d != data.current_date]


def run_backtest(engine, quarters, methods):
    """One row per (quarter, Monday, method) with the forecast, the actual and the error."""
    rows = []
    for quarter in quarters:
        actual = actual_bookings(engine.data.deals, quarter)
        finished = len(engine.weights(snapshots_in_quarter(engine.data, quarter)[0])["quarters"])
        for snap in snapshots_in_quarter(engine.data, quarter):
            for method in methods:
                f = engine.forecast(snap, method)
                err = f["expected"] - actual
                rows.append({
                    "quarter": quarter, "snapshot_date": snap, "weeks_to_end": f["weeks_to_end"],
                    "method": method, "expected": f["expected"], "low": f["low"], "high": f["high"],
                    "won_to_date": f["won_to_date"], "actual": actual, "error": err,
                    "pct_error": err / actual, "abs_pct_error": abs(err) / actual,
                    "in_range": None if f["low"] is None else f["low"] <= actual <= f["high"],
                    "history_quarters": finished})
    return rows


def summarize(rows, quarters=None):
    """Mean absolute % error, mean signed % error and range coverage per method, plus by weeks to end."""
    use = [r for r in rows if quarters is None or r["quarter"] in quarters]
    out = {}
    for method in sorted({r["method"] for r in use}):
        mine = [r for r in use if r["method"] == method]
        ranged = [r for r in mine if r["in_range"] is not None]
        by_week = defaultdict(list)
        for r in mine:
            by_week[r["weeks_to_end"]].append(r)
        out[method] = {
            "n": len(mine),
            "mape": sum(r["abs_pct_error"] for r in mine) / len(mine),
            "bias": sum(r["pct_error"] for r in mine) / len(mine),
            "mae_eur": sum(abs(r["error"]) for r in mine) / len(mine),
            "coverage": sum(r["in_range"] for r in ranged) / len(ranged) if ranged else None,
            "by_week": {w: {"mape": sum(x["abs_pct_error"] for x in v) / len(v),
                            "bias": sum(x["pct_error"] for x in v) / len(v), "n": len(v)}
                        for w, v in sorted(by_week.items(), reverse=True)}}
    return out


def late_pipeline_share(data, snapshot_date):
    """Where the rest of the quarter's final bookings came from, as seen from `snapshot_date`.

    Splits the euros won after the snapshot into: deals due this quarter at the snapshot, deals open but
    due in another quarter, and deals not yet created (not in the snapshot at all).
    """
    quarter = quarter_of(snapshot_date)
    cut = cutoff_ts(data, snapshot_date)
    due, _ = deals_due_in_quarter(data, snapshot_date)
    due_ids = {d["deal_id"] for d in due}
    out = {"due_in_quarter": 0, "open_other_quarter": 0, "not_in_pipeline": 0}
    for d in data.deals.values():
        if not won_in_quarter(d, quarter) or d["closed_ts"] < cut:
            continue
        if d["deal_id"] in due_ids:
            out["due_in_quarter"] += d["amount"]
        elif d["deal_id"] in data.snapshots[snapshot_date]:
            out["open_other_quarter"] += d["amount"]
        else:
            out["not_in_pipeline"] += d["amount"]
    return out


def horizon_context(rows, weeks, as_of, methods):
    """Past signed errors at `weeks` to go, using only quarters that ended before `as_of`.

    Returns {"quarters": [...], "by_method": {m: {"errors": {quarter: signed %}, "mean": signed %}}, "n": number of quarters}.
    """
    from .quarters import quarter_bounds
    done = sorted({r["quarter"] for r in rows if quarter_bounds(*r["quarter"])[1] < as_of})
    out = {"quarters": done, "n": len(done), "weeks": weeks, "by_method": {}}
    for m in methods:
        errs = {r["quarter"]: r["pct_error"] for r in rows if r["method"] == m and r["weeks_to_end"] == weeks and r["quarter"] in done}
        out["by_method"][m] = {"errors": errs, "mean": sum(errs.values()) / len(errs) if errs else None}
    return out


def context_sentence(ctx, labels):
    """One line: how far and in which direction each method has been off at this horizon, and on how many quarters."""
    if not ctx["n"]:
        return "There is no finished backtest quarter to compare against yet."
    parts = []
    for m, label in labels.items():
        mean = ctx["by_method"][m]["mean"]
        parts.append(f"{label} {abs(mean) * 100:.0f}% too {'high' if mean > 0 else 'low'}")
    q = "quarter" if ctx["n"] == 1 else "quarters"
    return (f"At {ctx['weeks']} weeks to go, past forecasts were off by this much on average: " + "; ".join(parts)
            + f". This rests on {ctx['n']} finished {q}, one forecast each.")
