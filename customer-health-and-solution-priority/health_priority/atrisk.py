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


def band_counts(results):
    """Count and ARR-free tally of bands for a dict of results."""
    out = {"green": 0, "amber": 0, "red": 0, "silent": 0}
    for r in results.values():
        out[r["band"]] += 1
        out["silent"] += r["silent_decline"]
    return out
