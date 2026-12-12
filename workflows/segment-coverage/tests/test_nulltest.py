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


def _table(means):
    return {"candidates": sorted({b for (_, b) in means}), "seeds": [1, 2], "runs": 10, "means": means}


def test_choose_bar_takes_the_lowest_candidate_that_meets_the_target():
    t = _table({(12, 0.8): [3.0, 3.2], (12, 0.9): [0.9, 0.7], (12, 0.95): [0.4, 0.5], (12, 0.975): [0.1, 0.1]})
    pick = nulltest.choose_bar(t, 0.5, 12)
    assert pick["bar"] == 0.95 and pick["met"]
    assert [r["bar"] for r in pick["rows"]] == [0.8, 0.9, 0.95, 0.975]
    assert pick["rows"][1]["mean"] == 0.8 and round(pick["rows"][1]["spread"], 6) == 0.2


def test_choose_bar_uses_the_target_exactly_and_the_average_of_the_seeds():
    t = _table({(12, 0.8): [0.4, 0.6], (12, 0.9): [0.1, 0.1]})
    assert nulltest.choose_bar(t, 0.5, 12)["bar"] == 0.8          # mean 0.5 is at the target
    assert nulltest.choose_bar(t, 0.49, 12)["bar"] == 0.9


def test_choose_bar_falls_back_to_the_strictest_when_nothing_meets_the_target():
    t = _table({(12, 0.8): [3, 3], (12, 0.9): [2, 2], (12, 0.95): [1, 1]})
    pick = nulltest.choose_bar(t, 0.5, 12)
    assert pick["bar"] == 0.95 and not pick["met"]


def test_bar_table_is_repeatable_and_a_stricter_bar_never_flags_more():
    from test_config_drives_output import CFG
    t = planted_tables()
    one = nulltest.bar_table(t, CFG, candidates=[0.8, 0.9, 0.95], runs=8, seeds=[3, 4])
    two = nulltest.bar_table(t, CFG, candidates=[0.8, 0.9, 0.95], runs=8, seeds=[3, 4])
    assert one["means"] == two["means"]
    for i in range(2):
        assert one["means"][(12, 0.8)][i] >= one["means"][(12, 0.9)][i] >= one["means"][(12, 0.95)][i]


# ---- the segment-level shuffle and its bar ----
def segment_fixture():
    """Two sources, three segments. Inbound wins 5 of 12, outbound 1 of 12."""
    ds = []
    for i in range(24):
        seg = "ABC"[i % 3]
        src = "inbound" if i < 12 else "outbound_sdr"
        won = (i % 12) < 5 if src == "inbound" else (i % 12) < 1
        ds.append(make_deal(f"d{i}", f"R{i % 2}", seg, "won" if won else "lost", source=src))
    return ds


def test_segment_shuffle_keeps_each_deals_segment_and_source_and_each_sources_wins():
    ds = segment_fixture()
    before = {d["deal_id"]: d for d in ds}
    out = nulltest.shuffle_outcomes_within_source(ds, random.Random(3))
    assert sorted(d["deal_id"] for d in out) == sorted(before)
    assert all(d["segment_id"] == before[d["deal_id"]]["segment_id"] and d["source"] == before[d["deal_id"]]["source"] for d in out)
    for src in ("inbound", "outbound_sdr"):
        assert sum(d["outcome"] == "won" for d in out if d["source"] == src) == sum(d["outcome"] == "won" for d in ds if d["source"] == src)
    assert [d["outcome"] for d in out] != [before[d["deal_id"]]["outcome"] for d in out]          # something moved


def test_segment_shuffle_leaves_every_segments_mix_predicted_rate_unchanged():
    from segcov import scorecard
    ds = segment_fixture()
    base = scorecard.segment_rate_tests(ds, 15)
    out = nulltest.shuffle_outcomes_within_source(ds, random.Random(9))
    after = scorecard.segment_rate_tests(out, 15)
    for s in "ABC":
        assert after[s]["mix_expected"] == pytest.approx(base[s]["mix_expected"])      # no segment effect can be created or removed in the expectation


def test_segment_bar_table_is_repeatable_and_chance_flags_fall_as_the_bar_rises():
    ds = segment_fixture()
    cfg = cells.with_overrides(CFG, segment_bar_selection={"candidates": [0.6, 0.8, 0.95], "runs": 60, "seeds": [1, 2]})
    t1 = nulltest.segment_bar_table(ds, cfg)
    t2 = nulltest.segment_bar_table(ds, cfg)
    assert t1["means"] == t2["means"]
    means = [sum(t1["means"][(None, b)]) / 2 for b in (0.6, 0.8, 0.95)]
    assert means[0] >= means[1] >= means[2]


def test_the_segment_rule_picks_the_lowest_bar_that_meets_the_target_or_the_strictest():
    table = {"candidates": [0.8, 0.9, 0.95, 0.975], "seeds": [7, 8], "runs": 10,
             "means": {(None, 0.8): [0.94, 0.93], (None, 0.9): [0.33, 0.31], (None, 0.95): [0.08, 0.09], (None, 0.975): [0.03, 0.01]}}
    pick = nulltest.choose_bar(table, 0.25, None)
    assert pick["bar"] == 0.95 and pick["met"]
    assert nulltest.choose_bar(table, 0.05, None)["bar"] == 0.975
    assert nulltest.choose_bar(table, 0.001, None)["bar"] == 0.975 and not nulltest.choose_bar(table, 0.001, None)["met"]
