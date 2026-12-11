from datetime import date

import pytest

from forecastlib.coverage import quarterly_quota, coverage_at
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
