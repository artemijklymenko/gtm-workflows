"""Pipeline coverage against remaining quota, stage conversion and time in stage by group."""
from collections import defaultdict
from statistics import median

from .backtest import snapshots_in_quarter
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


def coverage_series(data, quarter, quarters_per_year):
    """Coverage at each Monday of a quarter."""
    return [coverage_at(data, s, quarters_per_year) for s in snapshots_in_quarter(data, quarter)]


def stage_conversion(data, stage_order, group_by=None, cohort="in_window", exclude_sources=()):
    """Share of deals that reached each stage and then reached the next one.

    Deals still open in that stage are left out of the denominator (their outcome is not known yet).
    Returns {group: {stage: {"reached", "advanced", "open_here", "rate"}}, ...} plus the win rate of resolved deals
    under the key "win_rate" per group.
    """
    groups = defaultdict(lambda: {"stages": {s: {"reached": 0, "advanced": 0, "open_here": 0} for s in stage_order[:-1]},
                                  "won": 0, "lost": 0})
    for deal_id, d in data.deals.items():
        if d["cohort"] != cohort or d["source"] in exclude_sources:
            continue
        reached = [h[2] for h in data.history[deal_id]]
        g = groups[d[group_by] if group_by else "all"]
        for i, stage in enumerate(stage_order[:-1]):
            if stage not in reached:
                continue
            st = g["stages"][stage]
            st["reached"] += 1
            if stage_order[i + 1] in reached or "Closed Won" in reached:
                st["advanced"] += 1
            elif d["outcome"] == "open" and d["stage"] == stage:
                st["open_here"] += 1
        g["won"] += d["outcome"] == "won"
        g["lost"] += d["outcome"] == "lost"
    out = {}
    for key, g in sorted(groups.items()):
        for st in g["stages"].values():
            known = st["reached"] - st["open_here"]
            st["rate"] = st["advanced"] / known if known else None
        resolved = g["won"] + g["lost"]
        out[key] = {"stages": g["stages"], "won": g["won"], "lost": g["lost"],
                    "win_rate": g["won"] / resolved if resolved else None}
    return out


def time_in_stage_by(stays, key, min_n=1):
    """Median days of forward stays per (group, stage): {(group, stage): (median, n)}."""
    groups = defaultdict(list)
    for s in stays:
        if s["forward"]:
            groups[(s[key], s["stage"])].append(s["days"])
    return {k: (median(v), len(v)) for k, v in sorted(groups.items()) if len(v) >= min_n}
