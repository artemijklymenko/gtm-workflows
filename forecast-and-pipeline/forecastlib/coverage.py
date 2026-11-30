"""Pipeline coverage against remaining quota, stage conversion and time in stage by group."""

from .forecast import deals_due_in_quarter
from .loader import cutoff_ts
from .outcomes import closed_won_to_date
from .quarters import quarter_of, weeks_to_quarter_end


def quarterly_quota(reps, quarters_per_year, rep_id=None):
    """Quarterly quota: annual quota / 4, for one rep or for all account executives."""
    annual = [r["annual_quota_eur"] for k, r in reps.items()
              if r["annual_quota_eur"] and (rep_id is None or k == rep_id)]
    return sum(annual) / quarters_per_year


def coverage_at(data, snapshot_date, quarters_per_year, rep_id=None):
    """Coverage for the snapshot's quarter, for the team or one rep.

    Pipeline = open deals due this quarter, any category. Remaining quota = quarterly quota minus closed won so far.
    coverage = pipeline / remaining quota (None when the quota is already met).
    """
    quarter = quarter_of(snapshot_date)
    due, _ = deals_due_in_quarter(data, snapshot_date)
    due = [d for d in due if rep_id is None or d["owner"] == rep_id]
    deals = {k: v for k, v in data.deals.items() if rep_id is None or v["owner"] == rep_id}
    won = closed_won_to_date(deals, quarter, cutoff_ts(data, snapshot_date))
    quota = quarterly_quota(data.reps, quarters_per_year, rep_id)
    remaining = max(quota - won, 0)
    pipeline = sum(d["amount"] for d in due)
    strong = sum(d["amount"] for d in due if d["category"] in ("Commit", "Best Case"))
    return {"snapshot_date": snapshot_date, "weeks_to_end": weeks_to_quarter_end(snapshot_date),
            "quota": quota, "won_to_date": won, "remaining_quota": remaining, "pipeline": pipeline,
            "commit_best_case": strong, "coverage": pipeline / remaining if remaining else None,
            "coverage_commit_best_case": strong / remaining if remaining else None}
