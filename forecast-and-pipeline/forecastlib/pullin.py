"""Pull-ins: deals that were open and dated after the quarter, yet closed won inside it.

This module has three jobs.
  1. Split a quarter's late wins by where the deal stood on a given Monday (decompose).
  2. Estimate a team-level pull-in rate from finished quarters only (pull_in_rates).
  3. Describe who the pull-ins came from (pull_in_deals, by owner in reps.py).
"""
from collections import defaultdict

from .backtest import snapshots_in_quarter
from .forecast import MAIN_METHODS, deals_due_in_quarter
from .loader import cutoff_ts
from .outcomes import won_in_quarter
from .quarters import bucket_for, quarter_bounds, quarter_of, weeks_to_quarter_end
from .track import finished_quarters

COUNTED = {"raw_commit": ("Commit",), "team_cb": ("Commit", "Best Case"),
           "team_all": ("Commit", "Best Case", "Pipeline"), "team_all_pullin": ("Commit", "Best Case", "Pipeline")}


def late_wins(data, snapshot_date):
    """Euros won in the snapshot's quarter after the snapshot, split by where the deal stood on that Monday.

    due[category]   open and due inside the quarter (overdue deals included)
    pull_in         open but dated outside the quarter
    new             not in the snapshot at all (created later)
    """
    quarter = quarter_of(snapshot_date)
    cut = cutoff_ts(data, snapshot_date)
    due, _ = deals_due_in_quarter(data, snapshot_date)
    due_cat = {d["deal_id"]: d["category"] for d in due}
    out = {"due": defaultdict(int), "pull_in": 0, "new": 0}
    for d in data.deals.values():
        if not won_in_quarter(d, quarter) or d["closed_ts"] < cut:
            continue
        if d["deal_id"] in due_cat:
            out["due"][due_cat[d["deal_id"]]] += d["amount"]
        elif d["deal_id"] in data.snapshots[snapshot_date]:
            out["pull_in"] += d["amount"]
        else:
            out["new"] += d["amount"]
    out["due"] = dict(out["due"])
    return out


def decompose(data, snapshot_date, forecast, method):
    """Where a forecast's error came from, in euros. The four parts add up to expected minus actual.

    weighting   what the method counted minus what the counted deals actually won
    ignored     minus wins from deals due in the quarter in categories the method does not count
    pull_in     minus wins from open deals dated outside the quarter, plus the method's own pull-in term
    new         minus wins from deals created after the Monday
    """
    lw = late_wins(data, snapshot_date)
    counted = COUNTED[method]
    won_counted = sum(v for c, v in lw["due"].items() if c in counted)
    ignored = sum(v for c, v in lw["due"].items() if c not in counted)
    parts = {"weighting": forecast["open_weighted"] - won_counted, "ignored": -ignored,
             "pull_in": forecast["pull_in_term"] - lw["pull_in"], "new": -lw["new"]}
    later = sum(lw["due"].values()) + lw["pull_in"] + lw["new"]
    actual = forecast["won_to_date"] + later
    return {"actual": actual, "later": lw, "parts": parts, "error": sum(parts.values()),
            "won_to_date": forecast["won_to_date"]}


def pull_in_rates(data, as_of, buckets):
    """Team-level pull-in rate by weeks-to-go bucket, from quarters that finished before `as_of` only.

    On each Monday of a finished quarter: open deals dated after the quarter end, and how many of them closed won
    inside the quarter after that Monday. The rate is pooled over the bucket: pulled / open deal-Mondays.
    Also returns how many distinct deals the rate rests on, and their euros.
    """
    finished = finished_quarters(data, as_of)
    out = {"bucket": {}, "quarters": finished}
    acc = {b: {"obs": 0, "pulled": 0, "deals": set(), "eur": 0} for b in range(len(buckets))}
    for q in finished:
        _, q_end = quarter_bounds(*q)
        for snap in snapshots_in_quarter(data, q):
            b = bucket_for(weeks_to_quarter_end(snap), buckets)
            cut = cutoff_ts(data, snap)
            for deal_id, row in data.snapshots[snap].items():
                if row["expected_close"] <= q_end:
                    continue
                acc[b]["obs"] += 1
                d = data.deals[deal_id]
                if won_in_quarter(d, q) and d["closed_ts"] >= cut:
                    acc[b]["pulled"] += 1
                    if (deal_id, q) not in acc[b]["deals"]:
                        acc[b]["deals"].add((deal_id, q))
                        acc[b]["eur"] += d["amount"]
    for b, a in acc.items():
        out["bucket"][b] = {"rate": a["pulled"] / a["obs"] if a["obs"] else 0.0, "obs": a["obs"], "pulled": a["pulled"],
                            "deals": len(a["deals"]), "eur": a["eur"]}
    return out


def pull_in_deals(data, quarters):
    """Deals that closed won inside a quarter although their last recorded date before closing was after the quarter end.

    One row per (deal, quarter): owner, amount, the date they carried, and how many days after quarter end it was.
    """
    rows = []
    for q in quarters:
        _, q_end = quarter_bounds(*q)
        snaps = snapshots_in_quarter(data, q)
        for deal in data.deals.values():
            if not won_in_quarter(deal, q):
                continue
            seen = [(s, data.snapshots[s][deal["deal_id"]]) for s in snaps if deal["deal_id"] in data.snapshots[s]]
            if not seen:
                continue
            last_snap, row = seen[-1]
            if row["expected_close"] > q_end:
                rows.append({"deal_id": deal["deal_id"], "quarter": q, "owner": deal["owner"], "amount": deal["amount"],
                             "dated": row["expected_close"], "days_after": (row["expected_close"] - q_end).days,
                             "last_snapshot": last_snap, "closed": deal["closed_ts"]})
    return rows


def bias_components(data, engine, quarters, methods):
    """For every method: decomposition at every Monday of the quarters. Returns rows and per-method means (share of actual)."""
    rows = []
    for q in quarters:
        for snap in snapshots_in_quarter(data, q):
            for m in methods:
                dec = decompose(data, snap, engine.forecast(snap, m), m)
                rows.append({"quarter": q, "snapshot_date": snap, "weeks": weeks_to_quarter_end(snap), "method": m, **dec})
    return rows


def mean_parts(rows, method, weeks=None, quarter=None):
    """Mean of each part as a share of final bookings, for one method (optionally one horizon or one quarter)."""
    use = [r for r in rows if r["method"] == method and (weeks is None or r["weeks"] == weeks) and (quarter is None or r["quarter"] == quarter)]
    n = len(use)
    out = {k: sum(r["parts"][k] / r["actual"] for r in use) / n for k in ("weighting", "ignored", "pull_in", "new")}
    out["total"] = sum(r["error"] / r["actual"] for r in use) / n
    out["n"] = n
    return out


def late_wins_shares(rows, weeks, quarter=None):
    """Mean share of final bookings by source at a horizon: already won, (a) due, (b) pull-ins, (c) not yet created."""
    use = [r for r in rows if r["method"] == "team_all" and r["weeks"] == weeks and (quarter is None or r["quarter"] == quarter)]
    n = len(use)
    f = lambda g: sum(g(r) / r["actual"] for r in use) / n
    return {"won": f(lambda r: r["won_to_date"]), "due": f(lambda r: sum(r["later"]["due"].values())),
            "pull_in": f(lambda r: r["later"]["pull_in"]), "new": f(lambda r: r["later"]["new"])}


def concentration(deals, top=3):
    """Count, euros and the share of euros carried by the `top` largest deals."""
    eur = sorted((d["amount"] for d in deals), reverse=True)
    total = sum(eur)
    return {"deals": len(eur), "eur": total, "top_n": min(top, len(eur)), "top_eur": sum(eur[:top]),
            "top_share": sum(eur[:top]) / total if total else None}


def bias_note(rows, weeks, as_of):
    """The disclosed bias of the weighted figure at this horizon, from quarters finished before `as_of` only.

    Returns the numbers and one sentence. The pull-in share is the pull-in part of the mean error divided by the mean error.
    """
    done = sorted({r["quarter"] for r in rows if quarter_bounds(*r["quarter"])[1] < as_of})
    use = [r for r in rows if r["method"] == "team_all" and r["weeks"] == weeks and r["quarter"] in done]
    n = len(use)
    if not n:
        return {"n": 0, "sentence": "There is no finished backtest quarter to measure the weighted figure's bias against yet."}
    mean = sum(r["error"] / r["actual"] for r in use) / n
    pull = sum(r["parts"]["pull_in"] / r["actual"] for r in use) / n
    low = sum(1 for r in use if r["error"] < 0)
    out = {"n": n, "low_quarters": low, "mean": mean, "pull_in_part": pull, "share": pull / mean if mean else None}
    if mean < 0 and out["share"] is not None and out["share"] > 1:
        out["sentence"] = (f"The weighted figure has run about {abs(mean) * 100:.0f}% low at this horizon, in {low} of {n} finished quarters. "
                           f"Deals dated after the quarter that closed inside it anyway (pull-ins) were {abs(pull) * 100:.0f}% of final bookings, "
                           "more than the whole gap: weighting of dated deals ran high and offset part of it.")
    elif mean < 0 and out["share"] is not None:
        out["sentence"] = (f"The weighted figure has run about {abs(mean) * 100:.0f}% low at this horizon, in {low} of {n} finished quarters. "
                           f"About {out['share'] * 100:.0f}% of that gap is deals dated after the quarter that closed inside it anyway (pull-ins).")
    else:
        out["sentence"] = (f"At this horizon the weighted figure has run {abs(mean) * 100:.0f}% {'low' if mean < 0 else 'high'} on average, "
                           f"low in {low} of {n} finished quarters.")
    return out
