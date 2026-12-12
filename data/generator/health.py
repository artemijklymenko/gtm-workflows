"""Monthly customer health inputs. Raw inputs only: no score is computed here."""


from .common import MONTHS_PER_YEAR, add_months, clamp, days, month_end, month_start, poisson

HEALTH_COLUMNS = [
    "customer_id", "month", "seats_purchased", "active_seats", "weekly_usage_trend_pct",
    "tickets_opened", "invoice_days_late_90d", "last_exec_touch_date", "survey_score",
]


def window_months(ctx):
    """First day of each month in the window."""
    first = month_start(ctx.window_start)
    return [add_months(first, i) for i in range(MONTHS_PER_YEAR)]


def build_health_rows(ctx, customers):
    rng = ctx.rng("health")
    months = window_months(ctx)
    rows = []
    for cust in customers:
        rows.extend(customer_months(ctx, rng, cust, months))
    return rows


def month_index(day, months):
    return (day.year - months[0].year) * MONTHS_PER_YEAR + day.month - months[0].month


def customer_months(ctx, rng, cust, months):
    cfg = ctx.cfg["health"]
    risk = cust["risk_type"]
    anchor_day = cust["event_date"] or ctx.window_end
    anchor = min(month_index(anchor_day, months), len(months) - 1)
    base = clamp(rng.gauss(cfg["base_usage"]["mean"], cfg["base_usage"]["sd"]),
                 cfg["base_usage"]["min"], cfg["base_usage"]["max"])
    shape = cfg["loud"] if risk == "loud_at_risk" else cfg["quiet"]
    floor = rng.uniform(*shape["floor_fraction"])
    touches = exec_touches(ctx, rng, cust, anchor_day)

    rows, previous_usage = [], None
    for i, first_day in enumerate(months):
        if month_end(first_day) < cust["start_date"]:
            continue
        if cust["event"] == "churn" and first_day >= cust["event_date"]:
            continue
        since_start = (first_day.year - cust["start_date"].year) * MONTHS_PER_YEAR + first_day.month - cust["start_date"].month
        to_anchor = anchor - i                      # months left until the churn, downgrade or end of window
        usage = usage_level(cfg, risk, base, floor, shape, i, since_start, to_anchor, rng)
        seats = seats_at(cust, month_end(first_day))
        trend = rng.gauss(0.0, cfg["trend_noise_sd"])
        if previous_usage:
            trend += (usage - previous_usage) / previous_usage
        previous_usage = usage
        rows.append({
            "customer_id": cust["customer_id"], "month": first_day, "seats_purchased": seats,
            "active_seats": int(round(usage * seats)), "weekly_usage_trend_pct": round(trend * 100, 1),
            "tickets_opened": ticket_count(cfg, rng, risk, seats, to_anchor),
            "invoice_days_late_90d": days_late(cfg, rng, risk, to_anchor),
            "last_exec_touch_date": last_touch(touches, month_end(first_day)),
            "survey_score": survey_score(cfg, rng, risk, first_day.month, to_anchor),
        })
    return rows


def usage_level(cfg, risk, base, floor, shape, i, since_start, to_anchor, rng):
    """Active seats as a share of seats purchased."""
    ramp = cfg["ramp_by_month"]
    level = base * (ramp[since_start] if since_start < len(ramp) else 1.0)
    if risk == "growing":
        level *= 1.0 + cfg["growing_gain"] * i / (MONTHS_PER_YEAR - 1)
    elif risk in ("loud_at_risk", "quiet_at_risk") and to_anchor < shape["decline_months"]:
        done = min(1.0, (shape["decline_months"] - to_anchor) / shape["decline_months"])
        level *= 1.0 - done * (1.0 - floor)
    return clamp(level + rng.gauss(0.0, cfg["usage_noise_sd"]), cfg["usage_floor"], cfg["usage_cap"])


def seats_at(cust, day):
    """Seats under contract at a date: all won deals closed by then, less any downgrade."""
    total = 0
    for deal in cust["won_deals"]:
        start = cust["start_date"] if deal is cust["first_deal"] else deal["end_dt"].date()
        if start <= day:
            total += deal["config"]["seats"]
    if cust["event"] == "downgrade" and cust["event_date"] <= day:
        total = int(round(total * (1 - cust["seat_cut"])))
    return total


def ticket_count(cfg, rng, risk, seats, to_anchor):
    t = cfg["tickets"]
    mean = min(t["base"] + t["per_seat"] * seats, t["max_base"])
    if risk == "loud_at_risk" and to_anchor < t["loud_months"]:
        mean *= t["loud_multiplier"]
    elif risk == "quiet_at_risk":
        mean *= t["quiet_multiplier"]
    return poisson(rng, mean)


def days_late(cfg, rng, risk, to_anchor):
    late = cfg["late_days"]
    chance, window = late["base_prob"], late["base_range"]
    if risk == "loud_at_risk" and to_anchor < late["loud_months"]:
        chance, window = late["loud_prob"], late["loud_range"]
    elif risk == "quiet_at_risk":
        chance, window = late["quiet_prob"], late["quiet_range"]
    return int(round(rng.uniform(*window))) if rng.random() < chance else 0


def exec_touches(ctx, rng, cust, anchor_day):
    """Dates of executive contact. Quiet at-risk customers only get the kick-off."""
    cfg = ctx.cfg["health"]
    touches = [cust["start_date"]]
    gap = cfg["exec_touch_gap_days"].get(cust["risk_type"])
    if gap is None:
        return touches
    stop = ctx.window_end
    if cust["risk_type"] == "loud_at_risk":
        stop = min(stop, add_months(anchor_day, -cfg["loud_touch_stop_months"]))
    day = cust["start_date"]
    while True:
        day = day + days(max(1, round(rng.expovariate(1.0 / gap))))
        if day > stop:
            return touches
        touches.append(day)


def last_touch(touches, day):
    seen = [t for t in touches if t <= day]
    return seen[-1] if seen else None


def survey_score(cfg, rng, risk, month, to_anchor):
    survey = cfg["survey"]
    if month not in survey["months"] or rng.random() >= survey["response_rate"]:
        return None
    if risk == "loud_at_risk":
        key = "loud_at_risk_late" if to_anchor < survey["loud_late_months"] else "loud_at_risk_early"
    else:
        key = risk
    return int(round(clamp(rng.gauss(survey["mean"][key], survey["sd"]), survey["score_min"], survey["score_max"])))


