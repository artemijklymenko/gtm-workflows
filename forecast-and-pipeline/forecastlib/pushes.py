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
