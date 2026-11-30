"""Health components, score, band and silent decline flag for one customer and one month.

Only rows up to the month being scored are ever read, so a score never uses the future.
"""
import calendar
from datetime import date

COMPONENT_LABELS = {
    "usage_share": "Low usage share",
    "usage_trend": "Falling usage",
    "tickets": "Tickets above own baseline",
    "invoice_late": "Late invoices",
    "exec_contact": "No recent executive contact",
    "survey": "Low survey score",
}


def scale(value, bad, good):
    """Straight line from bad (0) to good (100), capped. Works when bad > good."""
    if bad == good:
        raise ValueError("bad and good must differ")
    pct = (value - bad) / (good - bad) * 100.0
    return max(0.0, min(100.0, pct))


def month_end(month):
    """Last day of a 'YYYY-MM-01' month as a date."""
    y, m = int(month[:4]), int(month[5:7])
    return date(y, m, calendar.monthrange(y, m)[1])


def months_between(earlier, later):
    """Whole months from one 'YYYY-MM-01' string to another."""
    return (int(later[:4]) - int(earlier[:4])) * 12 + int(later[5:7]) - int(earlier[5:7])


def usage_share(row):
    """Active seats divided by seats bought."""
    return row["active_seats"] / row["seats_purchased"]


def history_up_to(rows, month):
    """Rows with month <= the given month, in month order."""
    return sorted((r for r in rows if r["month"] <= month), key=lambda r: r["month"])


def usage_share_component(hist, cfg):
    """Latest usage share scaled 0-100."""
    c = cfg["components"]["usage_share"]
    return scale(usage_share(hist[-1]), c["bad"], c["good"])


def usage_trend_component(hist, cfg):
    """Average of the last N monthly trend values (each capped), scaled 0-100."""
    c = cfg["components"]["usage_trend"]
    cap = cfg["trend_cap_pct"]
    vals = [max(-cap, min(cap, r["weekly_usage_trend_pct"])) for r in hist[-cfg["trend_months"]:]]
    return scale(sum(vals) / len(vals), c["bad"], c["good"])


def ticket_ratio(hist, cfg):
    """(recent average + 1) / (earlier average + 1), or None without enough earlier months."""
    n = cfg["tickets_recent_months"]
    earlier = hist[:-n]
    if len(earlier) < cfg["tickets_min_baseline_months"]:
        return None
    recent_avg = sum(r["tickets_opened"] for r in hist[-n:]) / n
    base_avg = sum(r["tickets_opened"] for r in earlier) / len(earlier)
    return (recent_avg + 1) / (base_avg + 1)


def tickets_component(hist, cfg):
    """Ticket ratio against the customer's own baseline scaled 0-100, or None."""
    ratio = ticket_ratio(hist, cfg)
    if ratio is None:
        return None
    c = cfg["components"]["tickets"]
    return scale(ratio, c["bad"], c["good"])


def invoice_component(hist, cfg):
    """Latest days-late figure scaled 0-100."""
    c = cfg["components"]["invoice_late"]
    return scale(hist[-1]["invoice_days_late_90d"], c["bad"], c["good"])


def exec_days(row):
    """Days from the last executive contact to the end of that row's month."""
    return (month_end(row["month"]) - date.fromisoformat(row["last_exec_touch_date"])).days


def exec_component(hist, cfg):
    """Days since executive contact scaled 0-100."""
    c = cfg["components"]["exec_contact"]
    return scale(exec_days(hist[-1]), c["bad"], c["good"])


def latest_survey(hist, cfg):
    """Most recent survey answer inside the age limit, or None."""
    last_month = hist[-1]["month"]
    for r in reversed(hist):
        if months_between(r["month"], last_month) > cfg["survey_max_age_months"]:
            break
        if r["survey_score"] is not None:
            return r["survey_score"]
    return None


def survey_component(hist, cfg):
    """Latest survey answer scaled 0-100, or None when missing or too old."""
    s = latest_survey(hist, cfg)
    if s is None:
        return None
    c = cfg["components"]["survey"]
    return scale(s, c["bad"], c["good"])


TOO_NEW = "too_new"
SECOND_OPINION = "Second opinion: usage falling at a large account"


def band_for(score, cfg):
    """green / amber / red from the score. Callers decide first whether the customer is too new to score."""
    if score >= cfg["bands"]["green_min"]:
        return "green"
    if score >= cfg["bands"]["amber_min"]:
        return "amber"
    return "red"


def settled_rows(hist, start_month, cfg):
    """Rows after the onboarding ramp. With no start month, every row counts."""
    if start_month is None:
        return hist
    return [r for r in hist if months_between(start_month, r["month"]) >= cfg["onboarding_months"]]


def large_account_threshold(arrs, top_share):
    """Smallest revenue that counts as a large account: the top `top_share` of the given customers by revenue.

    Computed from the data each month, with no typed amount. With 120 customers and a top share of 0.25,
    the 30 largest are large. With no customers the threshold is infinite, so nobody is large.
    """
    if not arrs:
        return float("inf")
    ordered = sorted(arrs)
    return ordered[min(len(ordered) - 1, int((1 - top_share) * len(ordered)))]


def silent_decline(hist, large, cfg):
    """Return (flag, relative_drop). Compares the last N months of usage share with all earlier months.

    large says whether the customer is a large account that month (top quarter by revenue). Only large
    accounts are checked. Pass only settled rows (after onboarding), so the ramp-up does not pull the
    reference level down.
    """
    s = cfg["silent_decline"]
    if not large or len(hist) < s["min_history_months"]:
        return False, None
    shares = [usage_share(r) for r in hist]
    recent = shares[-s["recent_months"]:]
    earlier = shares[:-s["recent_months"]]
    if not earlier:
        return False, None
    ref = sum(earlier) / len(earlier)
    drop = (ref - sum(recent) / len(recent)) / ref
    return drop >= s["min_relative_drop"], drop


def compute_components(hist, cfg):
    """All six components as a dict. None means no data for that component."""
    return {
        "usage_share": usage_share_component(hist, cfg),
        "usage_trend": usage_trend_component(hist, cfg),
        "tickets": tickets_component(hist, cfg),
        "invoice_late": invoice_component(hist, cfg),
        "exec_contact": exec_component(hist, cfg),
        "survey": survey_component(hist, cfg),
    }


def combine(components, cfg):
    """Weighted average over the components that exist. Returns (score, confidence).

    Weights of missing components are dropped and the rest rescaled to add up to 1.
    Confidence is the share of the total weight that was available.
    """
    weights = {k: cfg["components"][k]["weight"] for k in components}
    present = {k: v for k, v in components.items() if v is not None}
    used = sum(weights[k] for k in present)
    score = sum(v * weights[k] for k, v in present.items()) / used
    return score, used / sum(weights.values())


def top_reasons(components, cfg, n=3):
    """Components that cost the most points, as readable labels (only those under 70)."""
    weights = {k: cfg["components"][k]["weight"] for k in components}
    present = {k: v for k, v in components.items() if v is not None}
    used = sum(weights[k] for k in present)
    lost = {k: weights[k] / used * (100 - v) for k, v in present.items() if v < 70}
    ranked = sorted(lost, key=lambda k: -lost[k])[:n]
    return [COMPONENT_LABELS[k] for k in ranked]


def score_customer_month(rows, month, arr, cfg, start_month=None, large_threshold=0.0):
    """Full health result for one customer at one month, using rows up to that month only.

    start_month ('YYYY-MM-01' of the contract start) turns on the onboarding rule: in the first
    onboarding_months months usage share and trend are left out, because new customers ramp up.
    A customer is "too new to score" (band = "too_new", no green / amber / red) when it is inside the
    onboarding window or when the share of weight with data is under too_new.min_weight_available.
    large_threshold is the revenue from which an account counts as large that month (see large_account_threshold);
    the default 0 treats every customer as large.
    The partial score is still returned so a CSM can see what is known so far.
    Returns None when the customer has no row at the month.
    """
    hist = history_up_to(rows, month)
    if not hist or hist[-1]["month"] != month:
        return None
    comps = compute_components(hist, cfg)
    onboarding = (start_month is not None
                  and months_between(start_month, month) < cfg["onboarding_months"])
    if onboarding:
        comps["usage_share"] = None
        comps["usage_trend"] = None
    score, confidence = combine(comps, cfg)
    too_new = onboarding or confidence < cfg["too_new"]["min_weight_available"]
    flag, drop = silent_decline(settled_rows(hist, start_month, cfg), arr >= large_threshold, cfg)
    return {
        "customer_id": hist[-1]["customer_id"],
        "month": month,
        "components": comps,
        "score": score,
        "confidence": confidence,
        "band": TOO_NEW if too_new else band_for(score, cfg),
        "too_new": too_new,
        "silent_decline": flag,
        "usage_drop": drop,
        "months_of_history": len(hist),
        "usage_share_raw": usage_share(hist[-1]),
        "reasons": top_reasons(comps, cfg) + ([SECOND_OPINION] if flag else []),
        "survey_missing": comps["survey"] is None,
        "onboarding": onboarding,
    }


def score_all(health_inputs, revenue_by_customer, cfg, start_month_by_customer=None):
    """Score every customer for every month they have a row. Returns {customer_id: {month: result}}.

    Each month's large-account threshold comes from the customers that have a row that month.
    """
    starts = start_month_by_customer or {}
    by_month = {}
    for cid, rows in health_inputs.items():
        for r in rows:
            by_month.setdefault(r["month"], []).append(revenue_by_customer[cid])
    thresholds = {m: large_account_threshold(arrs, cfg["silent_decline"]["top_share"]) for m, arrs in by_month.items()}
    out = {}
    for cid, rows in health_inputs.items():
        out[cid] = {r["month"]: score_customer_month(rows, r["month"], revenue_by_customer[cid], cfg,
                                                     starts.get(cid), thresholds[r["month"]])
                    for r in rows}
    return out
