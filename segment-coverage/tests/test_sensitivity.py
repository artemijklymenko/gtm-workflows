import os

import pytest

from segcov import cells, load, sensitivity
from test_nulltest import planted_tables

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))
RULE_ARGS = ({"R1": {"A"}, "R2": {"A"}, "R3": {"A"}}, {"R1": "M", "R2": "M", "R3": "M"}, set(), None)


def small_cfg(**sens):
    base = {"shrinkage_k": [5, 15], "false_flag_target": [0.25, 3.0], "min_deals_for_move": [12, 25], "leave_one_out": [True, False]}
    base.update(sens)
    return cells.with_overrides(CFG, sensitivity=base)


def test_settings_are_every_combination_of_the_varied_values():
    s = sensitivity.settings(small_cfg())
    assert len(s) == 2 * 2 * 2 * 2
    assert {tuple(sorted(x)) for x in s} == {("k", "leave_one_out", "min_deals", "target")}
    assert len({tuple(x.values()) for x in s}) == 16


def test_committed_config_varies_the_four_things_the_text_names():
    assert set(CFG["sensitivity"]) == {"shrinkage_k", "false_flag_target", "min_deals_for_move", "leave_one_out"}
    assert len(sensitivity.settings(CFG)) == 4 * 3 * 3 * 2


def test_each_varied_setting_changes_the_output_it_is_supposed_to_change():
    cfg = small_cfg()
    res = sensitivity.grid(planted_tables(), cfg, RULE_ARGS, null_runs=6)
    assert res["settings"] == 16 and len(res["rows"]) == 16
    rows = {(r["k"], r["target"], r["min_deals"], r["leave_one_out"]): r for r in res["rows"]}
    # minimum deals: cells have 20 closed deals, so a minimum of 25 flags nothing at any k, target or comparator
    assert all(r["flags"] == [] for r in res["rows"] if r["min_deals"] == 25)
    for k in (5, 15):
        for loo in (True, False):
            # the target: a stricter target never gives a lower bar, and a higher bar never flags more cells
            strict, loose = rows[(k, 0.25, 12, loo)], rows[(k, 3.0, 12, loo)]
            assert strict["bar"] >= loose["bar"]
            if strict["bar"] > loose["bar"]:
                assert len(strict["flags"]) <= len(loose["flags"])
    # every bar comes from the candidate list
    assert {r["bar"] for r in res["rows"]} <= set(CFG["bar_selection"]["candidates"])


def test_flag_counts_and_factor_summary_add_up():
    res = sensitivity.grid(planted_tables(), small_cfg(), RULE_ARGS, null_runs=4)
    assert sum(res["flag_counts"].values()) == sum(len(r["flags"]) for r in res["rows"])
    for factor in ("k", "target", "min_deals", "leave_one_out"):
        summary = sensitivity.by_factor(res, factor)
        assert sum(x["settings"] for x in summary.values()) == 16
    assert res["varied"]["false_flag_target"] == [0.25, 3.0]
