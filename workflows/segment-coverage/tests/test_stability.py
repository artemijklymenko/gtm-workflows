from segcov import cells, stability
import os
from segcov import load

CFG = cells.with_overrides(load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml")),
                           evidence={"bar_probability": 0.90})       # fixed here so these tests do not move when the selection rule does


def c(closed, p_above):
    return {"closed": closed, "p_above": p_above, "p_below": 1 - p_above}


def test_cell_call_respects_minimum_deals_and_bar():
    assert stability.cell_call(c(8, 0.001), CFG) == "none"       # thin
    assert stability.cell_call(c(20, 0.05), CFG) == "below"
    assert stability.cell_call(c(20, 0.92), CFG) == "above"
    assert stability.cell_call(c(20, 0.50), CFG) == "none"


def test_compare_calls_flags_flips():
    part = {("R1", "A"): c(14, 0.1), ("R2", "A"): c(14, 0.5)}
    full = {("R1", "A"): c(20, 0.5), ("R2", "A"): c(20, 0.5)}
    out = {x["cell"]: x for x in stability.compare_calls(part, full, CFG)}
    assert out[("R1", "A")]["flipped"] and out[("R1", "A")]["partial"] == "below" and out[("R1", "A")]["full"] == "none"
    assert not out[("R2", "A")]["flipped"]


def test_compare_moves_held_new_and_vanished():
    p = [("drop", "R1", "A"), ("add", "R2", "A")]
    f = [("drop", "R1", "A"), ("add", "R3", "A")]
    r = stability.compare_moves(p, f)
    assert r["held"] == [("drop", "R1", "A")]
    assert r["only_full"] == [("add", "R3", "A")]
    assert r["only_partial"] == [("add", "R2", "A")]
