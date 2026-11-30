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


def test_segment_action_for_a_sunset_candidate_names_the_anomaly_and_where_capacity_could_go():
    from fixtures import make_deal
    closed = ([make_deal(f"i{i}", "R1", "B", "lost", source="inbound") for i in range(10)]
              + [make_deal(f"o{i}", "R1", "B", "won" if i < 2 else "lost", source="outbound_sdr") for i in range(10)]
              + [make_deal(f"j{i}", "R2", "A", "won" if i < 6 else "lost", source="inbound") for i in range(10)])
    for d in closed:
        d["loss_reason"] = "No decision"
    sc = {"A": {"status": "keep", "slots": 3},
          "B": {"status": "sunset_candidate", "slots": 3, "open_deals": 2, "open_pipeline": 1000.0, "win_rate": 0.1, "mix_expected_rate": 0.3}}
    cap = {"A": {"ae_gap": 0.2}, "B": {"ae_gap": -0.5}, "C": {"ae_gap": 0.4}, "D": {"ae_gap": 0.05}}
    acts = decision.segment_actions(sc, CUR, CFG, closed, cap)
    a = acts[0]
    assert (a["segment_id"], a["from_aes"], a["to_aes"], a["dropped"]) == ("B", 3, 2, 1)
    assert a["added"] == 1 and a["acts"]      # in CUR every AE covers exactly the minimum of two segments, so whoever leaves needs another one
    assert a["anomaly"]["source"] == "inbound"                      # 0 of 10 won where 3 were expected at the company inbound rate
    assert a["capacity_targets"] == [("C", 0.4), ("A", 0.2)]       # short segments only, largest first, two of them
    assert a["open_weighted"] == pytest.approx((100.0, 300.0))
    assert a["loss_reasons"] == {"No decision": 18}


def test_cut_effect_adds_a_slot_only_when_the_leaver_would_fall_below_the_minimum():
    three_each = {"R1": {"A", "B", "C"}, "R2": {"A", "B", "D"}, "R3": {"A", "C", "D"}}
    e = decision.cut_effect(three_each, "A", CFG)
    assert (e["from_aes"], e["to_aes"], e["dropped"], e["added"]) == (3, 2, 1, 0)     # all three have a spare segment: nothing added
    mixed = {"R1": {"A", "B"}, "R2": {"A", "B", "C"}, "R3": {"A", "B"}}
    assert decision.cut_effect(mixed, "A", CFG)["added"] == 0                          # one AE with a spare segment can be the leaver
    tight = {"R1": {"A", "B"}, "R2": {"A", "C"}, "R3": {"A", "D"}}
    assert decision.cut_effect(tight, "A", CFG)["added"] == 1
    assert decision.cut_effect(tight, "B", CFG) == {"from_aes": 1, "to_aes": 1, "dropped": 0, "added": 0, "spare_aes": [], "covering": ["R1"]}


def test_a_lead_segment_changes_no_slots_but_shows_what_a_cut_would_do():
    from fixtures import make_deal
    closed = [make_deal(f"i{i}", "R1", "B", "lost") for i in range(10)] + [make_deal(f"j{i}", "R2", "A", "won") for i in range(5)]
    sc = {"A": {"status": "keep", "slots": 3},
          "B": {"status": "lead", "slots": 3, "open_deals": 0, "open_pipeline": 0.0, "win_rate": 0.0, "mix_expected_rate": 0.2}}
    three_each = {"R1": {"A", "B", "C"}, "R2": {"A", "B", "D"}, "R3": {"A", "B", "C"}}
    a = decision.segment_actions(sc, three_each, CFG, closed, {})[0]
    assert a["status"] == "lead" and not a["acts"]
    assert (a["dropped"], a["added"], a["from_aes"], a["to_aes"]) == (0, 0, 3, 3)
    assert (a["what_if"]["dropped"], a["what_if"]["added"], a["cut_to_aes"]) == (1, 0, 2)
