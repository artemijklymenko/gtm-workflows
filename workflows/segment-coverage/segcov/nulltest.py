"""Permutation null test: how many cells would clear the bar if reps made no difference at all?"""
import random
from collections import defaultdict

from . import cells as cells_mod
from . import scorecard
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
            "observed_total": obs["below"] + obs["above"], "null_total_mean": (sum(tally["below"]) + sum(tally["above"])) / runs,
            "null_total_ge_observed": sum(b + a >= obs["below"] + obs["above"] for b, a in zip(tally["below"], tally["above"])) / runs,
            "observed_any_flag": obs["any_flag"], "observed_any_removal_flag": obs["any_removal_flag"],
            "observed_any_move": obs["any_move"],
            "move_level": {"any_flag": tally["any_flag"] / runs, "any_removal_flag": tally["any_removal_flag"] / runs,
                           "any_move": tally["any_move"] / runs}}


def count_flags(analysis, cfg, bar, min_deals):
    """Cells flagged (below plus above) at a given bar and minimum number of closed deals."""
    c = cells_mod.with_overrides(cfg, evidence={"bar_probability": bar, "min_deals_for_move": min_deals})
    return sum(cell_call(cell, c) != "none" for cell in analysis["cells"].values())


def bar_table(tables, cfg, candidates=None, runs=None, seeds=None, min_deals=None, k=None, leave_one_out=None):
    """Average chance flags per run at each candidate bar, from shuffled owners, for each seed.
    min_deals can be a list (the sensitivity grid needs several); the result is keyed by (min_deals, bar).
    Returns {"candidates", "seeds", "runs", "means": {(m, bar): [mean per seed]}}."""
    bs = cfg["bar_selection"]
    candidates = bs["candidates"] if candidates is None else candidates
    runs = bs["runs"] if runs is None else runs
    seeds = bs["seeds"] if seeds is None else seeds
    ms = [cfg["evidence"]["min_deals_for_move"]] if min_deals is None else ([min_deals] if isinstance(min_deals, int) else list(min_deals))
    means = {(m, b): [] for m in ms for b in candidates}
    for seed in seeds:
        rng = random.Random(seed)
        tot = {key: 0 for key in means}
        t = dict(tables)
        for _ in range(runs):
            t["deals"] = shuffle_owners(tables["deals"], rng)
            a = cells_mod.analyse(t, cfg, k=k, leave_one_out=leave_one_out)
            for (m, b) in tot:
                tot[(m, b)] += count_flags(a, cfg, b, m)
        for key in means:
            means[key].append(tot[key] / runs)
    return {"candidates": list(candidates), "seeds": list(seeds), "runs": runs, "means": means}


def choose_bar(table, target, min_deals):
    """The lowest candidate whose average chance flags per run (mean of the seeds) is at most the target.
    If none meets it, the strictest candidate. Returns {"bar", "met", "rows"} with one row per candidate."""
    rows = []
    for b in table["candidates"]:
        per_seed = table["means"][(min_deals, b)]
        rows.append({"bar": b, "per_seed": per_seed, "mean": sum(per_seed) / len(per_seed),
                     "spread": max(per_seed) - min(per_seed)})
    ok = [r for r in rows if r["mean"] <= target]
    pick = min(ok, key=lambda r: r["bar"]) if ok else max(rows, key=lambda r: r["bar"])
    return {"bar": pick["bar"], "met": bool(ok), "target": target, "rows": rows}


def shuffle_outcomes_within_source(closed, rng):
    """Copy of the closed deals with outcomes permuted among deals of the same source, across segments. Each deal keeps its
    segment and its source, and each source keeps its number of wins, so every segment's expected rate stays the rate its
    source mix predicts and no segment effect is left. This is the null for the segment question."""
    by_src = defaultdict(list)
    for d in closed:
        by_src[d["source"]].append(d)
    out = []
    for src, ds in by_src.items():
        outcomes = [d["outcome"] for d in ds]
        rng.shuffle(outcomes)
        for d, o in zip(ds, outcomes):
            nd = dict(d)
            nd["outcome"] = o
            out.append(nd)
    return out


def segment_bar_table(closed, cfg, candidates=None, runs=None, seeds=None, k=None):
    """Average chance flags per run at each candidate bar for the segment test, from outcomes shuffled within source.
    A chance flag is a segment whose probability of being below its mix-predicted rate reaches the bar. Same shape as bar_table
    (keyed by (None, bar)) so choose_bar can read it."""
    bs = cfg["segment_bar_selection"]
    candidates = bs["candidates"] if candidates is None else candidates
    runs = bs["runs"] if runs is None else runs
    seeds = bs["seeds"] if seeds is None else seeds
    k = cfg["evidence"]["shrinkage_k"] if k is None else k
    means = {(None, b): [] for b in candidates}
    for seed in seeds:
        rng = random.Random(seed)
        tot = {b: 0 for b in candidates}
        for _ in range(runs):
            tests = scorecard.segment_rate_tests(shuffle_outcomes_within_source(closed, rng), k)
            for b in candidates:
                tot[b] += sum(t["p_below"] >= b for t in tests.values())
        for b in candidates:
            means[(None, b)].append(tot[b] / runs)
    return {"candidates": list(candidates), "seeds": list(seeds), "runs": runs, "means": means}
