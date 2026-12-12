from meetcrm.matching import match_note
from meetcrm.names import domain_of

ACC = {"A1": "Alpha Freight", "A2": "Beta Retail", "A3": "Gamma Care"}
DEALS = {"D1": {"account_id": "A1", "status": "open"}, "D2": {"account_id": "A2", "status": "open"},
         "D3": {"account_id": "A3", "status": "open"}, "D4": {"account_id": "A3", "status": "open"}, "D5": {"account_id": "A1", "status": "won"}}


def att(*names):
    return ["rep.one@nethbrook.example"] + [f"x.y@{domain_of(n)}" for n in names]


def test_deal_id_with_matching_domain():
    m = match_note({"deal_id": "D1", "attendees": att("Alpha Freight")}, DEALS, ACC)
    assert (m.status, m.deal_id) == ("matched", "D1")


def test_deal_id_with_wrong_domain_is_a_conflict():
    m = match_note({"deal_id": "D1", "attendees": att("Beta Retail")}, DEALS, ACC)
    assert (m.status, m.reason) == ("manual", "conflict")


def test_unknown_and_closed_deal_ids():
    assert match_note({"deal_id": "D99", "attendees": att("Alpha Freight")}, DEALS, ACC).reason == "unknown_deal"
    assert match_note({"deal_id": "D5", "attendees": att("Alpha Freight")}, DEALS, ACC).reason == "deal_closed"


def test_domain_match_with_one_open_deal():
    m = match_note({"deal_id": "", "attendees": att("Beta Retail")}, DEALS, ACC)
    assert (m.status, m.deal_id) == ("matched", "D2")


def test_two_open_deals_on_one_account_is_ambiguous():
    assert match_note({"deal_id": "", "attendees": att("Gamma Care")}, DEALS, ACC).reason == "ambiguous"


def test_two_accounts_in_one_meeting_is_ambiguous():
    assert match_note({"deal_id": "", "attendees": att("Alpha Freight", "Beta Retail")}, DEALS, ACC).reason == "ambiguous"


def test_unknown_domain_is_no_match():
    assert match_note({"deal_id": "", "attendees": ["a@nethbrook.example", "b@mail.example"]}, DEALS, ACC).reason == "no_match"


def test_internal_only_meeting_goes_to_a_person():
    assert match_note({"deal_id": "", "attendees": ["a@nethbrook.example"]}, DEALS, ACC).reason == "no_external_attendee"
    assert match_note({"deal_id": "D1", "attendees": []}, DEALS, ACC).reason == "no_external_attendee"


def test_account_with_only_a_closed_deal_has_no_open_deal():
    accounts = dict(ACC)
    deals = {"D5": {"account_id": "A1", "status": "won"}}
    assert match_note({"deal_id": "", "attendees": att("Alpha Freight")}, deals, accounts).reason == "no_open_deal"
