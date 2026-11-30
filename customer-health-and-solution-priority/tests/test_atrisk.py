from health_priority import atrisk


def res(band, silent=False):
    return {"band": band, "silent_decline": silent, "score": 40.0, "reasons": [], "confidence": 1.0,
            "months_of_history": 8}


def cust(status, arr, start, renewal, term=12):
    return {"status": status, "account_id": "A", "arr_current_eur": arr, "renewal_date": renewal,
            "csm_name": "X", "contract_start_date": start, "contract_term_months": str(term),
            "churn_or_downgrade_date": ""}


M = "2026-11-01"
SCORES = {
    "OPEN_SMALL": {M: res("red")},
    "OPEN_BIG": {M: res("red")},
    "DOWN": {M: res("red")},
    "RENEWED": {M: res("red")},
    "GREEN_FLAGGED": {M: res("green", silent=True)},
    "GREEN": {M: res("green")},
    "GONE": {M: res("red")},
}
CUSTOMERS = {
    "OPEN_SMALL": cust("active", 10000, "2026-03-01", "2027-03-01"),
    "OPEN_BIG": cust("active", 90000, "2026-04-01", "2027-04-01"),
    "DOWN": cust("downgraded", 500000, "2025-01-01", "2027-01-01"),
    "RENEWED": cust("active", 200000, "2025-02-01", "2027-02-01"),       # renewed on 2026-02-01
    "GREEN_FLAGGED": cust("active", 70000, "2026-05-01", "2027-05-01"),
    "GREEN": cust("active", 70000, "2026-05-01", "2027-05-01"),
    "GONE": cust("churned", 0, "2025-01-01", "2026-01-01"),
}
ACCOUNTS = {"A": {"name": "Acme"}}


def test_status_column_splits_open_from_history():
    rows = atrisk.at_risk_list(SCORES, CUSTOMERS, ACCOUNTS, M, "2026-11-30")
    by = {r["customer_id"]: r["status"] for r in rows}
    assert by == {"OPEN_SMALL": "open", "OPEN_BIG": "open", "DOWN": "already downgraded",
                  "RENEWED": "renewed, red again", "GREEN_FLAGGED": "open"}


def test_open_alerts_lead_even_when_history_rows_are_bigger():
    rows = atrisk.at_risk_list(SCORES, CUSTOMERS, ACCOUNTS, M, "2026-11-30")
    assert [r["customer_id"] for r in rows] == ["OPEN_BIG", "GREEN_FLAGGED", "OPEN_SMALL", "RENEWED", "DOWN"]


def test_at_risk_list_honours_the_silent_decline_flag():
    rows = atrisk.at_risk_list(SCORES, CUSTOMERS, ACCOUNTS, M, "2026-11-30")
    ids = {r["customer_id"] for r in rows}
    assert "GREEN_FLAGGED" in ids                      # green band, but the second opinion flag puts it on the list
    assert "GREEN" not in ids                          # green and not flagged stays off
    flagged = [r for r in rows if r["customer_id"] == "GREEN_FLAGGED"][0]
    assert flagged["silent_decline"] is True and flagged["band"] == "green"


def test_churned_customer_is_never_on_the_at_risk_list():
    rows = atrisk.at_risk_list(SCORES, CUSTOMERS, ACCOUNTS, M, "2026-11-30")
    assert "GONE" not in {r["customer_id"] for r in rows}
