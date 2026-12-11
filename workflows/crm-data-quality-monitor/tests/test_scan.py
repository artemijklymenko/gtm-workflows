from datetime import date

import pytest

from dqmon.scan import fid, scan_fields
from helpers import CFG, DAY, RULES, account, contact, deal, enrol, state


def scan(st, day=DAY):
    return scan_fields(st, CFG, RULES, day)


def rules_for(st, rec=None, day=DAY):
    return sorted(f["rule_id"] for f in scan(st, day) if rec is None or f["record"] == rec)


def test_clean_state_has_no_findings():
    st = state([account(lifecycle="customer")], [contact(is_decision_maker="true")],
               [deal(outcome="won", stage="Closed Won"), deal("D2", stage="Negotiation")])
    assert scan(st) == []


@pytest.mark.parametrize("field,value,rule", [
    ("country", "Deutschland", "ACC-COUNTRY-VARIANT"), ("country", "germany", "ACC-COUNTRY-VARIANT"), ("country", "Germny", "ACC-COUNTRY-VARIANT"),
    ("industry", "facilities maintenance", "ACC-INDUSTRY-VARIANT"), ("city", "BERLIN", "ACC-CITY-FORMAT"), ("city", " Berlin", "ACC-CITY-FORMAT"),
    ("name", "NORTHFOLD MAINTENANCE", "ACC-NAME-FORMAT"), ("name", "Northfold  Maintenance", "ACC-NAME-FORMAT"),
    ("phone", "n/a", "ACC-PHONE-FORMAT"), ("owner_id", "R09", "ACC-OWNER-INACTIVE"), ("owner_id", "R99", "ACC-OWNER-INACTIVE"),
    ("lifecycle", "customer", "ACC-CUSTOMER-NO-WON")])
def test_account_rules_fire(field, value, rule):
    st = state([account(**{field: value})])
    assert rules_for(st) == [rule]


def test_blank_optional_account_fields_are_not_findings():
    assert scan(state([account(phone="", domain="", country="", industry="")])) == []


def test_won_deal_on_non_customer():
    st = state([account()], deals=[deal(outcome="won", stage="Closed Won")])
    assert rules_for(st) == ["ACC-WON-NOT-CUSTOMER"]


def test_unmapped_country_is_still_a_finding_with_a_note():
    f = scan(state([account(country="Germny")]))[0]
    assert "not in the map" in f["detail"]


@pytest.mark.parametrize("kw,rule", [({"account_id": ""}, "CON-NO-ACCOUNT"), ({"account_id": "A9"}, "CON-NO-ACCOUNT"),
                                      ({"email": "mira.k@@x.example"}, "CON-EMAIL-MALFORMED"), ({"email": "MIRA.K@northfold.example"}, "CON-EMAIL-FORMAT"),
                                      ({"email": " mira.k@northfold.example"}, "CON-EMAIL-FORMAT"), ({"phone": "12345"}, "CON-PHONE-FORMAT"),
                                      ({"country": "Holland"}, "CON-COUNTRY-VARIANT")])
def test_contact_rules_fire(kw, rule):
    st = state([account()], [contact(**kw)])
    assert rules_for(st) == [rule]


def test_contact_with_blank_email_is_not_a_finding():
    assert scan(state([account()], [contact(email="")])) == []


def test_malformed_email_is_not_also_a_format_finding():
    assert rules_for(state([account()], [contact(email="MIRA@@X.EXAMPLE")])) == ["CON-EMAIL-MALFORMED"]


def test_dnc_contact_in_active_sequence_is_critical_and_goes_to_sequence_owner():
    st = state([account()], [contact(do_not_contact="true")], enrol=[enrol()])
    f = scan(st)[0]
    assert (f["rule_id"], f["severity"], f["owner"], f["record"], f["score_record"]) == ("CON-DNC-IN-SEQUENCE", "critical", "R12", "E1", "K1")


def test_dnc_on_account_counts_too():
    st = state([account(do_not_contact="true")], [contact()], enrol=[enrol()])
    assert rules_for(st) == ["CON-DNC-IN-SEQUENCE"]


@pytest.mark.parametrize("status", ["paused", "finished"])
def test_inactive_enrolment_is_fine(status):
    st = state([account()], [contact(do_not_contact="true")], enrol=[enrol(status=status)])
    assert scan(st) == []


@pytest.mark.parametrize("kw,rule", [
    ({"amount_eur": "", "stage": "Proposal"}, "DEAL-NO-AMOUNT"), ({"amount_eur": "", "stage": "Negotiation"}, "DEAL-NO-AMOUNT"),
    ({"amount_eur": "0"}, "DEAL-AMOUNT-ZERO"), ({"amount_eur": "-500"}, "DEAL-AMOUNT-ZERO"),
    ({"amount_eur": "5"}, "DEAL-AMOUNT-ABSURD"), ({"amount_eur": "99999999"}, "DEAL-AMOUNT-ABSURD"), ({"amount_eur": "12abc"}, "DEAL-AMOUNT-ABSURD"),
    ({"close_date": ""}, "DEAL-NO-CLOSE-DATE"), ({"close_date": "2026-11-19"}, "DEAL-CLOSE-DATE-PAST"),
    ({"next_step": "", "stage": "Solution Fit"}, "DEAL-NO-NEXT-STEP"), ({"owner_id": "R09"}, "DEAL-OWNER-INACTIVE"),
    ({"last_activity_date": "2026-10-01"}, "DEAL-STALE"), ({"last_activity_date": ""}, "DEAL-STALE")])
def test_deal_rules_fire(kw, rule):
    st = state([account()], [contact(is_decision_maker="true")], [deal(**kw)])
    assert rules_for(st) == [rule]


def test_blank_amount_before_proposal_is_allowed():
    assert scan(state([account()], deals=[deal(amount_eur="", stage="Qualified")])) == []


def test_next_step_not_required_before_solution_fit():
    assert scan(state([account()], deals=[deal(next_step="", stage="Qualified")])) == []


def test_close_date_today_is_not_past():
    assert scan(state([account()], deals=[deal(close_date=DAY.isoformat())])) == []


def test_stale_boundary():
    ok = state([account()], deals=[deal(last_activity_date="2026-10-21")])      # 30 days
    bad = state([account()], deals=[deal(last_activity_date="2026-10-20")])     # 31 days
    assert scan(ok) == [] and rules_for(bad) == ["DEAL-STALE"]


def test_negotiation_needs_a_decision_maker_on_the_account():
    st = state([account()], [contact(is_decision_maker="false")], [deal(stage="Negotiation")])
    assert rules_for(st) == ["DEAL-NO-DECISION-MAKER"]
    st.contacts["K1"]["is_decision_maker"] = "true"
    assert scan(st) == []


def test_closed_deals_are_not_checked():
    st = state([account(lifecycle="customer")], deals=[deal(outcome="lost", stage="Closed Lost", amount_eur="", close_date="", owner_id="R09")])
    assert [f["rule_id"] for f in scan(st)] == ["ACC-CUSTOMER-NO-WON"]


def test_finding_id_is_stable_across_days_and_scans():
    st = state([account()], deals=[deal(close_date="2026-11-10")])
    a = scan(st, date(2026, 11, 20))[0]["finding_id"]
    b = scan(st, date(2026, 11, 21))[0]["finding_id"]
    assert a == b == fid("DEAL-CLOSE-DATE-PAST", "D1")


def test_finding_id_differs_by_rule_and_record():
    assert fid("A", "x") != fid("B", "x") != fid("B", "y")


def test_every_finding_carries_a_rule_from_the_catalogue_and_an_owner():
    st = state([account(country="DE", owner_id="R09")], [contact(account_id="", email="bad")], [deal(amount_eur="0", owner_id="R99")])
    for f in scan(st):
        assert f["rule_id"] in RULES and f["owner"]


def test_routing_ae_manager_and_unknown_owner():
    st = state([account()], deals=[deal(owner_id="R09", amount_eur="0")])
    by = {f["rule_id"]: f["owner"] for f in scan(st)}
    assert by["DEAL-AMOUNT-ZERO"] == "R03"          # owner inactive: the AE-role finding goes to the manager
    assert by["DEAL-OWNER-INACTIVE"] == "R03"       # manager role: the deactivated user's manager
    st2 = state([account(owner_id="R99")])
    assert scan(st2)[0]["owner"] == "R17"           # unknown owner: RevOps Lead


def test_routing_active_owner_gets_ae_findings():
    st = state([account()], deals=[deal(amount_eur="0")])
    assert scan(st)[0]["owner"] == "R04"
