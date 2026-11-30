from datetime import date

import pytest

from forecastlib.track import (build_observations, team_rates, owner_records, shrink, commit_accuracy,
                               finished_quarters, fit_weights)
from helpers import deal, make_data, snap_row, ts

CATS = ["Commit", "Best Case", "Pipeline"]
BUCKETS = [[13, 9], [8, 5], [4, 1]]
FC = {"priors": {"Commit": 0.8, "Best Case": 0.3, "Pipeline": 0.05}, "prior_strength": 10}
Q1_END_WEEK = date(2026, 3, 30)


def fixture():
    q1 = (date(2026, 1, 5), date(2026, 2, 9), date(2026, 3, 30))     # 13, 8, 1 weeks to go
    inq = date(2026, 3, 20)
    snaps = {
        q1[0]: {"a": snap_row(category="Commit", expected=inq, amount=100), "b": snap_row(category="Best Case", expected=inq, amount=300),
                "c": snap_row(category="Commit", expected=date(2026, 5, 1))},
        q1[1]: {"a": snap_row(category="Commit", expected=inq, amount=100), "b": snap_row(category="Best Case", expected=inq, amount=300),
                "d": snap_row(category="Best Case", expected=inq)},
        q1[2]: {"b": snap_row(category="Commit", expected=inq, amount=300), "d": snap_row(category="Best Case", expected=inq)},
        date(2026, 4, 6): {"b": snap_row(category="Commit", expected=date(2026, 4, 20))},
    }
    deals = {"a": deal("a", owner="R04", outcome="won", closed_ts=ts("2026-03-10T10:00"), amount=100),
             "b": deal("b", owner="R04", amount=300),
             "c": deal("c", owner="R05", outcome="won", closed_ts=ts("2026-05-10T10:00")),
             "d": deal("d", owner="R05", outcome="won", closed_ts=ts("2026-04-05T10:00"), amount=200)}
    return make_data(deals=deals, snapshots=snaps)


AS_OF = date(2026, 4, 6)


def test_finished_quarters_excludes_current():
    assert finished_quarters(fixture(), AS_OF) == [(2026, 1)]
    assert finished_quarters(fixture(), date(2026, 3, 31)) == []      # Q1 ends 31 Mar: not before 31 Mar


def test_observations_hand_computed():
    obs = build_observations(fixture(), AS_OF, CATS, BUCKETS)
    got = {(o["deal_id"], o["bucket"]): (o["category"], o["won"]) for o in obs}
    assert got == {
        ("a", 0): ("Commit", True), ("a", 1): ("Commit", True), ("a", None): ("Commit", True),
        ("b", 0): ("Best Case", False), ("b", 1): ("Best Case", False), ("b", 2): ("Commit", False),
        ("b", None): ("Commit", False),                   # highest category ever
        ("d", 1): ("Best Case", False), ("d", 2): ("Best Case", False), ("d", None): ("Best Case", False),
    }                                                     # d won in Q2, so it counts as not won in Q1; c is never due in Q1


def test_no_lookahead_in_observations():
    data = fixture()
    base = build_observations(data, AS_OF, CATS, BUCKETS)
    # Changing the 6 Apr snapshot or the Q2 outcome must not change observations for Q1.
    data.snapshots[date(2026, 4, 6)]["b"]["category"] = "Pipeline"
    assert build_observations(data, AS_OF, CATS, BUCKETS) == base
    # The same data viewed from 31 Mar: Q1 is not finished, so there is nothing to learn from.
    assert build_observations(data, date(2026, 3, 31), CATS, BUCKETS) == []


def test_team_rates_hand_computed():
    obs = build_observations(fixture(), AS_OF, CATS, BUCKETS)
    t = team_rates(obs, CATS, BUCKETS, FC)
    # Commit, whole quarter: a won, b lost -> 1 of 2 -> (1 + 10 x 0.8) / 12 = 0.75
    assert t["all"]["Commit"]["rate"] == pytest.approx(0.75) and t["all"]["Commit"]["n"] == 2
    # Best Case, whole quarter: only d (lost) -> (0 + 10 x 0.3) / 11
    assert t["all"]["Best Case"]["rate"] == pytest.approx(3 / 11)
    # Commit in the first bucket: a won (1 of 1) -> (1 + 10 x 0.75) / 11
    assert t["bucket"][("Commit", 0)]["rate"] == pytest.approx(8.5 / 11)
    # No Pipeline observations: stays at the prior
    assert t["all"]["Pipeline"]["rate"] == pytest.approx(0.05)
    assert t["bucket"][("Pipeline", 2)]["rate"] == pytest.approx(0.05)


def test_owner_records_are_plain_counts():
    obs = build_observations(fixture(), AS_OF, CATS, BUCKETS)
    r = owner_records(obs, CATS, ["R04", "R05"])
    # R04 has 2 Commit deals (a won, b lost); R05 has none. Nothing is shrunk and nothing is weighted.
    assert r[("R04", "Commit")] == {"n": 2, "wins": 1, "rate": 0.5}
    assert r[("R05", "Commit")] == {"n": 0, "wins": 0, "rate": None}


def test_shrink():
    assert shrink(0, 0, 0.8, 10) == 0.8
    assert shrink(10, 10, 0.0, 10) == 0.5


def test_observation_amount_is_the_snapshot_amount_not_the_final_deal_amount():
    data = fixture()
    data.deals["a"]["amount"] = 99999                       # changed after the quarter: must not enter the observation
    obs = [o for o in build_observations(data, AS_OF, CATS, BUCKETS) if o["deal_id"] == "a" and o["bucket"] is None]
    assert obs[0]["amount"] == 100


def test_commit_accuracy_by_rep_and_euro():
    obs = build_observations(fixture(), AS_OF, CATS, BUCKETS)
    acc = commit_accuracy(obs)
    assert acc["R04"] == {"deals": 2, "won": 1, "eur": 400, "eur_won": 100, "rate": 0.5, "eur_rate": 0.25}
    assert commit_accuracy(obs, by=None)["team"]["deals"] == 2


def test_fit_weights_bundle():
    cfg = {"forecast": {**FC, "all_categories": CATS, "horizon_buckets": BUCKETS}}
    w = fit_weights(fixture(), AS_OF, cfg)
    assert w["quarters"] == [(2026, 1)] and set(w["reps"]) == {(r, c) for r in ("R04", "R05") for c in CATS}
