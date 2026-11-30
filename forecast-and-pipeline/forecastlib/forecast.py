"""The forecast for one snapshot date: closed won so far plus weighted open pipeline due this quarter.

Methods (all use only what was known at the snapshot):
  raw_commit    closed won + every open Commit deal at full value (what reps say)
  team_cb       Commit and Best Case weighted by the team rate for the category and weeks to go
  team_all      the same, plus Pipeline deals due this quarter (the challenge figure)
  team_all_pullin  team_all plus a team-level pull-in term: open deals dated after the quarter, times the share of such
                   deals that closed inside the quarter in earlier finished quarters at this horizon (optional fourth line)
"""
from .loader import cutoff_ts
from .outcomes import closed_won_to_date
from .quarters import bucket_for, quarter_bounds, quarter_of, weeks_to_quarter_end

METHODS = ("raw_commit", "team_cb", "team_all", "team_all_pullin")
MAIN_METHODS = METHODS[:3]          # the three methods the packs show; the fourth is a disclosed bias note


def deals_due_in_quarter(data, snapshot_date):
    """Open deals in the snapshot whose expected close date falls inside the snapshot's quarter.

    Deals with an expected date earlier than the snapshot date but inside the quarter are included
    (overdue) and marked. Deals with an expected date before the quarter began are stale and returned
    separately.
    """
    start, end = quarter_bounds(*quarter_of(snapshot_date))
    due, stale = [], []
    for deal_id, row in data.snapshots[snapshot_date].items():
        item = {"deal_id": deal_id, **row, "owner": data.deals[deal_id]["owner"],
                "overdue": row["expected_close"] < snapshot_date}
        if start <= row["expected_close"] <= end:
            due.append(item)
        elif row["expected_close"] < start:
            stale.append(item)
    return due, stale


def dated_after_quarter(data, snapshot_date):
    """Open deals in the snapshot whose expected close date is after the end of the snapshot's quarter."""
    _, end = quarter_bounds(*quarter_of(snapshot_date))
    return [{"deal_id": k, **row, "owner": data.deals[k]["owner"]}
            for k, row in data.snapshots[snapshot_date].items() if row["expected_close"] > end]


def deal_probability(item, method, weights, bucket):
    """Chance this deal closes won inside the quarter under `method`, and the team rate it came from.

    Returns (probability, base_team_rate).
    """
    cat = item["category"]
    if method == "raw_commit":
        return (1.0 if cat == "Commit" else 0.0), 1.0
    if method == "team_cb" and cat == "Pipeline":
        return 0.0, 0.0
    base = weights["team"]["bucket"][(cat, bucket)]["rate"]
    return min(max(base, 0.0), 1.0), base


def forecast_at(data, snapshot_date, method, weights, cfg):
    """Forecast for the snapshot's quarter. Returns a dict with won to date, expected and detail. There is no range."""
    quarter = quarter_of(snapshot_date)
    cutoff = cutoff_ts(data, snapshot_date)
    won = closed_won_to_date(data.deals, quarter, cutoff)
    weeks = weeks_to_quarter_end(snapshot_date)
    bucket = bucket_for(weeks, cfg["forecast"]["horizon_buckets"])
    due, stale = deals_due_in_quarter(data, snapshot_date)
    rows, expected_open = [], 0.0
    by_cat = {}
    for item in due:
        p, base = deal_probability(item, method, weights, bucket)
        if method == "team_cb" and item["category"] == "Pipeline":
            continue                                  # method 2 counts only Commit and Best Case
        a = item["amount"]
        expected_open += a * p
        c = by_cat.setdefault(item["category"], {"deals": 0, "amount": 0, "weighted": 0.0, "base": base})
        c["deals"] += 1
        c["amount"] += a
        c["weighted"] += a * p
        rows.append({**item, "p": p})
    pull_in_term = 0.0
    if method == "team_all_pullin":
        rate = weights["pull_in"]["bucket"][bucket_for(weeks, cfg["forecast"]["pull_in_buckets"])]["rate"]
        pull_in_term = rate * sum(r["amount"] for r in dated_after_quarter(data, snapshot_date))
    result = {"snapshot_date": snapshot_date, "quarter": quarter, "method": method, "weeks_to_end": weeks,
              "won_to_date": won, "expected": won + expected_open + pull_in_term, "open_weighted": expected_open,
              "pull_in_term": pull_in_term,
              "by_category": by_cat, "deals": rows, "stale_count": len(stale),
              "overdue_count": sum(1 for r in rows if r["overdue"])}
    return result
