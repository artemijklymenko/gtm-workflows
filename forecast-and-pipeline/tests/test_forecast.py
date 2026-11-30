from datetime import date

import pytest

from forecastlib.forecast import forecast_at, deals_due_in_quarter, deal_probability
from helpers import deal, make_data, snap_row, ts

CFG = {"forecast": {"horizon_buckets": [[13, 9], [8, 5], [4, 1]], "prior_strength": 10, "range_z": 1.2816}}
S = date(2026, 5, 4)                    # Monday, Q2, 9 weeks to go -> bucket 0 (13-9)


def weights():
    team = {"bucket": {(c, b): {"rate": r, "n": 20, "wins": 0}
                       for c, r in (("Commit", 0.5), ("Best Case", 0.2), ("Pipeline", 0.1)) for b in range(3)}}
    return {"team": team, "reps": {}}


def fixture():
    deals = {
        "w": deal("w", amount=1000, outcome="won", closed_ts=ts("2026-04-20T10:00")),    # won in Q2 before S
        "w2": deal("w2", amount=5000, outcome="won", closed_ts=ts("2026-05-04T00:00")),  # closes AT cutoff: not yet
        "w3": deal("w3", amount=7000, outcome="won", closed_ts=ts("2026-03-20T10:00")),  # won in Q1: not Q2
        "a": deal("a", owner="R04"), "b": deal("b", owner="R05"), "c": deal("c", owner="R04"),
        "d": deal("d", owner="R04"), "e": deal("e", owner="R04"), "f": deal("f", owner="R04")}
    snap = {"a": snap_row(amount=10000, category="Commit", expected=date(2026, 6, 15)),
            "b": snap_row(amount=20000, category="Commit", expected=date(2026, 6, 30)),
            "c": snap_row(amount=40000, category="Best Case", expected=date(2026, 5, 20)),
            "d": snap_row(amount=3000, category="Pipeline", expected=date(2026, 6, 1)),
            "e": snap_row(amount=9000, category="Commit", expected=date(2026, 7, 1)),     # next quarter: out
            "f": snap_row(amount=800, category="Commit", expected=date(2026, 4, 28))}     # overdue but in quarter
    return make_data(deals=deals, snapshots={S: snap})


def test_due_in_quarter_and_overdue():
    due, stale = deals_due_in_quarter(fixture(), S)
    assert sorted(d["deal_id"] for d in due) == ["a", "b", "c", "d", "f"]
    assert [d["deal_id"] for d in due if d["overdue"]] == ["f"] and stale == []


def test_raw_commit_is_won_plus_commit_at_face_value():
    f = forecast_at(fixture(), S, "raw_commit", weights(), CFG)
    assert f["won_to_date"] == 1000                      # w only
    assert f["expected"] == 1000 + 10000 + 20000 + 800    # commit in quarter, incl. overdue f; e is next quarter
    assert f["low"] is None


def test_team_weights_hand_computed():
    f = forecast_at(fixture(), S, "team_cb", weights(), CFG)
    # commit a, b, f at 0.5 on 30,800 = 15,400; best case c at 0.2 on 40,000 = 8,000; Pipeline d excluded
    assert f["expected"] == pytest.approx(1000 + 15400 + 8000)
    f2 = forecast_at(fixture(), S, "team_all", weights(), CFG)
    assert f2["expected"] == pytest.approx(1000 + 15400 + 8000 + 300)


def test_probability_is_capped_at_one():
    item = {"deal_id": "x", "category": "Commit", "owner": "R04"}
    w = weights()
    w["team"]["bucket"][("Commit", 0)]["rate"] = 1.7
    p, _ = deal_probability(item, "team_all", w, 0)
    assert p == 1.0


def test_range_brackets_expected_and_respects_bounds():
    f = forecast_at(fixture(), S, "team_cb", weights(), CFG)
    assert f["won_to_date"] <= f["low"] < f["expected"] < f["high"] <= f["won_to_date"] + 30800 + 40000
    # hand-computed Bernoulli part: a=10000,b=20000,f=800 at p=.5 and c=40000 at p=.2
    # var = .25 x (1e8 + 4e8 + 6.4e5) + .16 x 1.6e9 = 1.2516e8 + 2.56e8 ... check sd is above that floor
    var_bern = 0.25 * (10000 ** 2 + 20000 ** 2 + 800 ** 2) + 0.16 * 40000 ** 2
    assert f["sd"] >= var_bern ** 0.5


def test_won_amounts_ignore_future_closes():
    f = forecast_at(fixture(), S, "team_cb", weights(), CFG)
    assert f["won_to_date"] == 1000        # w2 closes at 00:00 on S so it is still open; w3 is a Q1 deal

