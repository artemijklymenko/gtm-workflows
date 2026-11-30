"""Behaviours a reader could change in config.yaml or in the code without the rest of the suite noticing.
Each test changes one setting on a small fixture and checks that the output changes the way the setting says."""
import copy
import datetime as dt
import os

import pytest

from fixtures import history_for, make_deal, rep
from segcov import assign, capacity, cells, decision, load, scorecard, stability
from test_nulltest import planted_tables

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))


def override(cfg=CFG, **sections):
    return cells.with_overrides(cfg, **sections)


# ---- the evidence bar, the minimum deals, the shrinkage strength ----
def test_the_evidence_bar_decides_whether_a_cell_is_flagged():
    a = cells.analyse(planted_tables(), CFG)
    c = a["cells"][("R1", "A")]                      # 0 of 20 against the other reps
    p = c["p_below"]
    assert 0.9 < p < 1
    assert stability.cell_call(c, override(evidence={"bar_probability": p - 1e-6})) == "below"
    assert stability.cell_call(c, override(evidence={"bar_probability": p + 1e-6})) == "none"


def test_the_minimum_deals_decides_whether_a_cell_can_be_flagged_or_dropped():
    a = cells.analyse(planted_tables(), CFG)
    c = a["cells"][("R1", "A")]
    assert c["closed"] == 20
    assert stability.cell_call(c, override(evidence={"min_deals_for_move": 20})) == "below"
    assert stability.cell_call(c, override(evidence={"min_deals_for_move": 21})) == "none"
    cov = {"R1": {"A"}, "R2": {"A"}, "R3": {"A"}}
    assert len(assign.drop_candidates(a, cov, override(evidence={"min_deals_for_move": 20}))) >= 1
    assert assign.drop_candidates(a, cov, override(evidence={"min_deals_for_move": 21})) == []


def test_the_shrinkage_strength_changes_the_probability_and_can_remove_a_flag():
    t = planted_tables()
    weak = cells.analyse(t, CFG, k=2)["cells"][("R1", "A")]["p_below"]
    strong = cells.analyse(t, CFG, k=200)["cells"][("R1", "A")]["p_below"]
    assert weak > CFG["evidence"]["bar_probability"] > strong


def test_the_comparator_setting_changes_the_reference_rate():
    t = planted_tables()
    loo = cells.analyse(t, override(evidence={"leave_one_out": True}))["cells"][("R1", "A")]
    whole = cells.analyse(t, override(evidence={"leave_one_out": False}))["cells"][("R1", "A")]
    assert loo["segment_rate"] == pytest.approx(14 / 40) and whole["segment_rate"] == pytest.approx(14 / 60)


def test_label_thresholds_drive_the_evidence_label():
    t = planted_tables()
    assert cells.analyse(t, CFG)["cells"][("R1", "A")]["label"] == "moderate"
    assert cells.analyse(t, override(evidence={"label_strong_min_deals": 20}))["cells"][("R1", "A")]["label"] == "strong"
    assert cells.analyse(t, override(evidence={"label_moderate_min_deals": 21}))["cells"][("R1", "A")]["label"] == "thin"


def test_the_interval_level_drives_the_interval_width():
    t = planted_tables()
    wide = cells.analyse(t, override(evidence={"interval_level": 0.99}))["cells"][("R2", "A")]
    narrow = cells.analyse(t, override(evidence={"interval_level": 0.80}))["cells"][("R2", "A")]
    assert wide["ci_hi"] - wide["ci_lo"] > narrow["ci_hi"] - narrow["ci_lo"]


def test_new_rep_months_drives_the_ramping_flag():
    t = planted_tables()
    t["reps"][0]["start_date"] = dt.date(2026, 3, 1)           # about 9 months before the as-of date
    assert cells.analyse(t, override(evidence={"new_rep_months": 12}))["cells"][("R1", "A")]["ramping"] is True
    assert cells.analyse(t, override(evidence={"new_rep_months": 6}))["cells"][("R1", "A")]["ramping"] is False


# ---- the per-AE and total change limits ----
def test_the_per_ae_change_limit_is_enforced_separately_from_the_total():
    cur = {"R1": {"A", "B"}, "R2": {"A", "B"}}
    new = {"R1": {"C", "D"}, "R2": {"A", "B"}}               # R1 changes 4 slots, total 4
    cfg = override(constraints={"max_slot_changes_total": 6, "max_slot_changes_per_ae": 2})
    assert not assign.within_change_limits(cur, new, cfg)
    cfg = override(constraints={"max_slot_changes_total": 6, "max_slot_changes_per_ae": 4})
    assert assign.within_change_limits(cur, new, cfg)
    cfg = override(constraints={"max_slot_changes_total": 3, "max_slot_changes_per_ae": 4})
    assert not assign.within_change_limits(cur, new, cfg)


def test_the_per_ae_limit_blocks_a_relocation_in_the_full_rule():
    c = lambda ae, seg, closed, p: {"rep_id": ae, "segment_id": seg, "closed": closed, "p_above": p, "p_below": 1 - p, "covers_now": True}
    a = {"cells": {("R1", "A"): c("R1", "A", 20, 0.05)}, "rep_index": {}}
    cov = {"R1": {"A", "B", "C"}, "R2": {"A", "B"}, "R3": {"B", "C"}, "R4": {"A", "C"}}
    mgr = {"R1": "M1", "R2": "M1", "R3": "M2", "R4": "M2"}
    ok = assign.propose_map(a, cov, mgr, set(), CFG)
    blocked = assign.propose_map(a, cov, mgr, set(), override(constraints={"max_slot_changes_per_ae": 0}))
    assert ok["changes"] == [("drop", "R1", "A")] and blocked["changes"] == [] and "exceed the change limit" in blocked["unresolved"][0]["why"]


# ---- the starved test uses the share of deals, not euros ----
def test_starved_segment_uses_deal_share_not_euro_pipeline():
    ds = []
    ds += [make_deal(f"a{i}", "R1" if i % 2 else "R2", "A", "won" if i < 6 else "lost", amount=100) for i in range(30)]
    ds += [make_deal(f"b{i}", "R1" if i % 2 else "R2", "B", "won" if i < 2 else "lost", amount=100000) for i in range(6)]
    t = {"deals": ds, "history": history_for(ds), "snapshots": [], "segments": [], "accounts": [],
         "reps": [rep("R1", ["A", "B"]), rep("R2", ["A", "B"])]}
    a = cells.analyse(t, CFG, k=15)
    rows = scorecard.segment_scorecard(a, t, CFG, load.current_map(t["reps"]))
    assert rows["B"]["pipeline_ratio"] > 1.5          # in euros B looks oversupplied
    assert rows["B"]["deal_count_ratio"] < 0.7        # in deals it is starved
    assert rows["B"]["status"] == "starved"
    assert rows["A"]["status"] != "starved"


# ---- the sunset thresholds ----
def sunset_fixture():
    ds = []
    ds += [make_deal(f"A{i}", "R1" if i % 2 else "R3", "A", "won" if i < 6 else "lost") for i in range(20)]
    ds += [make_deal(f"B{i}", "R1" if i % 2 else "R2", "B", "won" if i < 3 else "lost") for i in range(10)]
    ds += [make_deal(f"C{i}", "R2" if i % 2 else "R3", "C", "lost") for i in range(20)]
    reps = [rep("R1", ["A", "B"]), rep("R2", ["B", "C"]), rep("R3", ["C", "A"])]
    return {"deals": ds, "history": history_for(ds), "snapshots": [], "reps": reps, "segments": [], "accounts": []}


def status_for(cfg):
    t = sunset_fixture()
    a = cells.analyse(t, cfg, k=15)
    return scorecard.segment_scorecard(a, t, cfg, load.current_map(t["reps"]))["C"]["status"]


def test_sunset_needs_both_the_win_rate_probability_and_the_bookings_ratio():
    at80 = override(sunset={"win_rate_probability": 0.80})          # segment C: P below its predicted rate is about 0.93
    assert status_for(at80) == "sunset_candidate"
    assert status_for(CFG) == "lead"                                # the committed bar (0.95) is not met, the lead level (0.90) is
    assert status_for(override(sunset={"win_rate_probability": 0.80, "bookings_per_slot_ratio": 0.0})) == "watch"   # C books 0, which is not below 0
    assert status_for(override(sunset={"lead_probability": 0.99})) != "lead"
    assert status_for(override(sunset={"win_rate_probability": 0.9999})) != "sunset_candidate"


def test_starved_ratio_threshold_moves_a_segment_into_or_out_of_starved():
    t = sunset_fixture()
    a = cells.analyse(t, CFG, k=15)
    cov = load.current_map(t["reps"])
    assert scorecard.segment_scorecard(a, t, CFG, cov)["B"]["status"] == "starved"
    loose = override(sunset={"starved_pipeline_share_ratio": 0.1})
    assert scorecard.segment_scorecard(a, t, loose, cov)["B"]["status"] != "starved"


# ---- capacity ----
W1, W2 = dt.date(2026, 1, 5), dt.date(2026, 1, 12)
DEALS = {"d1": {"owner_ae_id": "R1", "segment_id": "S1"}, "d2": {"owner_ae_id": "R1", "segment_id": "S2"},
         "d3": {"owner_ae_id": "R2", "segment_id": "S1"}}
SNAPS = [{"snapshot_date": W1, "deal_id": x} for x in ("d1", "d2", "d3")] + [{"snapshot_date": W2, "deal_id": x} for x in ("d1", "d3")]


def test_the_capacity_percentile_drives_each_aes_capacity():
    aw, sw, weeks = capacity.weekly_open_counts(SNAPS, DEALS)
    p75, _ = capacity.ae_capacity(aw, weeks, ["R1", "R2"], CFG["capacity"]["load_percentile"])
    p50, _ = capacity.ae_capacity(aw, weeks, ["R1", "R2"], 0.5)
    assert p75["R1"] == pytest.approx(1.75) and p50["R1"] == pytest.approx(1.5)
    assert p75["R2"] == p50["R2"] == pytest.approx(1.0)


def test_over_and_spare_load_ratios_drive_the_status():
    aw, sw, weeks = capacity.weekly_open_counts(SNAPS, DEALS)
    per, typical = capacity.ae_capacity(aw, weeks, ["R1", "R2"], 0.75)
    dem = capacity.segment_demand(sw, weeks)
    cov = {"R1": {"S1", "S2"}, "R2": {"S1", "S2"}}
    base = capacity.load_view(cov, dem, per, typical, CFG)
    assert base["S1"]["status"] == "over" and base["S2"]["status"] == "spare"
    lax = override(capacity={"over_load_ratio": 2.0, "spare_load_ratio": 0.1})
    view = capacity.load_view(cov, dem, per, typical, lax)
    assert view["S1"]["status"] == "balanced" and view["S2"]["status"] == "balanced"


# ---- the stability cutoff ----
def test_the_stability_cutoff_decides_how_many_deals_the_partial_run_sees():
    t = planted_tables()
    for i, d in enumerate(t["deals"]):
        d["close_date"] = dt.date(2026, 3, 1) + dt.timedelta(days=i * 3)
    a = cells.analyse(t, CFG)
    cur = {"R1": {"A"}, "R2": {"A"}, "R3": {"A"}}
    res = assign.propose_map(a, cur, {"R1": "M", "R2": "M", "R3": "M"}, set(), CFG)
    early = stability.stability_check(t, override(stability={"cutoff_close_date": dt.date(2026, 4, 1)}), cur, {"R1": "M", "R2": "M", "R3": "M"}, set(), None, a, res)
    late = stability.stability_check(t, override(stability={"cutoff_close_date": dt.date(2026, 6, 1)}), cur, {"R1": "M", "R2": "M", "R3": "M"}, set(), None, a, res)
    assert early["closed_partial"] < late["closed_partial"] <= early["closed_full"]


# ---- thin cells cannot influence any step that leads to a recommendation ----
def test_a_thin_cell_with_an_extreme_probability_changes_no_step_of_the_recommendation():
    from pipeline_fixture import real_run
    res = real_run()
    a, cur = res["analysis"], res["current"]
    steps = lambda an: (
        [(w["cell"]["rep_id"], w["cell"]["segment_id"], w["call"]) for w in decision.watch_list(an, cur, CFG)],
        [(c["rep_id"], c["segment_id"]) for c in assign.drop_candidates(an, cur, CFG)],
        {seg: [(x[1]) for x in assign.add_candidates(an, cur, seg, CFG)] for seg in res["seg_names"]},
        assign.propose_map(an, cur, res["manager_of"], res["largest"], CFG)["changes"],
        [(o["cell"]["rep_id"], o["cell"]["segment_id"], [x["rep_id"] for x in o["candidates"]]) for o in decision.optional_line(an, cur, assign.propose_map(an, cur, res["manager_of"], res["largest"], CFG), CFG)],
        [(c["rep_id"], c["segment_id"]) for c in stability_flagged(an)])
    base = steps(a)
    thin = [k for k, c in a["cells"].items() if c["closed"] < CFG["evidence"]["min_deals_for_move"]]
    assert len(thin) >= 5
    for flip in ("p_above", "p_below"):
        b = copy.deepcopy(a)
        for k in thin:
            b["cells"][k]["p_above"], b["cells"][k]["p_below"] = (0.9999, 0.0001) if flip == "p_above" else (0.0001, 0.9999)
        assert steps(b) == base


def stability_flagged(an):
    return [c for c in an["cells"].values() if stability.cell_call(c, CFG) != "none"]


def test_the_comparator_prior_weight_decides_how_uncertain_the_other_reps_rate_is():
    t = planted_tables()
    loose = cells.analyse(t, override(evidence={"comparator_prior_weight": 1}))["cells"][("R1", "A")]["p_below"]
    tight = cells.analyse(t, override(evidence={"comparator_prior_weight": 5000}))["cells"][("R1", "A")]["p_below"]
    assert tight != loose
    # a huge prior weight pins the comparator at the company rate, not at the other reps' record
    assert 0 < loose < 1 and 0 < tight < 1
