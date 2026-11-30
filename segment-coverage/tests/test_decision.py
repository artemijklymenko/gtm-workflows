import copy
import os

import pytest

from segcov import assign, decision, load

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))
CUR = {"R1": {"A", "B"}, "R2": {"A", "B"}, "R3": {"A", "B"}}


def cell(ae, seg, closed, wins, p_above):
    return {"rep_id": ae, "segment_id": seg, "closed": closed, "wins": wins, "p_above": p_above, "p_below": 1 - p_above,
            "covers_now": True, "shrunk_adj_rate": 0.1, "segment_rate": 0.1}


def fake(extra=()):
    cells = [cell("R1", "A", 19, 0, 0.03), cell("R1", "B", 28, 8, 0.6), cell("R2", "A", 18, 4, 0.6), cell("R3", "A", 15, 2, 0.5)]
    cells += list(extra)
    return {"cells": {(c["rep_id"], c["segment_id"]): c for c in cells},
            "segments": {"A": {"closed": 52}, "B": {"closed": 28}}}


def test_slot_arithmetic_always_adds_up():
    s = decision.slot_arithmetic(1, 1, 20)
    assert (s["dropped"], s["added"], s["unchanged"]) == (1, 1, 19)
    assert s["dropped"] + s["unchanged"] == 20
    assert decision.slot_sentence(0, 0, 20) == "0 dropped, 0 added, 20 unchanged"


def test_watch_list_shows_counter_evidence_and_deals_needed():
    w = decision.watch_list(fake(), CUR, CFG)
    assert [x["cell"]["rep_id"] for x in w] == ["R1"] and w[0]["call"] == "below"
    assert [(o["segment_id"], o["wins"], o["closed"]) for o in w[0]["other_cells"]] == [("B", 8, 28)]
    assert w[0]["more_deals"] == 12                      # strong label needs 6 more, a fresh sample needs 12
    # segment A: 52 closed deals in a year (about 4 quarters) shared by 3 AEs -> about 4.3 per AE per quarter
    assert w[0]["deals_per_quarter"] == pytest.approx(52 / decision.window_quarters(CFG) / 3)
    assert w[0]["quarters"] == 3


def test_deals_to_judge_uses_strong_label_when_it_is_further_away():
    assert decision.deals_to_judge({"closed": 12}, CFG) == 13
    assert decision.deals_to_judge({"closed": 24}, CFG) == 12


def test_watch_list_ignores_thin_cells_whatever_their_probability():
    thin = cell("R3", "B", 8, 0, 0.001)
    base = decision.watch_list(fake(), CUR, CFG)
    with_thin = decision.watch_list(fake([thin]), CUR, CFG)
    assert [x["cell"]["rep_id"] for x in with_thin] == [x["cell"]["rep_id"] for x in base]


def test_segment_action_for_a_sunset_candidate():
    sc = {"A": {"status": "keep", "slots": 3}, "B": {"status": "sunset_candidate", "slots": 3}}
    acts = decision.segment_actions(sc, CUR, CFG)
    assert acts == [{"segment_id": "B", "from_aes": 3, "to_aes": 2, "dropped": 1}]
