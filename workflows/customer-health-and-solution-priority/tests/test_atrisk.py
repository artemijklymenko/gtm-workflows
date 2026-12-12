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


def watch_fixture():
    def r(band, silent=False, too_new=False, score=60.0):
        return {"band": band, "silent_decline": silent, "too_new": too_new, "score": score,
                "reasons": ["No recent executive contact"], "months_of_history": 8, "confidence": 1.0}
    scores = {k: {M: v} for k, v in {
        "AMBER_SMALL": r("amber"), "AMBER_BIG": r("amber", score=57.0), "AMBER_FLAGGED": r("amber", silent=True),
        "AMBER_NO_RENEWAL": r("amber"), "NEW": r("too_new", too_new=True), "RED": r("red"), "GREEN": r("green"),
        "AMBER_GONE": r("amber")}.items()}
    customers = {
        "AMBER_SMALL": cust("active", 10000, "2026-03-01", "2027-03-01"),
        "AMBER_BIG": cust("active", 90000, "2026-04-01", "2027-04-01"),
        "AMBER_FLAGGED": cust("active", 70000, "2026-05-01", "2027-05-01"),
        "AMBER_NO_RENEWAL": cust("active", 50000, "2025-01-01", "2026-11-15"),   # renewal date already passed
        "NEW": cust("active", 99000, "2026-10-01", "2027-10-01"),
        "RED": cust("active", 80000, "2026-02-01", "2027-02-01"),
        "GREEN": cust("active", 60000, "2026-02-01", "2027-02-01"),
        "AMBER_GONE": cust("churned", 0, "2025-01-01", "2026-12-01"),
    }
    return scores, customers


def test_watch_list_is_amber_scored_renewal_ahead_and_sorted_by_revenue():
    scores, customers = watch_fixture()
    accounts = {"A": {"name": "Acme"}}
    rows = atrisk.watch_list(scores, customers, accounts, M, "2026-11-30")
    assert [r["customer_id"] for r in rows] == ["AMBER_BIG", "AMBER_SMALL"]   # no flagged, no past renewal, no new, no red, no churned
    assert rows[0]["reasons"] == ["No recent executive contact"] and rows[0]["score"] == 57.0
    at_risk_ids = {r["customer_id"] for r in atrisk.at_risk_list(scores, customers, accounts, M, "2026-11-30")}
    assert not at_risk_ids & {r["customer_id"] for r in rows}                 # nobody is on both lists
    assert "AMBER_FLAGGED" in at_risk_ids


def test_scoring_revenue_is_current_arr_with_booked_for_churned():
    from health_priority import pipeline
    customers = {"A": {"arr_current_eur": 13000.0, "arr_booked_eur": 18000.0},     # downgraded: no longer as large
                 "B": {"arr_current_eur": 0.0, "arr_booked_eur": 40000.0},         # churned: booked ARR for its months
                 "C": {"arr_current_eur": 5000.0, "arr_booked_eur": 5000.0}}
    assert pipeline.scoring_revenue(customers) == {"A": 13000.0, "B": 40000.0, "C": 5000.0}
