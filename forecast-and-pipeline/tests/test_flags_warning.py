from datetime import date

from forecastlib.flags import flag_deal
from forecastlib.warning import build_units, precision_recall, lead_time_distribution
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


# Units fixture: Q2 2026 Mondays 13 Apr (79 days left, 12 wks), 18 May (44 days, 7 wks), 8 Jun (23 days, 4 wks)
Q = (2026, 2)


def units_fixture():
    deals = {"w": deal("w", amount=100, outcome="won", closed_ts=ts("2026-06-10T10:00")),                 # won: success
             "l": deal("l", amount=200, outcome="lost", closed_ts=ts("2026-06-01T10:00")),                # lost in quarter
             "s": deal("s", amount=400, outcome="open"),                                                   # slipped
             "s2": deal("s2", amount=800, outcome="won", closed_ts=ts("2026-07-20T10:00")),               # won after: slipped
             "w2": deal("w2", amount=50, outcome="won", closed_ts=ts("2026-06-20T10:00"))}
    flags = {date(2026, 4, 13): {"w": [], "l": ["pushed"], "s": [], "s2": [], "w2": ["stalled"]},   # 12 weeks to go
             date(2026, 5, 18): {"w": ["stalled"], "l": ["pushed"], "s": ["stalled"], "s2": [], "w2": []},  # 7 weeks
             date(2026, 6, 8): {"w": [], "s": ["pushed"], "s2": []}}                                        # 4 weeks
    return build_units(make_data(deals=deals), Q, flags)


def test_build_units_outcomes_and_lead():
    u = {x["deal_id"]: x for x in units_fixture()}
    assert u["w"]["failed"] is False and u["l"]["fail_type"] == "lost"
    assert u["s"]["fail_type"] == "slipped" and u["s2"]["fail_type"] == "slipped"
    assert u["l"]["first_flag_weeks"] == 12 and u["s"]["first_flag_weeks"] == 7 and u["s2"]["first_flag_weeks"] is None
    assert u["w2"]["first_flag_weeks"] == 12


def test_precision_recall_hand_computed():
    units = units_fixture()
    # lead >= 6 weeks: universe = all 5 deals (all seen at 12 weeks); failed = l, s, s2 (3); prevalence 0.6
    # flagged by then: l (12), s (7), w (7), w2 (12) = 4; true flags = l, s = 2
    r = precision_recall(units, 6)
    assert (r["universe"], r["flagged"], r["failed"], r["true_flags"]) == (5, 4, 3, 2)
    assert r["precision"] == 0.5 and abs(r["recall"] - 2 / 3) < 1e-9 and abs(r["lift"] - 0.5 / 0.6) < 1e-9
    assert r["failed_eur"] == 1400 and r["caught_eur"] == 600
    # lead >= 8 weeks: only flags raised at 12 weeks count: l (true), w2 (false)
    r8 = precision_recall(units, 8)
    assert (r8["flagged"], r8["true_flags"]) == (2, 1) and abs(r8["recall"] - 1 / 3) < 1e-9
    # single flag
    rp = precision_recall(units, 4, flag="pushed")     # pushed: l and s, both failed
    assert rp["precision"] == 1.0 and abs(rp["recall"] - 2 / 3) < 1e-9


def test_lead_time_distribution():
    d = lead_time_distribution(units_fixture())
    assert d["failed"] == 3 and d["flagged"] == 2 and d["never_flagged"] == 1
    assert d["by_weeks"] == {12: 1, 7: 1} and d["median_lead"] == 9.5 and d["lead_4_plus"] == 2


def test_ignoring_a_standing_flag_changes_lead_time():
    d = lead_time_distribution(units_fixture(), ignore=("pushed",))
    # l was only ever flagged 'pushed' and s only 'pushed' at 7 weeks and 'stalled' at 7 weeks: s stays, l drops out
    assert d["flagged"] == 1 and d["by_weeks"] == {7: 1}
    r = precision_recall(units_fixture(), 6, ignore=("pushed",))
    assert r["flagged"] == 3 and r["true_flags"] == 1       # w (stalled), w2 (stalled), s (stalled)


def test_best_case_baseline_needs_categories():
    from forecastlib.warning import baseline_best_case
    deals = {"x": deal("x", outcome="open"), "y": deal("y", outcome="won", closed_ts=ts("2026-05-01T10:00"))}
    from helpers import snap_row
    snaps = {date(2026, 4, 13): {"x": snap_row(category="Best Case"), "y": snap_row(category="Commit")}}
    data = make_data(deals=deals, snapshots=snaps)
    units = build_units(data, Q, {date(2026, 4, 13): {"x": [], "y": []}})
    b = baseline_best_case(units, 4)
    assert b["flagged"] == 1 and b["precision"] == 1.0 and b["recall"] == 1.0
