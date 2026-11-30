"""The current at-risk list and the checks on stale inputs."""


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


def at_risk_list(scores, customers, accounts, as_of_month):
    """Red customers and silent decline flags as of the as-of month, largest revenue first."""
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
            "band": r["band"],
            "score": r["score"],
            "silent_decline": r["silent_decline"],
            "reasons": r["reasons"],
            "confidence": r["confidence"],
            "months_of_history": r["months_of_history"],
        })
    rows.sort(key=lambda x: -x["arr_eur"])
    return rows


def band_counts(results):
    """Count and ARR-free tally of bands for a dict of results."""
    out = {"green": 0, "amber": 0, "red": 0, "silent": 0}
    for r in results.values():
        out[r["band"]] += 1
        out["silent"] += r["silent_decline"]
    return out
