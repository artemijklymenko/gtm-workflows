from datetime import date, datetime, time

import pytest

from leadqual.common import BUILD, load_config
from leadqual.crm import Crm
from leadqual.worktime import WorkCalendar

CFG = load_config()
CRM = Crm(inputs_dir=BUILD / "inputs")
CAL = WorkCalendar(CFG, CRM)
REP = "R04"                      # an AE employed for the whole window


def free_rep_days():
    """A Monday to Friday run with no absence, so the tests do not depend on the generated leave."""
    d = date(2026, 9, 7)
    while True:
        if all(CAL.rep_day(REP, date.fromordinal(d.toordinal() + i)) for i in range(5)):
            return d
        d = date.fromordinal(d.toordinal() + 7)


MON = free_rep_days()


def at(offset_days, h, m=0):
    return datetime.combine(date.fromordinal(MON.toordinal() + offset_days), time(h, m))


def test_weekend_and_holiday_are_not_company_days():
    assert not CAL.company_day(date(2026, 10, 10)) and not CAL.company_day(date(2026, 10, 12)) and CAL.company_day(date(2026, 10, 13))


def test_in_hours_boundaries():
    assert CAL.in_hours(REP, at(0, 9, 0)) and CAL.in_hours(REP, at(0, 17, 29)) and not CAL.in_hours(REP, at(0, 17, 30)) and not CAL.in_hours(REP, at(0, 8, 59))


def test_working_minutes_inside_one_day():
    assert CAL.working_minutes(REP, at(0, 10), at(0, 10, 25)) == 25


def test_working_minutes_skip_the_night_and_the_weekend():
    assert CAL.working_minutes(REP, at(0, 17, 0), at(1, 9, 30)) == 30 + 30
    assert CAL.working_minutes(REP, at(4, 17, 0), at(7, 9, 15)) == 30 + 15


def test_add_working_minutes_rolls_over_to_the_next_morning():
    assert CAL.add_working_minutes(REP, at(0, 17, 20), 20) == at(1, 9, 10)


def test_add_working_minutes_from_the_evening_waits_for_the_morning():
    assert CAL.add_working_minutes(REP, at(0, 20, 0), 15) == at(1, 9, 15)


def test_next_open_during_hours_is_now_and_after_hours_is_tomorrow():
    assert CAL.next_open(REP, at(0, 11)) == at(0, 11) and CAL.next_open(REP, at(0, 19)) == at(1, 9)


def test_an_absent_rep_is_skipped_until_return():
    crm = Crm(inputs_dir=BUILD / "inputs")
    crm.absences["R04"] = [(date.fromordinal(MON.toordinal() + 1), date.fromordinal(MON.toordinal() + 2))]
    cal = WorkCalendar(CFG, crm)
    assert cal.next_open("R04", at(0, 18)) == at(3, 9)
    assert cal.working_minutes("R04", at(0, 17), at(3, 9, 10)) == 30 + 10


def test_a_rep_who_has_left_is_never_at_work():
    assert CAL.next_open("R11", datetime(2026, 11, 3, 10)) is None
    assert CAL.add_working_minutes("R11", datetime(2026, 11, 3, 10), 5) is None


def test_a_rep_who_has_not_started_is_not_at_work_before_the_start_date():
    assert not CAL.rep_day("R22", date(2026, 10, 15)) and CAL.rep_day("R22", date(2026, 10, 20)) in (True, False)


@pytest.mark.parametrize("t,expected", [(datetime(2026, 10, 7, 10), date(2026, 10, 7)), (datetime(2026, 10, 7, 18), date(2026, 10, 8)), (datetime(2026, 10, 9, 18), date(2026, 10, 13)),
                                        (datetime(2026, 10, 10, 11), date(2026, 10, 13)), (datetime(2026, 10, 12, 10), date(2026, 10, 13))])
def test_next_company_day(t, expected):
    assert CAL.next_company_day(t) == expected
