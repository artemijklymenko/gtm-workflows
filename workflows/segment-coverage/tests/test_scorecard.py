import os

import pytest
from fixtures import history_for, make_deal, rep
from test_stats import _numeric_cdf

from segcov import cells, load, scorecard

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))
CFG80 = cells.with_overrides(CFG, sunset={"win_rate_probability": 0.80})     # these fixtures pin the old 0.80 segment bar explicitly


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
    rows = scorecard.segment_scorecard(a, t, CFG80, cov)
    assert a["company_rate"] == pytest.approx(9 / 50)
    assert rows["A"]["slots"] == rows["B"]["slots"] == rows["C"]["slots"] == 2
    assert rows["A"]["bookings_per_slot"] == pytest.approx(300)
    assert rows["B"]["deal_count_ratio"] == pytest.approx(0.2 / (1 / 3))
    # segment C: 0 of 20, shrunk toward the company rate 0.18 -> Beta(2.7, 32.3); exact P(below 0.18), checked by numerical integration
    assert rows["C"]["p_below_fixed_expected"] == pytest.approx(_numeric_cdf(2.7, 32.3, 0.18, 400000), abs=1e-5)
    # the predicted rate is itself an estimate, so the honest probability sits between one half and the fixed-rate figure
    assert 0.5 < rows["C"]["p_below_company"] < rows["C"]["p_below_fixed_expected"]
    assert rows["A"]["status"] == "keep"
    assert rows["B"]["status"] == "starved"
    assert rows["C"]["status"] == "sunset_candidate"          # at a segment bar of 0.80 (P about 0.93)
    # at the committed bar (0.95) the same segment is a lead: close, shown in detail, never acted on
    assert scorecard.segment_scorecard(a, t, CFG, cov)["C"]["status"] == "lead"


def test_bookings_per_slot_alone_never_makes_a_segment_watch_or_a_candidate():
    t = fixture()
    a = cells.analyse(t, CFG, k=15)
    cov = load.current_map(t["reps"])
    # segment A books the least per slot of nothing here; force the ratio test to fire for every segment
    rows = scorecard.segment_scorecard(a, t, cells.with_overrides(CFG, sunset={"bookings_per_slot_ratio": 100.0, "win_rate_probability": 0.80}), cov)
    assert rows["A"]["bookings_ratio"] < 100 and rows["A"]["status"] == "keep"        # low bookings, rate not low: no status
    assert rows["C"]["status"] == "sunset_candidate"                                   # low rate and low bookings: candidate


def test_alternatives_costed_from_what_covering_aes_booked():
    row = {"slots": 3, "bookings": 900.0, "bookings_by_covering": 600.0, "won_by_covering": 4, "open_pipeline": 50.0}
    full, reduced = scorecard.cost_alternatives(row)
    assert full["bookings_at_stake"] == 600 and full["slots_freed"] == 3 and full["won_at_stake"] == 4
    assert reduced["bookings_at_stake"] == pytest.approx(200) and reduced["slots_freed"] == 1     # 3 AEs to 2: a third of the covering AEs' bookings
    assert reduced["option"].startswith("Reduce to 2 AEs")


def test_a_win_by_an_ae_who_does_not_cover_the_segment_is_not_a_cost_of_removing_coverage():
    ds = [make_deal(f"c{i}", "R1", "A", "lost") for i in range(10)] + [make_deal("w", "R2", "A", "won", amount=500)]
    ds += [make_deal(f"b{i}", "R1", "B", "won" if i < 3 else "lost", amount=200) for i in range(10)]
    t = {"deals": ds, "history": history_for(ds), "snapshots": [], "segments": [], "accounts": [],
         "reps": [rep("R1", ["A", "B"]), rep("R2", ["B"])]}
    a = cells.analyse(t, CFG, k=15)
    rows = scorecard.segment_scorecard(a, t, CFG, load.current_map(t["reps"]))
    assert rows["A"]["bookings"] == 500 and rows["A"]["won_deals"] == 1
    assert rows["A"]["bookings_by_covering"] == 0 and rows["A"]["won_by_covering"] == 0      # R2 won it and does not cover A
    assert rows["B"]["bookings_by_covering"] == 600 and rows["B"]["won_by_covering"] == 3


def test_weighted_open_pipeline_and_source_breakdown_hand_computed():
    assert scorecard.weighted_open_pipeline({"open_pipeline": 1000.0}, (0.04, 0.15)) == pytest.approx((40.0, 150.0))
    closed = ([make_deal(f"i{i}", "R1", "A", "won" if i < 2 else "lost", source="inbound") for i in range(10)]
              + [make_deal(f"o{i}", "R1", "A", "won" if i < 1 else "lost", source="outbound_sdr") for i in range(10)]
              + [make_deal(f"j{i}", "R1", "B", "won" if i < 4 else "lost", source="inbound") for i in range(10)])
    by = scorecard.company_rate_by_source(closed)
    assert by == {"inbound": pytest.approx(6 / 20), "outbound_sdr": pytest.approx(0.1)}
    rows = {x["source"]: x for x in scorecard.source_breakdown(closed, "A", by)}
    assert rows["inbound"]["expected"] == pytest.approx(3.0) and rows["inbound"]["wins"] == 2
    assert rows["outbound_sdr"]["expected"] == pytest.approx(1.0)


def test_loss_reasons_count_lost_deals_only():
    ds = [make_deal("a", "R1", "A", "lost"), make_deal("b", "R1", "A", "lost"), make_deal("c", "R1", "A", "won"), make_deal("d", "R1", "B", "lost")]
    ds[0]["loss_reason"], ds[1]["loss_reason"], ds[3]["loss_reason"] = "Price", "No decision", "Price"
    assert scorecard.loss_reasons(ds, "A") == {"Price": 1, "No decision": 1}
    assert scorecard.loss_reasons(ds) == {"Price": 2, "No decision": 1}


def test_slot_counts():
    assert scorecard.slot_counts({"R1": {"A", "B"}, "R2": {"B"}}) == {"A": 1, "B": 2}


def test_regression_committed_data_scorecard():
    t = load.load_tables(CFG["data_dir_abs"])
    a = cells.analyse(t, CFG)
    rows = scorecard.segment_scorecard(a, t, CFG, load.current_map(t["reps"]))
    # at the calibrated segment bar (0.95) nothing is a sunset candidate; Healthcare Mid-Market (0.94) is a lead
    assert [s for s, r in rows.items() if r["status"] == "sunset_candidate"] == []
    assert [s for s, r in rows.items() if r["status"] == "lead"] == ["HC_MM"]
    assert 0.90 < rows["HC_MM"]["p_below_company"] < CFG["sunset"]["win_rate_probability"]
    assert rows["HC_MM"]["wins"] == 1 and rows["HC_MM"]["closed"] == 28
    # at the old 0.80 bar it is a candidate
    rows80 = scorecard.segment_scorecard(a, t, CFG80, load.current_map(t["reps"]))
    assert [s for s, r in rows80.items() if r["status"] == "sunset_candidate"] == ["HC_MM"]
    # Logistics Enterprise: low win rate and large deals. Its probability of being below the predicted rate is 0.797, under even 0.80.
    assert rows["LOG_ENT"]["status"] == "keep" and 0.75 < rows["LOG_ENT"]["p_below_company"] < 0.80
    # Field Services SMB and Retail Mid-Market book little per slot (small deals) but win at or above their mix-predicted rate: no status
    assert rows["FS_SMB"]["status"] == "keep" and rows["RET_MM"]["status"] == "keep" and rows["FS_SMB"]["bookings_ratio"] < 0.6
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
    assert rows["B"]["p_below_fixed_expected"] == pytest.approx(_numeric_cdf(3.5, 31.5, 0.10, 400000), abs=1e-5)
    assert 0.4 < rows["B"]["p_below_company"] < 0.6
    assert rows["B"]["status"] != "sunset_candidate"
