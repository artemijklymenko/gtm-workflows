"""Push detection: expected close date moved later between two consecutive snapshots."""
from collections import Counter, defaultdict

from .quarters import quarter_of, weeks_to_quarter_end


def detect_pushes(snapshots, min_days):
    """Every push, found by comparing each snapshot with the one before it.

    A push is an expected close date moved later by `min_days` or more for a deal that is
    open in both snapshots. A deal that is new in a snapshot cannot be pushed in it.
    """
    dates = sorted(snapshots)
    pushes = []
    for prev, cur in zip(dates, dates[1:]):
        for deal_id, row in snapshots[cur].items():
            before = snapshots[prev].get(deal_id)
            if before is None:
                continue
            moved = (row["expected_close"] - before["expected_close"]).days
            if moved >= min_days:
                pushes.append({
                    "deal_id": deal_id, "snapshot_date": cur, "from_date": before["expected_close"],
                    "to_date": row["expected_close"], "days": moved,
                    "weeks_to_end": weeks_to_quarter_end(cur),
                    "left_quarter": quarter_of(row["expected_close"]) != quarter_of(before["expected_close"]),
                    "was_in_quarter": quarter_of(before["expected_close"]) == quarter_of(cur),
                    "category": row["category"]})
    return pushes


def push_counts(pushes, as_of=None):
    """Pushes per deal, using only pushes seen on or before `as_of` (all if None)."""
    return Counter(p["deal_id"] for p in pushes if as_of is None or p["snapshot_date"] <= as_of)


def push_rate_by_weeks(snapshots, pushes):
    """For deals that were due in the snapshot's own quarter, pushes and push rate by weeks to quarter end.

    Rate = pushes of in-quarter deals / in-quarter deal observations (deals open in two consecutive snapshots).
    Returns {weeks: {"pushes", "observations", "rate"}}.
    """
    dates = sorted(snapshots)
    obs = Counter()
    for prev, cur in zip(dates, dates[1:]):
        for deal_id in snapshots[cur]:
            before = snapshots[prev].get(deal_id)
            if before is not None and quarter_of(before["expected_close"]) == quarter_of(cur):
                obs[weeks_to_quarter_end(cur)] += 1
    counted = Counter(p["weeks_to_end"] for p in pushes if p["was_in_quarter"])
    return {w: {"pushes": counted[w], "observations": obs[w],
                "rate": counted[w] / obs[w] if obs[w] else None} for w in sorted(obs, reverse=True)}


def bulk_edit_snapshots(snapshots, pushes, share):
    """Snapshots where at least `share` of the in-quarter deals were pushed in one week."""
    dates = sorted(snapshots)
    by_date = defaultdict(int)
    for p in pushes:
        if p["was_in_quarter"]:
            by_date[p["snapshot_date"]] += 1
    out = []
    for prev, cur in zip(dates, dates[1:]):
        base = sum(1 for k, r in snapshots[prev].items()
                   if k in snapshots[cur] and quarter_of(r["expected_close"]) == quarter_of(cur))
        if base and by_date[cur] / base >= share:
            out.append({"snapshot_date": cur, "pushed": by_date[cur], "in_quarter_deals": base,
                        "share": by_date[cur] / base})
    return out


def win_rate_by_push_count(deals, pushes, cap=3, cohort="in_window", exclude_sources=()):
    """Win rate of resolved deals by total pushes before they closed (0, 1, 2, ... cap or more).

    Only `cohort` deals are used because pushes before the first snapshot are not observed for older deals.
    Deals from `exclude_sources` (expansion, in this build) are left out: they win far more often and are pushed less.
    Caveat: a deal that stays open longer has more weeks in which to be pushed.
    Returns {bucket: {"deals", "won", "win_rate"}} with bucket an int (cap means cap or more).
    """
    counts = push_counts(pushes)
    out = defaultdict(lambda: {"deals": 0, "won": 0})
    for d in deals.values():
        if d["cohort"] != cohort or d["outcome"] == "open" or d["source"] in exclude_sources:
            continue
        b = min(counts.get(d["deal_id"], 0), cap)
        out[b]["deals"] += 1
        out[b]["won"] += d["outcome"] == "won"
    return {b: {**v, "win_rate": v["won"] / v["deals"]} for b, v in sorted(out.items())}
