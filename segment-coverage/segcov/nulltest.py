"""Permutation null test: how many cells would clear the bar if reps made no difference at all?"""
import random
from collections import defaultdict

from . import cells as cells_mod
from .stability import cell_call


def shuffle_owners(deals, rng):
    """Copy of the deals with owners shuffled among deals of the same segment. Outcomes, sources and
    amounts stay with the deal, so segment and source effects are kept and rep effects are removed."""
    by_seg = defaultdict(list)
    for d in deals:
        by_seg[d["segment_id"]].append(d)
    out = []
    for seg, ds in by_seg.items():
        owners = [d["owner_ae_id"] for d in ds]
        rng.shuffle(owners)
        for d, o in zip(ds, owners):
            nd = dict(d)
            nd["owner_ae_id"] = o
            out.append(nd)
    other = [d for d in deals if d["segment_id"] not in by_seg]
    return out + other


def count_calls(analysis, cfg):
    """Number of cells called 'below' and 'above' (cells that go on the watch list)."""
    below = above = 0
    for c in analysis["cells"].values():
        call = cell_call(c, cfg)
        below += call == "below"
        above += call == "above"
    return below, above


def summarise(analysis, cfg, rule):
    """What one analysis produces: cells flagged below, cells flagged above, and whether the full rule
    proposes any slot change. 'rule' maps an analysis to a propose_map style result, or is None."""
    below, above = count_calls(analysis, cfg)
    moves = len(rule(analysis)["changes"]) if rule else 0
    return {"below": below, "above": above, "any_flag": below + above > 0, "any_removal_flag": below > 0, "any_move": moves > 0}


def null_test(tables, cfg, runs=None, seed=None, rule=None):
    """Observed calls versus the same counts when owners are shuffled within each segment.
    Cell level: how many cells are flagged. Move level: how often there is any flag at all, any removal-side flag,
    and any slot change from the full rule. Returns a dict with the observed values and the shuffle rates."""
    nt = cfg["null_test"]
    runs = nt["runs"] if runs is None else runs
    rng = random.Random(nt["seed"] if seed is None else seed)
    obs = summarise(cells_mod.analyse(tables, cfg), cfg, rule)
    t = dict(tables)
    tally = {"below": [], "above": [], "any_flag": 0, "any_removal_flag": 0, "any_move": 0}
    for _ in range(runs):
        t["deals"] = shuffle_owners(tables["deals"], rng)
        r = summarise(cells_mod.analyse(t, cfg), cfg, rule)
        tally["below"].append(r["below"])
        tally["above"].append(r["above"])
        for key in ("any_flag", "any_removal_flag", "any_move"):
            tally[key] += r[key]
    return {"runs": runs, "observed_below": obs["below"], "observed_above": obs["above"],
            "null_below_mean": sum(tally["below"]) / runs, "null_above_mean": sum(tally["above"]) / runs,
            "null_share_with_any_call": tally["any_flag"] / runs,
            "null_below_ge_observed": sum(x >= obs["below"] for x in tally["below"]) / runs,
            "observed_any_flag": obs["any_flag"], "observed_any_removal_flag": obs["any_removal_flag"],
            "observed_any_move": obs["any_move"],
            "move_level": {"any_flag": tally["any_flag"] / runs, "any_removal_flag": tally["any_removal_flag"] / runs,
                           "any_move": tally["any_move"] / runs}}
