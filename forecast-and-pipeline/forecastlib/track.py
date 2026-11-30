"""Forecast-category track record: how often deals in each category closed won in the same quarter.

An observation is one deal, in one finished quarter, in one category. "Ever in Commit" means the deal
was in Commit at some snapshot of that quarter while its expected close date was inside that quarter.
Only quarters that ended before the as-of date are used, so nothing looks ahead.
"""
from collections import defaultdict

from .outcomes import won_in_quarter
from .quarters import bucket_for, quarter_bounds, quarter_of, weeks_to_quarter_end


def finished_quarters(data, as_of_date):
    """Quarters that have at least one snapshot and ended before `as_of_date`."""
    quarters = {quarter_of(d) for d in data.snapshot_dates}
    return sorted(q for q in quarters if quarter_bounds(*q)[1] < as_of_date)


def build_observations(data, as_of_date, categories, buckets):
    """One row per (deal, finished quarter, bucket) and one per (deal, finished quarter, all weeks).

    `categories` is ordered highest first, for example [Commit, Best Case, Pipeline]. When a deal sits in
    several categories inside a bucket, the highest counts. bucket is the bucket index, or None for the whole quarter.
    """
    rank = {c: i for i, c in enumerate(categories)}
    finished = set(finished_quarters(data, as_of_date))
    best = {}      # (deal, quarter, bucket) -> best category
    for snap_date in data.snapshot_dates:
        quarter = quarter_of(snap_date)
        if quarter not in finished:
            continue
        b = bucket_for(weeks_to_quarter_end(snap_date), buckets)
        for deal_id, row in data.snapshots[snap_date].items():
            if row["category"] not in rank or quarter_of(row["expected_close"]) != quarter:
                continue
            for key in ((deal_id, quarter, b), (deal_id, quarter, None)):
                if key not in best or rank[row["category"]] < rank[best[key]]:
                    best[key] = row["category"]
    return [{"deal_id": d, "quarter": q, "bucket": b, "category": c, "owner": data.deals[d]["owner"],
             "amount": data.deals[d]["amount"], "won": won_in_quarter(data.deals[d], q)}
            for (d, q, b), c in best.items()]


def _count(obs, **match):
    rows = [o for o in obs if all(o[k] == v for k, v in match.items())]
    return len(rows), sum(o["won"] for o in rows)


def shrink(wins, n, parent_rate, strength):
    """Blend an observed rate with a parent rate: (wins + strength x parent) / (n + strength)."""
    return (wins + strength * parent_rate) / (n + strength)


def team_rates(obs, categories, buckets, fc_cfg):
    """Team win rates. Each layer starts from the one above and moves toward the data as samples grow.

    Returns {"all": {category: {rate, n, wins}}, "bucket": {(category, bucket_index): {rate, n, wins}}}.
    """
    k = fc_cfg["prior_strength"]
    out = {"all": {}, "bucket": {}}
    for c in categories:
        n, w = _count(obs, category=c, bucket=None)
        r_all = shrink(w, n, fc_cfg["priors"][c], k)
        out["all"][c] = {"rate": r_all, "n": n, "wins": w}
        for b in range(len(buckets)):
            nb, wb = _count(obs, category=c, bucket=b)
            out["bucket"][(c, b)] = {"rate": shrink(wb, nb, r_all, k), "n": nb, "wins": wb}
    return out


def rep_factors(obs, team, categories, owners, rc_cfg):
    """Rep calibration factor per (rep, category) = shrunk rep rate / team rate, clipped.

    A rep with fewer than min_deals deals in the category gets factor 1.0 (the team rate).
    """
    out = {}
    for rep in owners:
        for c in categories:
            n, w = _count(obs, owner=rep, category=c, bucket=None)
            team_rate = team["all"][c]["rate"]
            if n < rc_cfg["min_deals"]:
                out[(rep, c)] = {"factor": 1.0, "n": n, "wins": w, "raw_rate": w / n if n else None,
                                 "rep_rate": None, "fallback": True}
                continue
            rep_rate = shrink(w, n, team_rate, rc_cfg["strength"])
            factor = min(max(rep_rate / team_rate, rc_cfg["factor_min"]), rc_cfg["factor_max"])
            out[(rep, c)] = {"factor": factor, "n": n, "wins": w, "raw_rate": w / n,
                             "rep_rate": rep_rate, "fallback": False}
    return out


def fit_weights(data, as_of_date, cfg):
    """Everything learned from quarters that finished before `as_of_date`."""
    cats = cfg["forecast"]["all_categories"]
    buckets = cfg["forecast"]["horizon_buckets"]
    obs = build_observations(data, as_of_date, cats, buckets)
    team = team_rates(obs, cats, buckets, cfg["forecast"])
    owners = sorted({o["owner"] for o in obs})
    reps = rep_factors(obs, team, cats, owners, cfg["rep_calibration"])
    return {"obs": obs, "team": team, "reps": reps, "quarters": finished_quarters(data, as_of_date)}


def commit_accuracy(obs, category="Commit", by="owner"):
    """Per-deal and per-euro share of `category` deals that closed won in the quarter they were in.

    `by` is 'owner', 'quarter' or None for the team. Uses whole-quarter observations (bucket None).
    """
    groups = defaultdict(lambda: {"deals": 0, "won": 0, "eur": 0, "eur_won": 0})
    for o in obs:
        if o["bucket"] is not None or o["category"] != category:
            continue
        g = groups[o[by] if by else "team"]
        g["deals"] += 1
        g["won"] += o["won"]
        g["eur"] += o["amount"]
        g["eur_won"] += o["amount"] * o["won"]
    return {k: {**v, "rate": v["won"] / v["deals"], "eur_rate": v["eur_won"] / v["eur"]}
            for k, v in sorted(groups.items())}
