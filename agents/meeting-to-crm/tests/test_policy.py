from datetime import date

from meetcrm.config import load_config
from meetcrm.policy import action_name_for, auto_actions, decide, leaves_quarter

CFG = load_config()


def test_forecast_fields_always_need_approval():
    for f in ("close_date", "amount", "seats", "stage", "forecast_category"):
        assert decide(f, "stated", False, CFG)[0] == "approval", f


def test_low_risk_stated_fields_are_auto():
    for f in ("next_step", "stakeholder", "risk", "competitor", "meeting_log", "summary"):
        assert decide(f, "stated", False, CFG)[0] == "auto", f


def test_implied_is_never_auto_whatever_the_field():
    for f in ("next_step", "stakeholder", "risk", "competitor"):
        route, why = decide(f, "implied", False, CFG)
        assert route == "approval" and "implies" in why


def test_flagged_note_blocks_auto_apply():
    assert decide("next_step", "stated", True, CFG)[0] == "approval"


def test_unknown_field_is_never_auto():
    assert decide("something_new", "stated", False, CFG)[0] == "approval"


def test_review_variant_of_the_action_name():
    assert action_name_for("next_step", "auto", CFG) == "crm_set_next_step"
    assert action_name_for("next_step", "approval", CFG) == "crm_set_next_step_review"
    assert action_name_for("close_date", "approval", CFG) == "crm_update_close_date"


def test_auto_action_list_has_no_forecast_action():
    names = auto_actions(CFG)
    assert "crm_update_close_date" not in names and "crm_update_amount" not in names and "crm_update_seats" not in names
    assert "crm_set_next_step" in names and "crm_log_meeting" in names


def test_leaves_current_quarter():
    m = date(2026, 11, 10)
    assert leaves_quarter("2026-12-15", "2027-01-20", m)
    assert not leaves_quarter("2026-12-15", "2026-12-20", m)
    assert not leaves_quarter("2027-02-01", "2027-04-01", m)         # was not in this quarter to begin with
    assert not leaves_quarter("2026-12-15", "2026-11-30", m)         # pulled in
    assert not leaves_quarter("2026-12-15", "garbage", m)
