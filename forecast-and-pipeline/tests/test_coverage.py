from datetime import date

import pytest

from forecastlib.coverage import quarterly_quota, coverage_at, stage_conversion, time_in_stage_by
from helpers import deal, make_data, snap_row, ts

REPS = {"R04": {"annual_quota_eur": 400000}, "R05": {"annual_quota_eur": 800000}, "R01": {"annual_quota_eur": None}}
S = date(2026, 5, 4)


def fixture():
    deals = {"w": deal("w", owner="R04", amount=50000, outcome="won", closed_ts=ts("2026-04-20T10:00")),
             "a": deal("a", owner="R04"), "b": deal("b", owner="R05"), "c": deal("c", owner="R05"),
             "d": deal("d", owner="R05")}
    snap = {"a": snap_row(amount=100000, category="Commit", expected=date(2026, 6, 1)),
            "b": snap_row(amount=200000, category="Best Case", expected=date(2026, 6, 1)),
            "c": snap_row(amount=300000, category="Pipeline", expected=date(2026, 6, 1)),
            "d": snap_row(amount=999999, category="Commit", expected=date(2026, 9, 1))}      # next quarter: not counted
    return make_data(deals=deals, snapshots={S: snap}, reps=REPS)


def test_quarterly_quota():
    assert quarterly_quota(REPS, 4) == 300000                 # (400,000 + 800,000) / 4, VP has no quota
    assert quarterly_quota(REPS, 4, "R04") == 100000


def test_coverage_hand_computed():
    c = coverage_at(fixture(), S, 4)
    # remaining quota = 300,000 - 50,000 = 250,000; pipeline = 100k + 200k + 300k = 600k -> 2.4
    assert c["remaining_quota"] == 250000 and c["pipeline"] == 600000 and c["coverage"] == pytest.approx(2.4)
    assert c["coverage_commit_best_case"] == pytest.approx(300000 / 250000)
    r = coverage_at(fixture(), S, 4, rep_id="R04")
    assert r["remaining_quota"] == 50000 and r["pipeline"] == 100000 and r["coverage"] == pytest.approx(2.0)


def test_coverage_none_when_quota_met():
    data = fixture()
    data.deals["w"]["amount"] = 400000
    assert coverage_at(data, S, 4)["coverage"] is None


def conv_fixture():
    def h(*stages):
        return [(ts("2026-01-01T00:00"), None, stages[0], 1)] + [
            (ts("2026-01-0%dT00:00" % (i + 2)), stages[i], s, 1) for i, s in enumerate(stages[1:])]
    history = {"a": h("Discovery", "Qualified", "Closed Won"),
               "b": h("Discovery", "Qualified"),                         # still open in Qualified
               "c": h("Discovery", "Closed Lost"),
               "d": h("Discovery", "Qualified", "Closed Lost"),
               "old": h("Discovery", "Qualified", "Closed Won")}
    stage_order = ["Discovery", "Qualified", "Closed Won"]
    deals = {"a": deal("a", outcome="won", source="inbound"), "b": deal("b", outcome="open", stage="Qualified", source="inbound"),
             "c": deal("c", outcome="lost", source="partner"), "d": deal("d", outcome="lost", source="partner"),
             "old": deal("old", outcome="won", cohort="pre_window")}
    return make_data(deals=deals, history=history), stage_order


def test_stage_conversion_hand_computed():
    data, order = conv_fixture()
    out = stage_conversion(data, order)["all"]
    # Discovery: reached by a, b, c, d (old excluded) = 4; advanced (reached Qualified): a, b, d = 3 -> 3/4
    assert out["stages"]["Discovery"]["reached"] == 4 and out["stages"]["Discovery"]["rate"] == 0.75
    # Qualified: reached a, b, d = 3; b is still open there so is left out: known 2; advanced to won: a -> 1/2
    assert out["stages"]["Qualified"]["open_here"] == 1 and out["stages"]["Qualified"]["rate"] == 0.5
    assert out["won"] == 1 and out["lost"] == 2 and out["win_rate"] == pytest.approx(1 / 3)


def test_stage_conversion_by_source():
    data, order = conv_fixture()
    out = stage_conversion(data, order, group_by="source")
    assert out["partner"]["stages"]["Discovery"]["rate"] == 0.5 and out["inbound"]["win_rate"] == 1.0


def test_time_in_stage_by_group():
    stays = [{"stage": "Qualified", "forward": True, "days": 10, "source": "x"},
             {"stage": "Qualified", "forward": True, "days": 30, "source": "x"},
             {"stage": "Qualified", "forward": False, "days": 99, "source": "x"},
             {"stage": "Qualified", "forward": True, "days": 5, "source": "y"}]
    assert time_in_stage_by(stays, "source") == {("x", "Qualified"): (20, 2), ("y", "Qualified"): (5, 1)}
    assert time_in_stage_by(stays, "source", min_n=2) == {("x", "Qualified"): (20, 2)}


def test_stage_conversion_can_exclude_a_source():
    data, order = conv_fixture()
    out = stage_conversion(data, order, exclude_sources=("partner",))["all"]
    # only a and b remain: Discovery reached 2, advanced 2; Qualified reached 2, b open, a advanced
    assert out["stages"]["Discovery"]["reached"] == 2 and out["win_rate"] == 1.0
