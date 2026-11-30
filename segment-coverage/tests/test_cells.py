import os

import pytest

from fixtures import tiny_tables
from segcov import cells, load

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = load.load_config(os.path.join(HERE, "..", "config.yaml"))


def test_tiny_cells_hand_computed():
    a = cells.analyse(tiny_tables(), CFG, k=15)
    assert a["company_rate"] == pytest.approx(0.3)
    r1, r2 = a["cells"][("R1", "S1")], a["cells"][("R2", "S1")]
    assert (r1["closed"], r1["wins"]) == (4, 2)
    assert r1["raw_rate"] == pytest.approx(0.5)
    assert r1["shrunk_rate"] == pytest.approx((2 + 4.5) / 19)
    assert r2["shrunk_rate"] == pytest.approx((1 + 4.5) / 21)
    assert r1["bookings"] == pytest.approx(100 + 200)
    assert r1["avg_won_size"] == pytest.approx(150)
    assert r1["label"] == "thin" and r2["label"] == "thin"


def test_single_source_means_mix_adjustment_changes_nothing():
    a = cells.analyse(tiny_tables(), CFG, k=15)
    c = a["cells"][("R1", "S1")]
    assert c["adj_wins"] == pytest.approx(2.0)
    assert c["shrunk_adj_rate"] == pytest.approx(c["shrunk_rate"])


def test_open_deal_counts_in_pipeline_not_in_rates():
    a = cells.analyse(tiny_tables(), CFG, k=15)
    c = a["cells"][("R2", "S1")]
    assert c["closed"] == 6
    assert c["pipeline"] == pytest.approx(6 * 300 + 100)


def test_larger_k_pulls_cell_closer_to_segment():
    lo = cells.analyse(tiny_tables(), CFG, k=2)["cells"][("R1", "S1")]["shrunk_rate"]
    hi = cells.analyse(tiny_tables(), CFG, k=60)["cells"][("R1", "S1")]["shrunk_rate"]
    assert abs(hi - 0.3) < abs(lo - 0.3)


def test_cell_with_no_deals_gets_segment_rate():
    t = tiny_tables()
    t["reps"].append({"rep_id": "R3", "role": "Account Executive", "manager_id": "M1",
                      "start_date": t["reps"][0]["start_date"], "covered": ["S1"],
                      "segments_covered": "S1", "quota": 1.0})
    c = cells.analyse(t, CFG, k=15)["cells"][("R3", "S1")]
    assert c["closed"] == 0 and c["shrunk_adj_rate"] == pytest.approx(0.3)
    assert c["p_above"] == pytest.approx(0.5)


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
    adj = cells.analyse(t, CFG, k=15)["cells"]
    raw = cells.analyse(t, CFG, k=15, adjust_mix=False)["cells"]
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
