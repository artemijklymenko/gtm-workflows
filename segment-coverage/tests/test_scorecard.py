import pytest

from fixtures import history_for, make_deal, rep
from segcov import cells, load, scorecard
import os

from test_stats import _numeric_cdf

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))


def fixture():
    ds = []
    ds += [make_deal(f"A{i}", "R1" if i % 2 else "R3", "A", "won" if i < 6 else "lost") for i in range(20)]
    ds += [make_deal(f"B{i}", "R1" if i % 2 else "R2", "B", "won" if i < 3 else "lost") for i in range(10)]
    ds += [make_deal(f"C{i}", "R2" if i % 2 else "R3", "C", "lost") for i in range(20)]
    reps = [rep("R1", ["A", "B"]), rep("R2", ["B", "C"]), rep("R3", ["C", "A"])]
    return {"deals": ds, "history": history_for(ds), "snapshots": [], "reps": reps,
            "segments": [], "accounts": []}


def test_scorecard_statuses_hand_computed():
    t = fixture()
    a = cells.analyse(t, CFG, k=15)
    cov = load.current_map(t["reps"])
    rows = scorecard.segment_scorecard(a, t, CFG, cov)
    assert a["company_rate"] == pytest.approx(9 / 50)
    assert rows["A"]["slots"] == rows["B"]["slots"] == rows["C"]["slots"] == 2
    assert rows["A"]["bookings_per_slot"] == pytest.approx(300)
    assert rows["B"]["deal_count_ratio"] == pytest.approx(0.2 / (1 / 3))
    # segment C: 0 of 20, shrunk toward the company rate 0.18 -> Beta(2.7, 32.3); exact P(below 0.18), checked by numerical integration
    assert rows["C"]["p_below_company"] == pytest.approx(_numeric_cdf(2.7, 32.3, 0.18, 400000), abs=1e-5)
    assert rows["A"]["status"] == "keep"
    assert rows["B"]["status"] == "starved"
    assert rows["C"]["status"] == "sunset_candidate"


def test_alternatives_costed():
    row = {"slots": 3, "bookings": 900.0, "bookings_inbound_partner": 600.0, "open_pipeline": 50.0}
    full, inbound, one, reduced = scorecard.cost_alternatives(row)
    assert full["bookings_forgone"] == 900 and full["slots_freed"] == 3
    assert inbound["bookings_forgone"] == 300 and inbound["slots_freed"] == 2
    assert one["bookings_forgone"] == pytest.approx(600) and one["slots_freed"] == 2
    assert one["option"] == "One AE instead of 3"
    assert reduced["bookings_forgone"] == pytest.approx(300) and reduced["slots_freed"] == 1


def test_slot_counts():
    assert scorecard.slot_counts({"R1": {"A", "B"}, "R2": {"B"}}) == {"A": 1, "B": 2}


def test_regression_committed_data_scorecard():
    t = load.load_tables(CFG["data_dir_abs"])
    a = cells.analyse(t, CFG)
    rows = scorecard.segment_scorecard(a, t, CFG, load.current_map(t["reps"]))
    assert [s for s, r in rows.items() if r["status"] == "sunset_candidate"] == ["HC_MM"]
    assert rows["HC_MM"]["wins"] == 1 and rows["HC_MM"]["closed"] == 28
    assert rows["LOG_ENT"]["status"] == "watch"        # low win rate, but large deals carry the bookings
    assert sum(r["slots"] for r in rows.values()) == 20


def test_segment_test_uses_the_rate_its_source_mix_predicts():
    ds = [make_deal(f"a{i}", "R1" if i % 2 else "R2", "A", "won" if i < 10 else "lost", source="inbound") for i in range(20)]
    ds += [make_deal(f"b{i}", "R1" if i % 2 else "R2", "B", "won" if i < 2 else "lost", source="outbound_sdr") for i in range(20)]
    t = {"deals": ds, "history": history_for(ds), "snapshots": [], "reps": [rep("R1", ["A", "B"]), rep("R2", ["A", "B"])],
         "segments": [], "accounts": []}
    a = cells.analyse(t, CFG, k=15)
    rows = scorecard.segment_scorecard(a, t, CFG, load.current_map(t["reps"]))
    # company 12 of 40 = 0.30; outbound factor 0.10 / 0.30; B predicted 0.30 x 1/3 = 0.10 = its actual rate
    assert rows["B"]["mix_expected_rate"] == pytest.approx(0.10)
    # B: 2 of 20 at a predicted 0.10 -> Beta(3.5, 31.5); exact P(below 0.10) is a little above one half because the density is skewed
    assert rows["B"]["p_below_company"] == pytest.approx(_numeric_cdf(3.5, 31.5, 0.10, 400000), abs=1e-5)
    assert 0.5 < rows["B"]["p_below_company"] < 0.6
    assert rows["B"]["status"] != "sunset_candidate"
