"""Backtest of the health score: what band was a customer in before a churn, downgrade or renewal.

Scores come from health.score_all, which only reads rows up to each month, so there is no lookahead.
"""
import random
import statistics
from bisect import bisect_left, bisect_right
from datetime import date


def add_months(month, n):
    """Month string 'YYYY-MM-01' shifted by n months (n may be negative)."""
    idx = int(month[:4]) * 12 + int(month[5:7]) - 1 + n
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}-01"


def month_of(date_str):
    """'YYYY-MM-DD' -> 'YYYY-MM-01'."""
    return date_str[:7] + "-01"


def event_customers(customers):
    """Customers that churned or downgraded, with the month of the event."""
    return [(cid, month_of(c["churn_or_downgrade_date"]), c["status"])
            for cid, c in customers.items() if c["status"] in ("churned", "downgraded")]


def renewal_points(customers, as_of_date):
    """Active customers that passed at least one renewal date, with the month of the latest one.

    The previous renewal is the next renewal date minus one term. It only counts if it is later than
    the contract start (otherwise it is the start itself, not a renewal).
    """
    out = []
    for cid, c in customers.items():
        if c["status"] != "active":
            continue
        term = int(c["contract_term_months"])
        nxt = c["renewal_date"]
        prev_idx = int(nxt[:4]) * 12 + int(nxt[5:7]) - 1 - term
        prev = f"{prev_idx // 12:04d}-{prev_idx % 12 + 1:02d}-{nxt[8:10]}"
        if prev > c["contract_start_date"] and prev <= as_of_date:
            out.append((cid, month_of(prev), "renewed"))
    return out


def is_flagged(result, flagged_bands):
    """Looser test: amber or red band."""
    return result["band"] in flagged_bands


def usable(result):
    """A scored month that has a band: it exists and the customer was not too new to score."""
    return result is not None and not result.get("too_new")


def alert_levels(result, flagged_bands):
    """(red, flagged, any_alert) for one scored month. any_alert also counts the silent decline flag."""
    red = result["band"] == "red"
    flagged = is_flagged(result, flagged_bands)
    return red, flagged, flagged or result["silent_decline"]


def rates_at_lead(points, scores, k, flagged_bands, lookup=None):
    """Band shares k months before each point. lookup {(customer, month): band} replaces the stored band."""
    n_total, n_obs, red, flagged, anyalert = len(points), 0, 0, 0, 0
    for cid, m, _ in points:
        res = scores.get(cid, {}).get(add_months(m, -k))
        if not usable(res):
            continue
        band = lookup[(cid, add_months(m, -k))] if lookup else res["band"]
        n_obs += 1
        red += band == "red"
        flagged += band in flagged_bands
        anyalert += (band in flagged_bands) or (lookup is None and res["silent_decline"])
    return {"k": k, "n_total": n_total, "n_observed": n_obs, "red": red,
            "red_rate": red / n_obs if n_obs else None,
            "flagged": flagged, "flagged_rate": flagged / n_obs if n_obs else None,
            "any_alert": anyalert, "any_alert_rate": anyalert / n_obs if n_obs else None}


def lead_times(events, scores, lookback, lookup=None):
    """For each event, how many months before it the customer first turned red (within the lookback)."""
    leads, with_history = [], 0
    for cid, m, _ in events:
        window = [(k, scores.get(cid, {}).get(add_months(m, -k))) for k in range(lookback, 0, -1)]
        window = [(k, r) for k, r in window if usable(r)]
        if not window:
            continue
        with_history += 1
        for k, r in window:  # largest k first, so the first red is the earliest warning
            band = lookup[(cid, add_months(m, -k))] if lookup else r["band"]
            if band == "red":
                leads.append(k)
                break
    return {"events_with_history": with_history, "events_with_red": len(leads), "leads": leads,
            "median_lead": statistics.median(leads) if leads else None,
            "mean_lead": sum(leads) / len(leads) if leads else None}


def auc(positive_scores, negative_scores):
    """Chance that a random event score is lower (worse) than a random non-event score. Ties count half."""
    if not positive_scores or not negative_scores:
        return None
    neg = sorted(negative_scores)
    wins = 0.0
    for p in positive_scores:
        lo, hi = bisect_left(neg, p), bisect_right(neg, p)
        wins += (len(neg) - hi) + 0.5 * (hi - lo)
    return wins / (len(positive_scores) * len(neg))


METHODS = ("composite", "usage", "usage_trend")


def method_score(res, method, comps_cfg):
    """Score of one scored month under one method. Lower is worse for all three.

    composite: the health score. usage: the usage share component. usage_trend: usage share and trend
    components with the composite's own weights, rescaled to add up to 1.
    """
    if method == "composite":
        return res["score"]
    c = res["components"]
    if method == "usage":
        return c["usage_share"]
    wu, wt = comps_cfg["usage_share"]["weight"], comps_cfg["usage_trend"]["weight"]
    return (wu * c["usage_share"] + wt * c["usage_trend"]) / (wu + wt)


def expanding_baseline(scores, method, comps_cfg, flagged_bands):
    """Bands for a baseline that raises exactly as many alerts as the composite, with no lookahead.

    Rows are the scored months that have a band (not too new). Going month by month, the red cut point is
    the baseline score that leaves as many rows below it as the composite has red so far, counting only rows
    up to and including the month being scored. The amber-or-red cut point works the same way. A row is
    judged with the cut points known at its own month, never with later months.
    Returns {(customer, month): band}.
    """
    rows = {}
    for cid, by_month in scores.items():
        for m, r in by_month.items():
            if not r.get("too_new"):
                rows.setdefault(m, []).append((cid, r))
    seen, red_n, flag_n, out = [], 0, 0, {}
    for m in sorted(rows):
        batch = rows[m]
        seen += [method_score(r, method, comps_cfg) for _, r in batch]
        red_n += sum(r["band"] == "red" for _, r in batch)
        flag_n += sum(r["band"] in flagged_bands for _, r in batch)
        s = sorted(seen)
        red_cut = s[red_n] if red_n < len(s) else float("inf")
        flag_cut = s[flag_n] if flag_n < len(s) else float("inf")
        for cid, r in batch:
            v = method_score(r, method, comps_cfg)
            out[(cid, m)] = "red" if v < red_cut else ("amber" if v < flag_cut else "green")
    return out


def bootstrap_auc(pos, neg, n_boot=1000, seed=0):
    """AUC per method with a 95% bootstrap interval, resampling customers (not rows).

    pos and neg are {method: {customer_id: [scores]}}. The same resampled customers are used for every
    method in a round, so differences between methods can be compared. Returns
    {method: (auc, low, high)} plus the composite-minus-usage_trend difference as 'diff'.
    """
    rng = random.Random(seed)
    methods = list(pos)
    pos_ids, neg_ids = sorted(pos[methods[0]]), sorted(neg[methods[0]])

    def point(p_ids, n_ids, m):
        return auc([x for c in p_ids for x in pos[m][c]], [x for c in n_ids for x in neg[m][c]])
    draws = {m: [] for m in methods}
    diffs = []
    for _ in range(n_boot):
        p_ids = [rng.choice(pos_ids) for _ in pos_ids]
        n_ids = [rng.choice(neg_ids) for _ in neg_ids]
        vals = {m: point(p_ids, n_ids, m) for m in methods}
        for m in methods:
            draws[m].append(vals[m])
        diffs.append(vals["composite"] - vals["usage_trend"])

    def band(v):
        v = sorted(v)
        return v[int(0.025 * len(v))], v[int(0.975 * len(v)) - 1]
    out = {m: (point(pos_ids, neg_ids, m),) + band(draws[m]) for m in methods}
    out["diff"] = (out["composite"][0] - out["usage_trend"][0],) + band(diffs)
    return out


def months_apart(earlier, later):
    """Whole months from one 'YYYY-MM-01' string to a later one."""
    return (int(later[:4]) - int(earlier[:4])) * 12 + int(later[5:7]) - int(earlier[5:7])


def alert_volume(scores, customers, events, renewals, horizon=3):
    """What a CSM team would face: how many customers are red each month, and how the red ones ended.

    red per month and new reds per month are counted over every month that has scores.
    A new red is a red month whose previous month was not red. The first month of the window is left
    out of the new-red average, because every red there would count as new.
    followed_share is the share of red customer-months where the customer's churn or downgrade
    happened 1 to `horizon` months later.
    """
    months = sorted({m for v in scores.values() for m in v})
    red_per_month = {m: 0 for m in months}
    new_per_month = {m: 0 for m in months}
    ever_red = set()
    red_months = followed = 0
    event_month = {cid: m for cid, m, _ in events}
    for cid, by_month in scores.items():
        for m, r in by_month.items():
            if r["band"] != "red":
                continue
            ever_red.add(cid)
            red_per_month[m] += 1
            prev = by_month.get(add_months(m, -1))
            if prev is None or prev["band"] != "red":
                new_per_month[m] += 1
            red_months += 1
            if cid in event_month and 1 <= months_apart(m, event_month[cid]) <= horizon:
                followed += 1
    renewed_ids = {cid for cid, _, _ in renewals}
    ended_event = sorted(c for c in ever_red if c in event_month)
    renewed = sorted(c for c in ever_red if c in renewed_ids)
    still_open = sorted(c for c in ever_red if customers[c]["status"] == "active" and c not in renewed_ids)
    n = len(months)
    return {"months": months, "red_per_month": red_per_month, "new_per_month": new_per_month,
            "avg_red": sum(red_per_month.values()) / n, "avg_new": sum(new_per_month[m] for m in months[1:]) / max(1, n - 1),
            "max_red": max(red_per_month.values()), "max_new": max(new_per_month[m] for m in months[1:]),
            "ever_red": len(ever_red), "ended_event": len(ended_event), "renewed": len(renewed),
            "still_open": len(still_open), "red_months": red_months, "followed": followed,
            "followed_share": followed / red_months if red_months else None, "horizon": horizon,
            "customers_scored": len(scores)}


def score_ranges(scores, events, renewals, k):
    """Lowest and highest composite score k months before, for event customers and for renewed customers."""
    def vals(points):
        got = [scores[cid][add_months(m, -k)]["score"] for cid, m, _ in points
               if usable(scores.get(cid, {}).get(add_months(m, -k)))]
        return (min(got), max(got)) if got else (None, None)
    return {"events": vals(events), "renewed": vals(renewals)}


def band_shares(scores):
    """Share of customer-months in each band, among banded months and among all months."""
    allr = [r for m in scores.values() for r in m.values()]
    banded = [r for r in allr if not r.get("too_new")]
    return {"all_months": len(allr), "banded_months": len(banded),
            "red_of_banded": sum(r["band"] == "red" for r in banded) / len(banded),
            "amber_of_banded": sum(r["band"] == "amber" for r in banded) / len(banded),
            "red_of_all": sum(r["band"] == "red" for r in allr) / len(allr)}


def band_at(score, green_min, amber_min):
    """Band for a score under a given pair of cut points."""
    return "green" if score >= green_min else ("amber" if score >= amber_min else "red")


def cut_point_sensitivity(scores, events, renewals, settings, leads):
    """For each (green_min, amber_min): red share of banded months, events red and renewed wrongly red per lead.

    Bands are recomputed from the stored composite score, so only the cut points change.
    Months that are too new to score are left out, as in the main backtest.
    """
    banded = [r["score"] for m in scores.values() for r in m.values() if not r.get("too_new")]
    out = []
    for g, a in settings:
        def red_count(points, k):
            seen = [scores[cid][add_months(m, -k)] for cid, m, _ in points
                    if usable(scores.get(cid, {}).get(add_months(m, -k)))]
            return sum(band_at(r["score"], g, a) == "red" for r in seen), len(seen)
        out.append({"green_min": g, "amber_min": a,
                    "red_share": sum(band_at(x, g, a) == "red" for x in banded) / len(banded),
                    "events": {k: red_count(events, k) for k in leads},
                    "renewed": {k: red_count(renewals, k) for k in leads}})
    return out


def run_backtest(scores, customers, cfg, as_of_date):
    """Everything the health report needs from the backtest."""
    bt = cfg["backtest"]
    fb = bt["flagged_bands"]
    comps = cfg["health"]["components"]
    events = event_customers(customers)
    renewals = renewal_points(customers, as_of_date)
    lookups = {m: expanding_baseline(scores, m, comps, fb) for m in METHODS if m != "composite"}
    lookups["composite"] = None
    out = {"events": events, "renewals": renewals, "by_lead": {}, "methods": {}}
    for k in bt["event_lead_months"]:
        out["by_lead"][k] = {m: {"events": rates_at_lead(events, scores, k, fb, lookups[m]),
                                 "renewed": rates_at_lead(renewals, scores, k, fb, lookups[m])} for m in METHODS}
    rows = [(cid, m, r) for cid, bm in scores.items() for m, r in bm.items() if not r.get("too_new")]
    for m in METHODS:
        reds = sum((r["band"] if lookups[m] is None else lookups[m][(cid, mo)]) == "red" for cid, mo, r in rows)
        out["methods"][m] = {"red_rows": reds, "rows": len(rows)}
        out["methods"][m]["lead"] = lead_times(events, scores, bt["first_red_lookback_months"], lookups[m])
    out["sensitivity"] = cut_point_sensitivity(scores, events, renewals, bt["sensitivity_cuts"], bt["event_lead_months"])
    out["band_shares"] = band_shares(scores)
    out["score_ranges"] = score_ranges(scores, events, renewals, 1)
    out["volume"] = alert_volume(scores, customers, events, renewals)
    event_ids = {e[0] for e in events}
    pos = {m: {} for m in METHODS}
    neg = {m: {} for m in METHODS}
    for cid, mo, _ in events:
        for k in bt["event_lead_months"]:
            r = scores.get(cid, {}).get(add_months(mo, -k))
            if usable(r):
                for m in METHODS:
                    pos[m].setdefault(cid, []).append(method_score(r, m, comps))
    for cid, bm in scores.items():
        if cid in event_ids or customers[cid]["status"] != "active":
            continue
        for r in bm.values():
            if not r.get("too_new"):
                for m in METHODS:
                    neg[m].setdefault(cid, []).append(method_score(r, m, comps))
    out["auc"] = bootstrap_auc(pos, neg, bt["bootstrap_rounds"], bt["bootstrap_seed"])
    return out
