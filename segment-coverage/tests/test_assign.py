import copy
import os

import pytest

from segcov import assign, load

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))
MGR = {"R1": "M1", "R2": "M1", "R3": "M2", "R4": "M2"}


def cell(ae, seg, closed, p_above, covers=True):
    return {"rep_id": ae, "segment_id": seg, "closed": closed, "p_above": p_above, "p_below": 1 - p_above,
            "covers_now": covers}


def analysis(cells, rep_index=None):
    return {"cells": {(c["rep_id"], c["segment_id"]): c for c in cells}, "rep_index": rep_index or {}}


def cov(**kw):
    return {k: set(v) for k, v in kw.items()}


# ---- constraint checks ----
def test_constraints_clean_map_passes():
    c = cov(R1="AB", R2="BC", R3="CA", R4="AB")
    assert assign.check_constraints(c, MGR, set(), CFG) == []


def test_constraint_too_many_and_too_few_segments():
    c = cov(R1="ABCD", R2="BC", R3="CA", R4="A")
    msgs = assign.check_constraints(c, MGR, set(), CFG)
    assert any("R1 covers 4" in m for m in msgs) and any("R4 covers 1" in m for m in msgs)


def test_constraint_segment_needs_two_aes():
    c = cov(R1="AB", R2="AB", R3="AC", R4="BC")
    c["R3"] = {"A", "B"}
    c["R4"] = {"A", "B"}
    c["R1"] = {"A", "C"}
    c["R2"] = {"A", "B"}
    msgs = assign.check_constraints(c, MGR, set(), CFG)
    assert any(m.startswith("C has 1") for m in msgs)


def test_constraint_not_all_largest_segments_on_one_ae():
    c = cov(R1="ABC", R2="AB", R3="BC", R4="AC")
    msgs = assign.check_constraints(c, MGR, {"A", "B", "C"}, CFG)
    assert msgs == ["R1 covers 3 of the largest segments"]


def test_constraint_team_balance():
    c = cov(R1="ABC", R2="ABC", R3="AB", R4="BC")     # team M1: 6 slots, team M2: 4 -> gap 2, allowed
    assert assign.check_constraints(c, MGR, set(), CFG) == []
    c2 = cov(R1="ABC", R2="ABC", R3="AB", R4="AB")    # 6 versus 4 is fine; make 6 versus 3 impossible with min 2
    cfg = copy.deepcopy(CFG)
    cfg["constraints"]["max_team_slot_gap"] = 1
    assert any("team slot gap" in m for m in assign.check_constraints(c, MGR, set(), cfg))


def test_slot_changes_and_limits():
    cur = cov(R1="AB", R2="BC")
    new = cov(R1="AC", R2="BC")
    assert assign.slot_changes(cur, new) == [("add", "R1", "C"), ("drop", "R1", "B")]
    cfg = copy.deepcopy(CFG)
    cfg["constraints"]["max_slot_changes_total"] = 1
    assert not assign.within_change_limits(cur, new, cfg)
    assert assign.within_change_limits(cur, new, CFG)


# ---- candidates ----
def test_thin_cell_is_never_a_drop_or_add_candidate():
    a = analysis([cell("R1", "A", 8, 0.001), cell("R2", "A", 8, 0.999, covers=False)],
                 {"R2": {"closed": 8, "p_better": 0.5}})
    c = cov(R1="AB", R2="BC")
    assert assign.drop_candidates(a, c, CFG) == []
    assert assign.add_candidates(a, c, "A", CFG) == []


def test_thin_cell_never_triggers_a_move_in_the_full_rule():
    a = analysis([cell("R1", "A", 8, 0.001), cell("R3", "A", 8, 0.999, covers=False)])
    c = cov(R1="ABC", R2="AB", R3="BC", R4="AC")
    res = assign.propose_map(a, c, MGR, set(), CFG)
    assert res["moves"] == [] and res["changes"] == []


def test_inferred_needs_higher_bar():
    a = analysis([], {"R3": {"closed": 40, "p_better": 0.85}, "R4": {"closed": 40, "p_better": 0.95}})
    c = cov(R1="AB", R2="AB", R3="BC", R4="BC")
    got = assign.add_candidates(a, c, "A", CFG)
    assert [(k, ae) for k, _, ae, _ in got] == [("inferred", "R4")]


# ---- the greedy rule ----
def test_simple_swap_on_direct_evidence():
    a = analysis([cell("R1", "A", 20, 0.05), cell("R3", "A", 15, 0.90, covers=False)])
    c = cov(R1="ABC", R2="AB", R3="BC", R4="AC")
    res = assign.propose_map(a, c, MGR, set(), CFG)
    assert res["changes"] == [("drop", "R1", "A"), ("add", "R3", "A")]
    assert res["moves"][0]["add_kind"] == "direct"


def test_exchange_when_strong_ae_is_full():
    a = analysis([cell("R1", "A", 20, 0.05)], {"R3": {"closed": 40, "p_better": 0.95}})
    c = cov(R1="ABC", R2="ABD", R3="BCD", R4="AC")
    res = assign.propose_map(a, c, MGR, set(), CFG)
    assert res["proposed"]["R1"] == {"B", "C", "D"}
    assert res["proposed"]["R3"] == {"A", "B", "C"}
    assert res["moves"][0]["handed_segment"] == "D"
    assert assign.check_constraints(res["proposed"], MGR, set(), CFG) == []


def test_change_limit_blocks_swap():
    a = analysis([cell("R1", "A", 20, 0.05), cell("R3", "A", 15, 0.90, covers=False)])
    c = cov(R1="ABC", R2="AB", R3="BC", R4="AC")
    cfg = copy.deepcopy(CFG)
    cfg["constraints"]["max_slot_changes_total"] = 1
    res = assign.propose_map(a, c, MGR, set(), cfg, load_ok=lambda m: m == c)
    assert res["changes"] == [] and len(res["unresolved"]) == 1


def test_outright_drop_only_if_capacity_holds():
    a = analysis([cell("R1", "A", 20, 0.05)])
    c = cov(R1="ABC", R2="AB", R3="BC", R4="AC")
    ok = assign.propose_map(a, c, MGR, set(), CFG, load_ok=lambda m: True)
    no = assign.propose_map(a, c, MGR, set(), CFG, load_ok=lambda m: False)
    assert ok["changes"] == [("drop", "R1", "A")]
    assert no["changes"] == [] and no["unresolved"][0]["cell"]["rep_id"] == "R1"


def test_no_change_list_gives_reasons():
    a = analysis([cell("R1", "A", 8, 0.001), cell("R2", "A", 20, 0.5)])
    c = cov(R1="AB", R2="AB")
    res = {"moves": [], "unresolved": []}
    out = assign.no_change_cells(a, c, res, CFG)
    reasons = {(x["cell"]["rep_id"]): x["reason"] for x in out}
    assert reasons["R1"].startswith("evidence too thin")
    assert reasons["R2"].startswith("evidence not conclusive")


def test_exchange_hands_over_cell_is_not_listed_as_no_change():
    a = analysis([cell("R1", "A", 20, 0.05), cell("R3", "D", 15, 0.5)], {"R3": {"closed": 40, "p_better": 0.97}})
    c = cov(R1="ABC", R2="ABD", R3="BCD", R4="AC")
    res = assign.propose_map(a, c, MGR, set(), CFG)
    left = {(x["cell"]["rep_id"], x["cell"]["segment_id"]) for x in assign.no_change_cells(a, c, res, CFG)}
    assert ("R3", "D") not in left and ("R1", "A") not in left


def test_unresolved_reason_names_the_blocker():
    a = analysis([cell("R1", "A", 20, 0.05)])
    c = cov(R1="ABC", R2="AB", R3="BC", R4="AC")
    res = assign.propose_map(a, c, MGR, set(), CFG, load_ok=lambda m: False)
    assert "overload the segment" in res["unresolved"][0]["reason"]
