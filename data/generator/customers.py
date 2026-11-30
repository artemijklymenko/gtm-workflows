"""Customers: who bought, who is at risk (hidden), and the customers table."""

from .common import MONTH_TO_MONTH, add_months, days

CUSTOMER_COLUMNS = [
    "customer_id", "account_id", "segment_id", "first_won_deal_id", "status", "contract_start_date",
    "contract_term_months", "renewal_date", "arr_booked_eur", "arr_current_eur", "seats_purchased",
    "csm_id", "churn_or_downgrade_date",
]

RISK_TYPES = ["healthy", "growing", "loud_at_risk", "quiet_at_risk"]


def start_customers(ctx, deals):
    """One customer per account with a won new-business deal."""
    rng = ctx.rng("customer_start")
    lag = ctx.cfg["customers"]["start_lag_days"]
    customers = []
    for deal in deals:
        if deal["outcome"] != "won" or deal["source"] == "expansion":
            continue
        start = min(deal["end_dt"].date() + days(rng.randint(*lag)), ctx.window_end)
        customers.append({
            "account": deal["account"], "account_id": deal["account_id"], "first_deal": deal,
            "start_date": start, "term": deal["term"], "payment_terms": deal["payment_terms"],
            "tier": deal["config"]["tier"], "seats": deal["config"]["seats"],
            "addons": list(deal["config"]["addons"]),
            "risk_type": "healthy", "event": None, "event_date": None, "seat_cut": 0.0,
        })
    customers.sort(key=lambda c: c["account_id"])
    return customers


# ---------- renewals ----------

def renewals_between(start, term, first_day, last_day):
    """Renewal dates of a fixed-term contract that fall between two days."""
    if term == MONTH_TO_MONTH:
        return []
    found, step = [], 1
    while True:
        day = add_months(start, term * step)
        if day > last_day:
            return found
        if day >= first_day:
            found.append(day)
        step += 1


def next_renewal_after(start, term, day):
    step = 1
    while add_months(start, term * step) <= day:
        step += 1
    return add_months(start, term * step)


# ---------- hidden risk profile ----------

def assign_risk(ctx, customers):
    """Give each customer a hidden risk type and, for some, a churn or downgrade event."""
    rng = ctx.rng("customer_risk")
    risk = ctx.cfg["customers"]["risk"]
    asof = ctx.window_end
    for cust in customers:
        cust["renewals_in_window"] = renewals_between(cust["start_date"], cust["term"], ctx.window_start + days(1), asof)
        cust["next_renewal"] = next_renewal_after(cust["start_date"], cust["term"], asof)

    horizon, min_tenure = risk["quiet_renewal_horizon_days"], risk["quiet_min_tenure_days"]
    arr_sorted = sorted(c["first_deal"]["amount"] for c in customers)
    high_arr = arr_sorted[int(risk["quiet_arr_quantile"] * (len(arr_sorted) - 1))]
    candidates = [c for c in customers if c["term"] != MONTH_TO_MONTH and c["first_deal"]["amount"] >= high_arr
                  and (c["next_renewal"] - asof).days <= horizon and (asof - c["start_date"]).days >= min_tenure]
    candidates.sort(key=lambda c: -c["first_deal"]["amount"])
    for cust in candidates[:risk["quiet_count"]]:
        cust["risk_type"] = "quiet_at_risk"

    for cust in customers:
        if cust["risk_type"] == "quiet_at_risk":
            continue
        renewing = bool(cust["renewals_in_window"]) or cust["term"] == MONTH_TO_MONTH
        loud_share = risk["loud_share_renewing_in_window"] if renewing else risk["loud_share_other"]
        draw = rng.random()
        if draw < loud_share:
            cust["risk_type"] = "loud_at_risk"
        elif draw < loud_share + risk["growing_share"]:
            cust["risk_type"] = "growing"
        assign_event(ctx, rng, cust)


def assign_event(ctx, rng, cust):
    """Decide the renewal outcome for a customer whose contract can end inside the window."""
    cfg = ctx.cfg["customers"]
    chances = cfg["outcome_at_renewal"].get(cust["risk_type"])
    if chances is None:
        return
    if cust["term"] == MONTH_TO_MONTH:
        first = max(cust["start_date"] + days(cfg["month_to_month_min_tenure_days"]), ctx.window_start + days(1))
        if first > ctx.window_end:
            return
        when = first + days(rng.randint(0, (ctx.window_end - first).days))
    elif cust["renewals_in_window"]:
        when = cust["renewals_in_window"][0]
    else:
        return
    draw = rng.random()
    if draw < chances["churn"]:
        cust["event"] = "churn"
    elif draw < chances["churn"] + chances["downgrade"]:
        cust["event"] = "downgrade"
        cust["seat_cut"] = round(rng.uniform(*cfg["downgrade_seat_cut"]), 2)
    else:
        return
    cust["event_date"] = when


# ---------- final table ----------

def finalize_customers(ctx, customers, deals):
    """Attach won deals, compute ARR and status, assign CSMs and ids. Returns table rows."""
    won = {}
    for deal in deals:
        if deal["outcome"] == "won":
            won.setdefault(deal["account_id"], []).append(deal)
    csms = [p["id"] for p in ctx.company["team"] if p["role"] == "Customer Success Manager"]

    customers.sort(key=lambda c: (c["start_date"], c["account_id"]))
    for number, cust in enumerate(customers, start=1):
        cust["customer_id"] = f"C{number:04d}"
        cust["won_deals"] = won[cust["account_id"]]
        cust["arr_booked"] = sum(d["amount"] for d in cust["won_deals"])
        cust["seats_booked"] = sum(d["config"]["seats"] for d in cust["won_deals"])
    by_arr = sorted(customers, key=lambda c: (-c["arr_booked"], c["customer_id"]))
    for position, cust in enumerate(by_arr):
        cust["csm_id"] = csms[position % len(csms)]

    return [customer_row(ctx, cust) for cust in customers]


def customer_row(ctx, cust):
    status, arr_now, seats_now = "active", cust["arr_booked"], cust["seats_booked"]
    renewal = cust["next_renewal"]
    if cust["event"] == "churn":
        status, arr_now, renewal = "churned", 0, cust["event_date"]
    elif cust["event"] == "downgrade":
        status = "downgraded"
        arr_now = int(round(cust["arr_booked"] * (1 - cust["seat_cut"])))
        seats_now = int(round(cust["seats_booked"] * (1 - cust["seat_cut"])))
    return {
        "customer_id": cust["customer_id"], "account_id": cust["account_id"],
        "segment_id": cust["account"]["segment_id"], "first_won_deal_id": cust["first_deal"]["deal_id"],
        "status": status, "contract_start_date": cust["start_date"], "contract_term_months": cust["term"],
        "renewal_date": renewal, "arr_booked_eur": cust["arr_booked"], "arr_current_eur": arr_now,
        "seats_purchased": seats_now, "csm_id": cust["csm_id"],
        "churn_or_downgrade_date": cust["event_date"],
    }
