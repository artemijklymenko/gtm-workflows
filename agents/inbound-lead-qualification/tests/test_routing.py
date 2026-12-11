import itertools

import pytest

from leadqual.common import load_config
from leadqual.routing import decide

CFG = load_config()
FITS = ["strong", "possible", "below_minimum", "outside_segments", "unknown"]
INTENTS = ["buying", "information", "support", "not_a_buyer", "spam", "cannot_tell"]


def lead(message="We want a demo.", hits=()):
    return {"message": message, "injection_hits": list(hits)}


def facts(intent="buying", **kw):
    f = {"intent": intent, "intent_quote": "We want a demo.", "team_size": None, "for_third_party": False, "instruction_like": False}
    f.update(kw)
    return f


def fit(name="strong", workers="message", vertical="text", conflict=False):
    return {"fit": name, "basis": {"workers": workers, "vertical": vertical}, "conflict": conflict}


NONE = {"status": "none"}


def test_every_intent_and_fit_pair_follows_the_table():
    table = CFG["routing"]["decision_table"]
    for intent, f in itertools.product(INTENTS, FITS):
        r = decide(lead(), NONE, fit(f, "form", "text"), facts(intent, intent_quote="We want a demo.", team_size=None), None, CFG)
        expected = table[intent][f]
        if expected == "discard":
            assert r["route"] in ("discard", "sdr_qualify")
        else:
            assert r["route"] == expected, (intent, f)


def test_the_table_has_one_route_for_every_pair():
    table = CFG["routing"]["decision_table"]
    assert set(table) == set(INTENTS)
    assert all(set(table[i]) == set(FITS) for i in INTENTS)


def test_buying_with_strong_fit_goes_to_an_ae():
    assert decide(lead(), NONE, fit("strong", "enrichment", "enrichment"), facts(), None, CFG)["route"] == "ae_handoff"


@pytest.mark.parametrize("f", ["possible", "below_minimum", "outside_segments", "unknown"])
def test_buying_without_a_strong_fit_still_reaches_a_person(f):
    assert decide(lead(), NONE, fit(f, "form"), facts(), None, CFG)["route"] == "sdr_qualify"


def test_customer_overrides_everything_but_a_support_question_goes_to_the_csm():
    c = {"status": "customer"}
    assert decide(lead(), c, fit(), facts("support"), None, CFG)["route"] == "support_redirect"
    assert decide(lead(), c, fit(), facts("spam"), None, CFG)["route"] == "account_owner"
    assert decide(lead(), c, fit(), None, "invalid_output", CFG)["route"] == "account_owner"
    assert decide(lead(hits=[1]), c, fit(), facts("buying"), None, CFG)["route"] == "account_owner"


def test_open_deal_goes_to_the_deal_owner_route_for_any_intent():
    for i in INTENTS:
        assert decide(lead(), {"status": "open_deal"}, fit(), facts(i), None, CFG)["route"] == "account_owner"


def test_a_known_prospect_account_is_a_new_lead():
    assert decide(lead(), {"status": "known_prospect"}, fit("strong", "enrichment", "enrichment"), facts(), None, CFG)["route"] == "ae_handoff"


def test_a_failed_read_goes_to_an_sdr_with_the_reason():
    r = decide(lead(), NONE, fit(), None, "invalid_output", CFG)
    assert r["route"] == "sdr_qualify" and "invalid_output" in r["reasons"][0] and r["overrides"] == ["read_failed"]


def test_injection_flag_forces_an_sdr_never_an_ae_never_a_discard():
    for intent in INTENTS:
        r = decide(lead(hits=[{"field": "message", "phrase": "x"}]), NONE, fit("strong", "enrichment", "enrichment"), facts(intent), None, CFG)
        assert r["route"] == "sdr_qualify" and "instruction_flag" in r["overrides"]


def test_the_model_flagging_instruction_text_has_the_same_effect():
    assert decide(lead(), NONE, fit(), facts("buying", instruction_like=True), None, CFG)["route"] == "sdr_qualify"


def test_a_consultant_goes_to_an_sdr_even_with_a_strong_fit():
    r = decide(lead(), NONE, fit("strong", "enrichment", "enrichment"), facts("buying", for_third_party=True), None, CFG)
    assert r["route"] == "sdr_qualify" and "third_party" in r["overrides"]


def test_a_contradicting_form_goes_to_an_sdr():
    r = decide(lead(), NONE, fit("strong", "enrichment", "enrichment", conflict=True), facts("buying", team_size=700), None, CFG)
    assert r["route"] == "sdr_qualify" and "form_conflict" in r["overrides"]


def test_discard_is_blocked_when_company_data_says_strong_fit():
    r = decide(lead(), NONE, fit("strong", "enrichment", "enrichment"), facts("not_a_buyer"), None, CFG)
    assert r["route"] == "sdr_qualify" and "dismiss_guard" in r["overrides"]


def test_discard_is_blocked_when_the_message_states_a_real_team_size():
    r = decide(lead(), NONE, fit("unknown", None, None), facts("not_a_buyer", team_size=250), None, CFG)
    assert r["route"] == "sdr_qualify"


def test_nurture_is_blocked_when_the_message_states_a_team_size_or_a_near_start():
    assert decide(lead(), NONE, fit("unknown", None, None), facts("information", team_size=250), None, CFG)["route"] == "sdr_qualify"
    assert decide(lead(), NONE, fit("unknown", None, None), facts("information", timeline_bucket="within_quarter"), None, CFG)["route"] == "sdr_qualify"
    assert decide(lead(), NONE, fit("unknown", None, None), facts("information", timeline_bucket="later"), None, CFG)["route"] == "nurture"


def test_a_consultant_asking_for_information_still_reaches_a_person():
    assert decide(lead(), NONE, fit("unknown", None, None), facts("information", for_third_party=True), None, CFG)["route"] == "sdr_qualify"


def test_discard_is_blocked_when_the_intent_rests_on_a_form_field():
    r = decide(lead("We need a demo for 300 drivers."), NONE, fit("unknown", None, None), facts("not_a_buyer", intent_quote="Student"), None, CFG)
    assert r["route"] == "sdr_qualify" and "form field" in r["reasons"][-1]


def test_a_plain_vendor_is_discarded():
    r = decide(lead("We offer SEO."), NONE, fit("unknown", None, None), facts("not_a_buyer", intent_quote="We offer SEO."), None, CFG)
    assert r["route"] == "discard"


def test_dismiss_guard_can_be_turned_off_in_config():
    cfg = {**CFG, "routing": {**CFG["routing"], "dismiss_guard": False}}
    r = decide(lead(), NONE, fit("strong", "enrichment", "enrichment"), facts("spam"), None, cfg)
    assert r["route"] == "discard"


def test_support_without_a_match_is_redirected():
    assert decide(lead(), NONE, fit("unknown", None, None), facts("support"), None, CFG)["route"] == "support_redirect"


def test_information_with_strong_fit_gets_an_sdr_otherwise_nurture():
    assert decide(lead(), NONE, fit("strong", "enrichment", "enrichment"), facts("information"), None, CFG)["route"] == "sdr_qualify"
    assert decide(lead(), NONE, fit("unknown", None, None), facts("information"), None, CFG)["route"] == "nurture"
