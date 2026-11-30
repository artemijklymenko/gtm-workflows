"""Backtest of the health score: what band was a customer in before a churn, downgrade or renewal.

Scores come from health.score_all, which only reads rows up to each month, so there is no lookahead.
"""
import statistics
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


def alert_levels(result, flagged_bands):
    """(red, flagged, any_alert) for one scored month. any_alert also counts the silent decline flag."""
    red = result["band"] == "red"
    flagged = is_flagged(result, flagged_bands)
    return red, flagged, flagged or result["silent_decline"]


def rates_at_lead(points, scores, k, flagged_bands, bands_fn=None):
    """Band shares k months before each point. bands_fn(result) -> band overrides the stored band."""
    n_total, n_obs, red, flagged, anyalert = len(points), 0, 0, 0, 0
    for cid, m, _ in points:
        res = scores.get(cid, {}).get(add_months(m, -k))
        if res is None:
            continue
        band = bands_fn(res) if bands_fn else res["band"]
        n_obs += 1
        red += band == "red"
        flagged += band in flagged_bands
        anyalert += (band in flagged_bands) or (bands_fn is None and res["silent_decline"])
    return {"k": k, "n_total": n_total, "n_observed": n_obs, "red": red,
            "red_rate": red / n_obs if n_obs else None,
            "flagged": flagged, "flagged_rate": flagged / n_obs if n_obs else None,
            "any_alert": anyalert, "any_alert_rate": anyalert / n_obs if n_obs else None}


def lead_times(events, scores, lookback, bands_fn=None):
    """For each event, how many months before it the customer first turned red (within the lookback)."""
    leads, with_history = [], 0
    for cid, m, _ in events:
        window = [(k, scores.get(cid, {}).get(add_months(m, -k))) for k in range(lookback, 0, -1)]
        window = [(k, r) for k, r in window if r is not None]
        if not window:
            continue
        with_history += 1
        for k, r in window:  # largest k first, so the first red is the earliest warning
            band = bands_fn(r) if bands_fn else r["band"]
            if band == "red":
                leads.append(k)
                break
    return {"events_with_history": with_history, "events_with_red": len(leads), "leads": leads,
            "median_lead": statistics.median(leads) if leads else None,
            "mean_lead": sum(leads) / len(leads) if leads else None}


def auc(positive_scores, negative_scores):
    """Chance that a random event customer scores lower (worse) than a random non-event customer. Ties count half."""
    if not positive_scores or not negative_scores:
        return None
    wins = 0.0
    for p in positive_scores:
        for n in negative_scores:
            wins += 1.0 if p < n else 0.5 if p == n else 0.0
    return wins / (len(positive_scores) * len(negative_scores))


def quantile(values, q):
    """Value below which a share q of the sorted values lie (nearest rank)."""
    v = sorted(values)
    return v[max(0, min(len(v) - 1, int(q * len(v))))]


def baseline_band_fn(scores, flagged_bands):
    """Usage-share-only baseline, matched to the composite on alert volume.

    The baseline gets the same onboarding rule as the composite (a customer in its first months is not
    judged), so the comparison tests the other components and not the ramp-up rule. Cut points are the
    usage share values that give the baseline as many red and amber months as the composite has.
    """
    results = [r for m in scores.values() for r in m.values()]
    settled = [r["usage_share_raw"] for r in results if not r.get("onboarding")]
    red_share = sum(r["band"] == "red" for r in results) / len(settled)
    flag_share = sum(r["band"] in flagged_bands for r in results) / len(settled)
    red_cut, flag_cut = quantile(settled, red_share), quantile(settled, flag_share)

    def band(r):
        if r.get("onboarding"):
            return "green"
        s = r["usage_share_raw"]
        return "red" if s < red_cut else ("amber" if s < flag_cut else "green")
    band.red_cut, band.flag_cut = red_cut, flag_cut
    return band


def run_backtest(scores, customers, cfg, as_of_date):
    """Everything the health report needs from the backtest."""
    bt = cfg["backtest"]
    fb = bt["flagged_bands"]
    events = event_customers(customers)
    renewals = renewal_points(customers, as_of_date)
    base = baseline_band_fn(scores, fb)
    out = {"events": events, "renewals": renewals,
           "baseline_cuts": {"red_below": base.red_cut, "amber_below": base.flag_cut}, "by_lead": {}}
    for k in bt["event_lead_months"]:
        out["by_lead"][k] = {
            "composite_events": rates_at_lead(events, scores, k, fb),
            "baseline_events": rates_at_lead(events, scores, k, fb, base),
            "composite_renewed": rates_at_lead(renewals, scores, k, fb),
            "baseline_renewed": rates_at_lead(renewals, scores, k, fb, base),
        }
    out["lead_composite"] = lead_times(events, scores, bt["first_red_lookback_months"])
    out["lead_baseline"] = lead_times(events, scores, bt["first_red_lookback_months"], base)
    event_ids = {e[0] for e in events}
    neg = [r for cid, m in scores.items() if cid not in event_ids and customers[cid]["status"] == "active"
           for r in m.values() if not r.get("onboarding")]
    out["auc"] = {}
    for name, key in (("composite", lambda r: r["score"]), ("baseline", lambda r: r["usage_share_raw"])):
        pos = [key(scores[cid][add_months(m, -k)]) for cid, m, _ in events for k in bt["event_lead_months"]
               if scores.get(cid, {}).get(add_months(m, -k))]
        out["auc"][name] = auc(pos, [key(r) for r in neg])
    return out
