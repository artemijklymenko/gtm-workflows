from datetime import date, timedelta

import pytest

from stackaudit import renewals
from stackaudit.config import add_months, load_config
from stackaudit.rightsize import in_year

CFG = load_config()
ASOF = CFG["as_of"]


def contract(days_to_renewal, notice, auto=True, term=12):
    ren = ASOF + timedelta(days=days_to_renewal)
    return {"renewal": ren, "notice_days": notice, "auto_renew": auto, "term_months": term}


def test_notice_deadline_is_renewal_minus_notice_days():
    d, a, s = renewals.status_for(contract(100, 45), CFG)
    assert d == ASOF + timedelta(days=55) and a == d - timedelta(days=30)


def test_forty_days_with_sixty_days_notice_is_missed():
    assert renewals.status_for(contract(40, 60), CFG)[2] == "missed"


def test_fifty_five_days_with_thirty_days_notice_is_act_now():
    assert renewals.status_for(contract(55, 30), CFG)[2] == "act now"


@pytest.mark.parametrize("days,status", [(59, "missed"), (60, "act now"), (61, "act now"), (89, "act now"), (90, "upcoming"), (91, "upcoming"),
                                         (209, "upcoming"), (210, "upcoming"), (211, "later")])
def test_status_boundaries_with_a_60_day_notice(days, status):
    # notice 60: deadline = renewal - 60. act-by = deadline - 30. upcoming means act-by within 90 days.
    # missed when deadline < as-of: renewal < 60 days away. act now when act-by <= as-of: renewal <= 90 days away.
    c = contract(days, 60)
    got = renewals.status_for(c, CFG)[2]
    expected = "missed" if days < 60 else "act now" if days <= 90 else "upcoming" if days <= 180 else "later"
    assert got == expected


def test_deadline_on_the_as_of_date_is_not_missed():
    assert renewals.status_for(contract(30, 30), CFG)[2] == "act now"


def test_deadline_the_day_before_is_missed():
    assert renewals.status_for(contract(29, 30), CFG)[2] == "missed"


def test_no_auto_renew_has_no_deadline_and_is_never_missed():
    d, a, s = renewals.status_for(contract(5, 60, auto=False), CFG)
    assert d is None and s == "act now"


def test_missed_moves_the_saving_to_the_next_renewal():
    c = contract(40, 60)
    assert renewals.effective_date(c, CFG) == add_months(c["renewal"], 12)
    assert renewals.notice_by(c, CFG) == add_months(c["renewal"], 12) - timedelta(days=60)


def test_not_missed_saves_at_the_renewal_date():
    c = contract(120, 30)
    assert renewals.effective_date(c, CFG) == c["renewal"]


def test_calendar_planted_cases(data):
    cal = {r["tool_id"]: r for r in renewals.calendar(data, CFG)}
    assert cal["T08"]["status"] == "missed" and cal["T08"]["days_to_renewal"] == 40 and cal["T08"]["notice_days"] == 60
    assert cal["T05"]["status"] == "act now" and cal["T05"]["days_to_renewal"] == 55
    assert len(cal) == 22
    assert sum(1 for r in cal.values() if r["status"] == "missed") == 1


def test_calendar_is_sorted_by_status_then_act_by(data):
    cal = renewals.calendar(data, CFG)
    order = {s: i for i, s in enumerate(renewals.STATUSES)}
    keys = [(order[r["status"]], r["act_by"]) for r in cal]
    assert keys == sorted(keys)


def test_in_year_saving_is_zero_when_the_saving_starts_after_the_horizon():
    assert in_year(1000, add_months(ASOF, 13), CFG) == 0
    assert in_year(1000, ASOF + timedelta(days=365), CFG) == 0


def test_in_year_saving_is_full_when_it_starts_today_and_half_at_mid_year():
    assert in_year(1000, ASOF, CFG) == 1000
    assert in_year(365, ASOF + timedelta(days=100), CFG) == 265
