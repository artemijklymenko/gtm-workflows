"""The forecast for one snapshot date: closed won so far plus weighted open pipeline due this quarter.

Methods (all use only what was known at the snapshot):
  raw_commit    closed won + every open Commit deal at full value (what reps say)
  team_cb       Commit and Best Case weighted by the team rate for the category and weeks to go
  team_all      the same, plus Pipeline deals due this quarter (the challenge figure)
"""
from math import sqrt

from .loader import cutoff_ts
from .outcomes import closed_won_to_date
from .quarters import bucket_for, quarter_bounds, quarter_of, weeks_to_quarter_end

METHODS = ("raw_commit", "team_cb", "team_all")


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
    """Forecast for the snapshot's quarter. Returns a dict with won to date, expected, low, high and detail."""
    quarter = quarter_of(snapshot_date)
    cutoff = cutoff_ts(data, snapshot_date)
    won = closed_won_to_date(data.deals, quarter, cutoff)
    weeks = weeks_to_quarter_end(snapshot_date)
    bucket = bucket_for(weeks, cfg["forecast"]["horizon_buckets"])
    due, stale = deals_due_in_quarter(data, snapshot_date)
    rows, expected_open, var_bern = [], 0.0, 0.0
    by_cat = {}
    for item in due:
        p, base = deal_probability(item, method, weights, bucket)
        if method == "team_cb" and item["category"] == "Pipeline":
            continue                                  # method 2 counts only Commit and Best Case
        a = item["amount"]
        expected_open += a * p
        var_bern += a * a * p * (1 - p)
        c = by_cat.setdefault(item["category"], {"deals": 0, "amount": 0, "weighted": 0.0, "base": base})
        c["deals"] += 1
        c["amount"] += a
        c["weighted"] += a * p
        rows.append({**item, "p": p})
    result = {"snapshot_date": snapshot_date, "quarter": quarter, "method": method, "weeks_to_end": weeks,
              "won_to_date": won, "expected": won + expected_open, "open_weighted": expected_open,
              "by_category": by_cat, "deals": rows, "stale_count": len(stale),
              "overdue_count": sum(1 for r in rows if r["overdue"]), "low": None, "high": None}
    if method == "raw_commit":
        return result
    var_rate = 0.0
    for cat, c in by_cat.items():
        rate = weights["team"]["bucket"][(cat, bucket)]
        r = min(max(rate["rate"], 1e-9), 1 - 1e-9)
        n_eff = rate["n"] + cfg["forecast"]["prior_strength"]
        slope = c["weighted"] / r                    # change in expected EUR per unit change in the rate
        var_rate += (slope ** 2) * r * (1 - r) / n_eff
    sd = sqrt(var_bern + var_rate)
    z = cfg["forecast"]["range_z"]
    ceiling = won + sum(r["amount"] for r in rows)
    result.update(sd=sd, low=max(won, result["expected"] - z * sd), high=min(ceiling, result["expected"] + z * sd))
    return result
