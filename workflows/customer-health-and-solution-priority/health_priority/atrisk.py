"""The current at-risk list and the checks on stale inputs."""
from . import backtest

OPEN = "open"
DOWNGRADED = "already downgraded"
RENEWED_RED = "renewed, red again"
STATUS_ORDER = {OPEN: 0, RENEWED_RED: 1, DOWNGRADED: 2}


def alert_status(cid, customer, renewed_ids):
    """Where a red customer stands: open (renewal still ahead), already downgraded, or renewed and red again."""
    if customer["status"] == "downgraded":
        return DOWNGRADED
    if cid in renewed_ids:
        return RENEWED_RED
    return OPEN


def current_results(scores, customers, as_of_month):
    """Latest result per customer that is still a customer at the as-of month (not churned)."""
    out = {}
    for cid, months in scores.items():
        if customers[cid]["status"] == "churned":
            continue
        if as_of_month in months:
            out[cid] = months[as_of_month]
    return out


def stale_customers(scores, customers, as_of_month):
    """Non-churned customers whose latest health row is not the as-of month."""
    return [cid for cid, c in customers.items()
            if c["status"] != "churned" and as_of_month not in scores.get(cid, {})]


def at_risk_list(scores, customers, accounts, as_of_month, as_of_date):
    """Red customers and silent decline flags as of the as-of month.

    Open alerts come first, then renewed-and-red-again, then already downgraded; largest revenue first
    within each status. Renewed means a renewal date has passed since the contract start.
    """
    renewed_ids = {cid for cid, _, _ in backtest.renewal_points(customers, as_of_date)}
    rows = []
    for cid, r in current_results(scores, customers, as_of_month).items():
        if r["band"] != "red" and not r["silent_decline"]:
            continue
        c = customers[cid]
        rows.append({
            "customer_id": cid,
            "name": accounts[c["account_id"]]["name"],
            "arr_eur": c["arr_current_eur"],
            "renewal_date": c["renewal_date"],
            "csm": c["csm_name"],
            "status": alert_status(cid, c, renewed_ids),
            "band": r["band"],
            "score": r["score"],
            "silent_decline": r["silent_decline"],
            "reasons": r["reasons"],
            "confidence": r["confidence"],
            "months_of_history": r["months_of_history"],
        })
    rows.sort(key=lambda x: (STATUS_ORDER[x["status"]], -x["arr_eur"]))
    return rows


def too_new_list(scores, customers, accounts, as_of_month):
    """Customers too new to score at the as-of month, with what is known so far. Largest revenue first."""
    rows = []
    for cid, r in current_results(scores, customers, as_of_month).items():
        if not r["too_new"]:
            continue
        c = customers[cid]
        rows.append({"customer_id": cid, "name": accounts[c["account_id"]]["name"],
                     "arr_eur": c["arr_current_eur"], "start": c["contract_start_date"], "csm": c["csm_name"],
                     "renewal_date": c["renewal_date"], "months_of_history": r["months_of_history"],
                     "weight_available": r["confidence"], "partial_score": r["score"],
                     "onboarding": r["onboarding"], "components": r["components"],
                     "usage_share_raw": r["usage_share_raw"]})
    rows.sort(key=lambda x: -x["arr_eur"])
    return rows


def watch_list(scores, customers, accounts, as_of_month, as_of_date):
    """Amber customers that are not on the at-risk list: scored (not too new), renewal still ahead.

    These are the customers nobody sees on the open alerts. An amber customer with the second opinion flag is
    already on the at-risk list, so it is not repeated here. Largest revenue first, with the reasons for amber.
    """
    rows = []
    for cid, r in current_results(scores, customers, as_of_month).items():
        c = customers[cid]
        if r["band"] != "amber" or r["silent_decline"] or r["too_new"] or c["renewal_date"] <= as_of_date:
            continue
        rows.append({"customer_id": cid, "name": accounts[c["account_id"]]["name"], "arr_eur": c["arr_current_eur"],
                     "renewal_date": c["renewal_date"], "csm": c["csm_name"], "score": r["score"],
                     "reasons": r["reasons"], "months_of_history": r["months_of_history"]})
    rows.sort(key=lambda x: -x["arr_eur"])
    return rows
