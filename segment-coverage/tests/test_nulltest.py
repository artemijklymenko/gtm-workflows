import random

from fixtures import make_deal
from segcov import nulltest


def test_shuffle_keeps_outcomes_and_segment_counts():
    ds = [make_deal(f"d{i}", f"R{i % 3}", "A" if i < 6 else "B", "won" if i % 2 else "lost") for i in range(12)]
    out = nulltest.shuffle_owners(ds, random.Random(1))
    key = lambda d: d["deal_id"]
    a = {d["deal_id"]: d for d in ds}
    assert sorted(map(key, out)) == sorted(map(key, ds))
    assert all(d["outcome"] == a[d["deal_id"]]["outcome"] and d["segment_id"] == a[d["deal_id"]]["segment_id"] for d in out)
    for seg in "AB":
        assert sorted(d["owner_ae_id"] for d in out if d["segment_id"] == seg) == \
            sorted(d["owner_ae_id"] for d in ds if d["segment_id"] == seg)


def test_shuffle_is_deterministic_for_a_seed():
    ds = [make_deal(f"d{i}", f"R{i % 4}", "A", "won") for i in range(20)]
    a = nulltest.shuffle_owners(ds, random.Random(5))
    b = nulltest.shuffle_owners(ds, random.Random(5))
    assert [d["owner_ae_id"] for d in a] == [d["owner_ae_id"] for d in b]


# ---- counting and the null test itself ----
import os

import pytest

from fixtures import history_for, rep
from segcov import cells, load

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))


def planted_tables():
    """Segment A: R1 wins 0 of 20, R2 wins 10 of 20, R3 wins 4 of 20. One segment, three reps, inbound only."""
    ds = []
    for ae, wins in (("R1", 0), ("R2", 10), ("R3", 4)):
        ds += [make_deal(f"{ae}-{i}", ae, "A", "won" if i < wins else "lost") for i in range(20)]
    return {"deals": ds, "history": history_for(ds), "snapshots": [], "segments": [], "accounts": [],
            "reps": [rep("R1", ["A"]), rep("R2", ["A"]), rep("R3", ["A"])]}


def test_count_calls_counts_each_direction_once():
    a = cells.analyse(planted_tables(), CFG)
    below, above = nulltest.count_calls(a, CFG)
    assert (below, above) == (1, 1)          # R1 (0 of 20) below, R2 (10 of 20) above, R3 is average


def test_summarise_reports_flags_and_moves():
    a = cells.analyse(planted_tables(), CFG)
    got = nulltest.summarise(a, CFG, rule=lambda an: {"changes": [("drop", "R1", "A")]})
    assert got == {"below": 1, "above": 1, "any_flag": True, "any_removal_flag": True, "any_move": True}
    none = nulltest.summarise(a, CFG, rule=None)
    assert none["any_move"] is False


def test_null_test_counts_match_a_hand_run_of_the_same_shuffles():
    t = planted_tables()
    out = nulltest.null_test(t, CFG, runs=6, seed=3)
    rng = random.Random(3)
    below, above, flagged = [], [], 0
    for _ in range(6):
        sh = dict(t, deals=nulltest.shuffle_owners(t["deals"], rng))
        b, a_ = nulltest.count_calls(cells.analyse(sh, CFG), CFG)
        below.append(b)
        above.append(a_)
        flagged += (b + a_) > 0
    assert out["null_below_mean"] == pytest.approx(sum(below) / 6)
    assert out["null_above_mean"] == pytest.approx(sum(above) / 6)
    assert out["move_level"]["any_flag"] == pytest.approx(flagged / 6)
    assert (out["observed_below"], out["observed_above"]) == (1, 1)


def test_a_real_rep_effect_is_flagged_more_often_than_chance_does():
    out = nulltest.null_test(planted_tables(), CFG, runs=60, seed=11)
    assert out["null_below_mean"] < out["observed_below"] or out["null_above_mean"] < out["observed_above"]
    assert 0.0 <= out["move_level"]["any_flag"] <= 1.0


def test_move_level_rate_is_never_above_the_flag_rate_and_uses_the_rule():
    rule_below = lambda a: {"changes": [1] if nulltest.count_calls(a, CFG)[0] else []}
    out = nulltest.null_test(planted_tables(), CFG, runs=40, seed=5, rule=rule_below)
    assert out["move_level"]["any_move"] == pytest.approx(out["move_level"]["any_removal_flag"])
    assert out["move_level"]["any_move"] <= out["move_level"]["any_flag"]
    never = nulltest.null_test(planted_tables(), CFG, runs=10, seed=5, rule=lambda a: {"changes": []})
    assert never["move_level"]["any_move"] == 0.0 and never["observed_any_move"] is False
