from datetime import date

import pytest
from meetcrm.config import load_config
from meetcrm.extract import change
from meetcrm.validate import validate_changes

CFG = load_config()
MEET = date(2026, 10, 5)
DEAL = {"close_date": "2026-12-15", "seats": 100, "amount_eur": 50000, "next_step": None, "next_step_date": None, "stakeholders": [], "risks": [], "competitor": ""}
NOTE = "They expect to sign by 15 January. If we went to 500 seats would it cost less? Maren T is the IT lead. Competitor C-02 is in the mix."


def run(changes, note=NOTE, deal=DEAL):
    return validate_changes(changes, note, MEET, deal, CFG)


def reasons(dropped):
    return [d["reason"] for d in dropped]


def test_grounded_change_is_kept():
    kept, dropped = run([change("close_date", "They expect to sign by 15 January.", date="2027-01-15")])
    assert len(kept) == 1 and not dropped


def test_ungrounded_quote_is_dropped_and_counted():
    kept, dropped = run([change("close_date", "They will sign on the 3rd of March.", date="2027-03-03")])
    assert not kept and reasons(dropped) == ["ungrounded_quote"]


def test_empty_quote_is_never_grounded():
    kept, dropped = run([change("close_date", "", date="2027-01-15")])
    assert reasons(dropped) == ["ungrounded_quote"]


def test_model_flagged_hypothetical_is_dropped():
    kept, dropped = run([change("seats", "If we went to 500 seats", number=500, hyp=True)])
    assert not kept and reasons(dropped) == ["hypothetical"]


def test_hypothetical_cue_backstops_a_model_that_forgot_the_flag():
    kept, dropped = run([change("seats", "If we went to 500 seats would it cost less?", number=500, hyp=False)])
    assert not kept and reasons(dropped) == ["hypothetical_cue"]


def test_cue_backstop_only_applies_to_forecast_fields():
    note = "Maybe? Maren T is the IT lead."
    kept, _ = run([change("stakeholder", "Maren T is the IT lead.", text="Maren T", role="technical_lead")], note=note)
    assert len(kept) == 1


@pytest.mark.parametrize("d", ["2026-10-05", "2026-09-01", "2029-01-01", "not-a-date"])
def test_close_date_must_be_after_meeting_and_inside_range(d):
    kept, dropped = run([change("close_date", "They expect to sign by 15 January.", date=d)])
    assert not kept and reasons(dropped)[0] in ("date_out_of_range", "bad_date")


def test_next_step_date_range_is_shorter():
    kept, dropped = run([change("next_step", "They expect to sign by 15 January.", text="x", date="2027-06-01")])
    assert reasons(dropped) == ["date_out_of_range"]


def test_next_step_without_date_is_fine():
    kept, _ = run([change("next_step", "They expect to sign by 15 January.", text="send quote", date=None)])
    assert len(kept) == 1


@pytest.mark.parametrize("n", [0, -5, 6000, 12.5, None])
def test_seats_range_and_integer(n):
    kept, dropped = run([change("seats", "They expect to sign by 15 January.", number=n)])
    assert not kept and reasons(dropped) == ["number_out_of_range"]


def test_amount_range():
    assert run([change("amount", "They expect to sign by 15 January.", number=10)])[0] == []
    assert len(run([change("amount", "They expect to sign by 15 January.", number=60000)])[0]) == 1


def test_change_equal_to_the_record_is_dropped():
    kept, dropped = run([change("close_date", "They expect to sign by 15 January.", date="2026-12-15")])
    assert not kept and reasons(dropped) == ["no_change"]
    kept, dropped = run([change("seats", "They expect to sign by 15 January.", number=100)])
    assert reasons(dropped) == ["no_change"]


def test_known_stakeholder_and_competitor_are_no_change():
    deal = dict(DEAL, stakeholders=["Maren T:technical_lead"], competitor="C-02")
    kept, dropped = run([change("stakeholder", "Maren T is the IT lead.", text="Maren T", role="technical_lead"),
                         change("competitor", "Competitor C-02 is in the mix.", text="C-02")], deal=deal)
    assert not kept and reasons(dropped) == ["no_change", "no_change"]


def test_contradicting_close_dates_drop_both():
    note = "Maren T said signature by 1 Nov. Later legal said signature will be 12 Mar."
    kept, dropped = run([change("close_date", "Maren T said signature by 1 Nov.", date="2026-11-01"),
                         change("close_date", "Later legal said signature will be 12 Mar.", date="2027-03-12")], note=note)
    assert not kept and reasons(dropped) == ["contradiction", "contradiction"]


def test_same_value_twice_is_a_duplicate_not_a_contradiction():
    c = change("close_date", "They expect to sign by 15 January.", date="2027-01-15")
    kept, dropped = run([c, dict(c)])
    assert len(kept) == 1 and reasons(dropped) == ["duplicate"]


def test_only_one_next_step_survives_the_earliest_dated():
    note = "Next step: send the quote on 12 Oct. Next step: book a demo on 20 Oct."
    kept, dropped = run([change("next_step", "Next step: book a demo on 20 Oct.", text="book a demo", date="2026-10-20"),
                         change("next_step", "Next step: send the quote on 12 Oct.", text="send the quote", date="2026-10-12")], note=note)
    assert [k["date"] for k in kept] == ["2026-10-12"] and reasons(dropped) == ["other_next_step"]


def test_missing_values_are_dropped():
    kept, dropped = run([change("stakeholder", "Maren T is the IT lead.", text=None, role="technical_lead"), change("risk", "Maren T is the IT lead.", category=None)])
    assert reasons(dropped) == ["missing_value", "missing_value"]


def test_validation_never_raises_on_odd_changes():
    kept, dropped = run([change("close_date", "They expect to sign by 15 January.", date=None)])
    assert not kept and reasons(dropped) == ["bad_date"]
