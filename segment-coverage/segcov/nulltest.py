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
    """Number of covered cells called 'below' and 'above' (cells that could trigger a move)."""
    below = above = 0
    for c in analysis["cells"].values():
        call = cell_call(c, cfg)
        below += call == "below"
        above += call == "above"
    return below, above


def null_test(tables, cfg, runs=100, seed=7):
    """Observed calls versus the average under random owner shuffles. Returns a dict."""
    rng = random.Random(seed)
    obs = count_calls(cells_mod.analyse(tables, cfg), cfg)
    t = dict(tables)
    below, above, any_call = [], [], 0
    for _ in range(runs):
        t["deals"] = shuffle_owners(tables["deals"], rng)
        b, a = count_calls(cells_mod.analyse(t, cfg), cfg)
        below.append(b)
        above.append(a)
        any_call += (b + a) > 0
    return {"runs": runs, "observed_below": obs[0], "observed_above": obs[1],
            "null_below_mean": sum(below) / runs, "null_above_mean": sum(above) / runs,
            "null_share_with_any_call": any_call / runs,
            "null_below_ge_observed": sum(x >= obs[0] for x in below) / runs}
