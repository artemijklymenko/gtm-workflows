from datetime import date

from forecastlib.flags import flag_deal
from helpers import deal, make_data, ts

CF = {"pushed_count": 2, "owner_record_min_deals": 20, "owner_record_below_team_share": 0.75, "late_weeks": 4,
      "early_stages": ["Discovery", "Qualified", "Solution Fit"]}
END = date(2026, 6, 30)


def item(expected, stage="Proposal"):
    return {"expected_close": expected, "stage": stage}


OK = {"n": 40, "wins": 20, "rate": 0.5}       # owner at the team rate
TEAM = 0.5


def test_each_flag_alone():
    assert flag_deal(item(date(2026, 5, 1)), END, 2, False, OK, TEAM, CF) == ["pushed"]
    assert flag_deal(item(date(2026, 5, 1)), END, 1, False, OK, TEAM, CF) == []
    assert flag_deal(item(date(2026, 5, 1)), END, 0, True, OK, TEAM, CF) == ["stalled"]
    assert flag_deal(item(date(2026, 5, 1)), END, 0, False, {"n": 40, "wins": 8, "rate": 0.2}, TEAM, CF) == ["rep_record"]


def test_owner_flag_needs_enough_deals_and_a_rate_below_the_limit():
    few = {"n": 19, "wins": 0, "rate": 0.0}
    assert flag_deal(item(date(2026, 5, 1)), END, 0, False, few, TEAM, CF) == []          # below the small-sample threshold
    assert flag_deal(item(date(2026, 5, 1)), END, 0, False, None, TEAM, CF) == []
    just_ok = {"n": 20, "wins": 7.5, "rate": 0.375}                                       # exactly 0.75 x team: not below
    assert flag_deal(item(date(2026, 5, 1)), END, 0, False, just_ok, TEAM, CF) == []
    assert flag_deal(item(date(2026, 5, 1)), END, 0, False, {"n": 20, "wins": 7, "rate": 0.35}, TEAM, CF) == ["rep_record"]


def test_late_early_stage_window_is_last_four_weeks():
    # last 4 weeks = 28 days ending 30 Jun: starts 3 Jun
    assert flag_deal(item(date(2026, 6, 3), "Qualified"), END, 0, False, OK, TEAM, CF) == ["late_early_stage"]
    assert flag_deal(item(date(2026, 6, 2), "Qualified"), END, 0, False, OK, TEAM, CF) == []
    assert flag_deal(item(date(2026, 6, 20), "Proposal"), END, 0, False, OK, TEAM, CF) == []      # not an early stage


def test_flags_combine():
    f = flag_deal(item(date(2026, 6, 20), "Discovery"), END, 3, True, {"n": 40, "wins": 4, "rate": 0.1}, TEAM, CF)
    assert f == ["pushed", "stalled", "rep_record", "late_early_stage"]
