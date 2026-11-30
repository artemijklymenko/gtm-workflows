"""Rep behaviour diagnostics: who pushes dates, and whose wins never passed through Commit."""
from collections import Counter, defaultdict
from datetime import datetime


def push_rate_by_rep(data, pushes, as_of):
    """Per owner: pushes, deal-weeks observed, pushes per 100 deal-weeks (snapshots up to `as_of`).

    A deal-week is one deal open in a snapshot that has a snapshot before it, which is the chance it had to be pushed.
    """
    dates = [d for d in data.snapshot_dates if d <= as_of]
    weeks = Counter()
    for d in dates[1:]:
        for deal_id in data.snapshots[d]:
            if deal_id in data.snapshots[dates[dates.index(d) - 1]]:
                weeks[data.deals[deal_id]["owner"]] += 1
    count = Counter(data.deals[p["deal_id"]]["owner"] for p in pushes if p["snapshot_date"] <= as_of)
    return {r: {"pushes": count[r], "deal_weeks": w, "per_100": 100 * count[r] / w} for r, w in sorted(weeks.items())}


def wins_never_in_commit(data, as_of, since):
    """Per owner: deals won between `since` and the end of `as_of`, and the share never in Commit at any snapshot.

    Uses only snapshots up to `as_of`. A high share means the rep does not commit what they close (sandbagging).
    """
    end = datetime.combine(as_of, datetime.min.time()).replace(hour=23, minute=59, second=59)
    ever = set()
    for d in data.snapshot_dates:
        if d <= as_of:
            ever |= {k for k, r in data.snapshots[d].items() if r["category"] == "Commit"}
    out = defaultdict(lambda: {"wins": 0, "never": 0})
    for deal in data.deals.values():
        if deal["outcome"] == "won" and deal["closed_ts"] and since <= deal["closed_ts"].date() and deal["closed_ts"] <= end:
            g = out[deal["owner"]]
            g["wins"] += 1
            g["never"] += deal["deal_id"] not in ever
    return {r: {**v, "share": v["never"] / v["wins"]} for r, v in sorted(out.items())}
