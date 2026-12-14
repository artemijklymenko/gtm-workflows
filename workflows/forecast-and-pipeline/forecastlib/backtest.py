"""Backtest: the forecast at every Monday of a quarter against what the quarter finally booked."""
from collections import defaultdict

from .outcomes import actual_bookings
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
                    "method": method, "expected": f["expected"],
                    "won_to_date": f["won_to_date"], "actual": actual, "error": err,
                    "pct_error": err / actual, "abs_pct_error": abs(err) / actual,
                    "history_quarters": finished})
    return rows


def summarize(rows, quarters=None):
    """Mean absolute % error and mean signed % error per method, plus by weeks to end."""
    use = [r for r in rows if quarters is None or r["quarter"] in quarters]
    out = {}
    for method in sorted({r["method"] for r in use}):
        mine = [r for r in use if r["method"] == method]
        by_week = defaultdict(list)
        for r in mine:
            by_week[r["weeks_to_end"]].append(r)
        out[method] = {
            "n": len(mine),
            "mape": sum(r["abs_pct_error"] for r in mine) / len(mine),
            "bias": sum(r["pct_error"] for r in mine) / len(mine),
            "mae_eur": sum(abs(r["error"]) for r in mine) / len(mine),
            "by_week": {w: {"mape": sum(x["abs_pct_error"] for x in v) / len(v),
                            "bias": sum(x["pct_error"] for x in v) / len(v), "n": len(v)}
                        for w, v in sorted(by_week.items(), reverse=True)}}
    return out


def horizon_context(rows, weeks, as_of, methods):
    """Past signed errors at `weeks` to go, using only quarters that ended before `as_of`.

    Returns {"quarters": [...], "by_method": {m: {"errors": {quarter: signed %}, "mean": signed %}}, "n": number of quarters}.
    """
    from .quarters import quarter_bounds
    done = sorted({r["quarter"] for r in rows if quarter_bounds(*r["quarter"])[1] < as_of and r["weeks_to_end"] == weeks})   # a missing week leaves that quarter out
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
