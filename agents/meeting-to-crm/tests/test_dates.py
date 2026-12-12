from datetime import date, timedelta

import pytest
from meetcrm.dates import find_dates, first_weekday_after, last_day, quarter

MON = date(2026, 10, 5)      # a Monday


def one(text, meeting=MON):
    found = find_dates(text, meeting)
    assert len(found) == 1, found
    return found[0]


def test_next_weekday_is_first_strictly_after_meeting():
    assert one("next Thursday").date == date(2026, 10, 8)
    assert one("on Monday").date == date(2026, 10, 12)          # same weekday goes a week on
    assert first_weekday_after(date(2026, 10, 8), 3) == date(2026, 10, 15)


def test_relative_dates_follow_the_meeting_date_not_the_run_date():
    a = one("by Friday", date(2026, 9, 21)).date
    b = one("by Friday", date(2026, 11, 23)).date
    assert a == date(2026, 9, 25) and b == date(2026, 11, 27)


def test_end_of_month_and_next_month():
    assert one("end of the month").date == date(2026, 10, 31)
    assert one("end of next month", date(2026, 12, 3)).date == date(2027, 1, 31)
    assert one("end of next month", date(2026, 12, 3)).kind == "month_end"


def test_in_n_weeks_and_days():
    assert one("in two weeks").date == MON + timedelta(days=14)
    assert one("in 10 days").date == MON + timedelta(days=10)
    assert one("tomorrow").date == date(2026, 10, 6)


def test_explicit_dates_and_year_rollover():
    assert one("sign by 15 January").date == date(2027, 1, 15)
    assert one("March 4").date == date(2027, 3, 4)
    assert one("2027-02-03").date == date(2027, 2, 3)
    assert one("12 Nov 2026").date == date(2026, 11, 12)
    assert one("on the 3rd of December").date == date(2026, 12, 3)


def test_month_only_is_last_day_and_marked():
    f = one("budget is released in February")
    assert f.date == date(2027, 2, 28) and f.kind == "month_only"
    assert one("in October").date == date(2026, 10, 31)          # still ahead in the meeting month


def test_may_and_march_as_words_are_not_months():
    assert find_dates("we may revisit it and march on", MON) == []
    assert one("in May").date == date(2027, 5, 31)


def test_numbers_that_are_not_dates():
    assert find_dates("they want 180 seats and 25 users", MON) == []
    assert find_dates("October 150 seats", MON) == []


def test_invalid_date_is_skipped_not_raised():
    assert find_dates("2026-02-31", MON) == []
    assert find_dates("31 February", MON) == []


def test_helpers():
    assert last_day(2028, 2) == date(2028, 2, 29)
    assert quarter(date(2026, 12, 31)) == (2026, 4) and quarter(date(2027, 1, 1)) == (2027, 1)


@pytest.mark.parametrize("text", ["", "no dates here", "next", "-"])
def test_no_dates(text):
    assert find_dates(text, MON) == []
