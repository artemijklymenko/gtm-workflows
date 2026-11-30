import os

import pytest

from fixtures import tiny_tables
from segcov import cells, load

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = load.load_config(os.path.join(HERE, "..", "config.yaml"))


def test_tiny_cells_hand_computed():
    a = cells.analyse(tiny_tables(), CFG, k=15, leave_one_out=False)
    assert a["company_rate"] == pytest.approx(0.3)
    r1, r2 = a["cells"][("R1", "S1")], a["cells"][("R2", "S1")]
    assert (r1["closed"], r1["wins"]) == (4, 2)
    assert r1["raw_rate"] == pytest.approx(0.5)
    assert r1["shrunk_adj_rate"] == pytest.approx((2 + 4.5) / 19)      # one source, so the mix adjustment changes nothing
    assert r2["shrunk_adj_rate"] == pytest.approx((1 + 4.5) / 21)
    assert r1["bookings"] == pytest.approx(100 + 200)
    assert r1["avg_won_size"] == pytest.approx(150)
    assert r1["label"] == "thin" and r2["label"] == "thin"


def test_single_source_means_mix_adjustment_changes_nothing():
    a = cells.analyse(tiny_tables(), CFG, k=15, leave_one_out=False)
    c = a["cells"][("R1", "S1")]
    assert c["adj_wins"] == pytest.approx(2.0)
    assert c["shrunk_adj_rate"] == pytest.approx((2 + 4.5) / 19)


def test_open_deal_counts_in_pipeline_not_in_rates():
    a = cells.analyse(tiny_tables(), CFG, k=15)
    c = a["cells"][("R2", "S1")]
    assert c["closed"] == 6
    assert c["pipeline"] == pytest.approx(6 * 300 + 100)


def test_larger_k_pulls_cell_closer_to_segment():
    lo = cells.analyse(tiny_tables(), CFG, k=2, leave_one_out=False)["cells"][("R1", "S1")]["shrunk_adj_rate"]
    hi = cells.analyse(tiny_tables(), CFG, k=60, leave_one_out=False)["cells"][("R1", "S1")]["shrunk_adj_rate"]
    assert abs(hi - 0.3) < abs(lo - 0.3)


def test_cell_with_no_deals_gets_segment_rate():
    t = tiny_tables()
    t["reps"].append({"rep_id": "R3", "role": "Account Executive", "manager_id": "M1",
                      "start_date": t["reps"][0]["start_date"], "covered": ["S1"],
                      "segments_covered": "S1", "quota": 1.0})
    c = cells.analyse(t, CFG, k=15, leave_one_out=False)["cells"][("R3", "S1")]
    assert c["closed"] == 0 and c["shrunk_adj_rate"] == pytest.approx(0.3)
    assert 0.4 < c["p_above"] < 0.6


def test_ramping_flag():
    t = tiny_tables()
    t["reps"][0]["start_date"] = __import__("datetime").date(2026, 6, 1)
    c = cells.analyse(t, CFG, k=15)["cells"][("R1", "S1")]
    assert c["ramping"] is True


def test_mix_adjustment_moves_a_cell_that_had_an_easy_mix():
    t = tiny_tables()
    # Rep R3 works 4 inbound deals and wins 2; R4 works 4 outbound deals and wins 0.5 on average.
    from fixtures import make_deal, history_for, rep
    ds = ([make_deal(f"i{i}", "R3", "S1", "won" if i < 2 else "lost") for i in range(4)]
          + [make_deal(f"p{i}", "R4", "S1", "won" if i < 1 else "lost", source="outbound_sdr") for i in range(4)])
    t["deals"] += ds
    t["history"] += history_for(ds)
    t["reps"] += [rep("R3", ["S1"]), rep("R4", ["S1"])]
    adj = cells.analyse(t, CFG, k=15, leave_one_out=False)["cells"]
    raw = cells.analyse(t, CFG, k=15, adjust_mix=False, leave_one_out=False)["cells"]
    assert adj[("R3", "S1")]["shrunk_adj_rate"] < raw[("R3", "S1")]["shrunk_adj_rate"]
    assert adj[("R4", "S1")]["shrunk_adj_rate"] > raw[("R4", "S1")]["shrunk_adj_rate"]


def test_regression_headline_numbers_on_committed_data():
    t = load.load_tables(CFG["data_dir_abs"])
    a = cells.analyse(t, CFG)
    assert len(a["closed"]) == 401
    assert a["company_rate"] == pytest.approx(60 / 401)
    c = a["cells"][("R07", "RET_MM")]
    assert (c["closed"], c["wins"]) == (23, 9)
    assert c["label"] == "moderate"
    assert a["segments"]["HC_MM"]["wins"] == 1


def _rep_index_fixture(spread):
    """One rep with 20 closed deals in two segments. All 9 wins in segment A when spread is False;
    5 in A and 4 in B when spread is True. The other rep wins 1 of 10 in A and 2 of 10 in B."""
    from fixtures import make_deal, history_for, rep
    ds = []
    for i in range(10):
        ds.append(make_deal(f"A{i}", "R1", "A", "won" if i < (5 if spread else 9) else "lost"))
        ds.append(make_deal(f"A2{i}", "R2", "A", "won" if i < 1 else "lost"))
    for i in range(10):
        ds.append(make_deal(f"B{i}", "R1", "B", "won" if spread and i < 4 else "lost"))
        ds.append(make_deal(f"B2{i}", "R2", "B", "won" if i < 2 else "lost"))
    t = {"deals": ds, "history": history_for(ds), "snapshots": [], "reps": [rep("R1", ["A", "B"]), rep("R2", ["A", "B"])],
         "segments": [], "accounts": []}
    return cells.analyse(t, CFG, k=15)["rep_index"]["R1"]


def test_rep_level_evidence_must_hold_without_the_best_cell():
    """A rep whose wins sit in one cell: the overall record looks good, and it does not hold once that cell is removed."""
    ri = _rep_index_fixture(spread=False)
    assert ri["best_segment"] == "A"
    assert ri["tail"] < 0.10                       # overall: unlikely for an average rep
    assert ri["wins_ex_best"] == 0 and ri["expected_ex_best"] > 0
    assert ri["tail_ex_best"] > 0.10               # without the best cell: nothing
    assert ri["holds_ex_best"] is False


def test_excluding_the_best_cell_removes_only_that_cells_deals():
    ri = _rep_index_fixture(spread=True)
    assert (ri["closed"], ri["wins"]) == (20, 9)
    assert (ri["closed_ex_best"], ri["wins_ex_best"]) == (10, 4)
    assert ri["best_segment"] == "A"


def test_leave_one_out_compares_each_rep_with_the_other_reps_hand_computed():
    a = cells.analyse(tiny_tables(), CFG, k=15, leave_one_out=True)
    r1, r2 = a["cells"][("R1", "S1")], a["cells"][("R2", "S1")]
    # R1 (2 of 4) is compared with R2's 1 of 6; R2 (1 of 6) with R1's 2 of 4
    assert r1["segment_rate"] == pytest.approx(1 / 6)
    assert r2["segment_rate"] == pytest.approx(0.5)
    assert r1["shrunk_adj_rate"] == pytest.approx((2 + 15 / 6) / 19)
    assert r2["shrunk_adj_rate"] == pytest.approx((1 + 7.5) / 21)
    assert r1["comparator"] == "other reps"


def test_a_rep_no_longer_sets_the_bar_they_are_judged_against():
    """R3 wins 0 of 20 and makes up most of the segment, so the whole-segment rate (5 of 30) is dragged down by R3's own deals.
    Against R4 alone (5 of 10) R3 looks worse. The other reps' rate rests on only 10 deals, so the two-sided probability
    is lower than the one that treats 50 percent as a known number."""
    from fixtures import make_deal, history_for, rep
    ds = [make_deal(f"x{i}", "R3", "S", "lost") for i in range(20)]
    ds += [make_deal(f"y{i}", "R4", "S", "won" if i < 5 else "lost") for i in range(10)]
    t = {"deals": ds, "history": history_for(ds), "snapshots": [], "segments": [], "accounts": [],
         "reps": [rep("R3", ["S"]), rep("R4", ["S"])]}
    whole = cells.analyse(t, CFG, k=15, leave_one_out=False)["cells"][("R3", "S")]
    loo = cells.analyse(t, CFG, k=15, leave_one_out=True)["cells"][("R3", "S")]
    assert whole["segment_rate"] == pytest.approx(5 / 30)
    assert loo["segment_rate"] == pytest.approx(0.5)
    assert loo["ref_closed"] == 10 and whole["ref_closed"] == 30
    assert 1 - loo["p_above_fixed_ref"] > 0.99               # the old one-sided answer
    assert 0.5 < loo["p_below"] < 1 - loo["p_above_fixed_ref"]   # honest about the 10 deals behind the comparator
