"""Expected impact of a proposed map, with a range, and the sensitivity grid."""
import random
from collections import defaultdict

from . import assign, cells as cells_mod
from .stats import beta_mean_sd, percentile


def expected_flow(analysis):
    """Closed new-business deals per segment in the observed 12 months. Assumed flat for next year."""
    flow = defaultdict(int)
    for d in analysis["closed"]:
        flow[d["segment_id"]] += 1
    return dict(flow)


def cell_posteriors(analysis, coverage_maps, k):
    """Beta parameters for every (ae, segment) used by any map. A cell with no history gets the
    segment rate as prior, worth k deals."""
    post = {}
    for cov in coverage_maps:
        for ae, segs in cov.items():
            for s in segs:
                if (ae, s) in post:
                    continue
                c = analysis["cells"].get((ae, s))
                if c:
                    post[(ae, s)] = (c["post_a"], c["post_b"])
                else:
                    p = max(analysis["segment_rate"][s], 0.01)
                    post[(ae, s)] = (k * p, k * (1 - p))
    return post


def wins_under_map(coverage, flow, rates):
    """Expected wins when each segment's deals are split evenly among the AEs covering it.
    rates: (ae, segment) -> win rate."""
    n_ae = defaultdict(int)
    for segs in coverage.values():
        for s in segs:
            n_ae[s] += 1
    total = 0.0
    for ae, segs in coverage.items():
        for s in segs:
            total += flow.get(s, 0) / n_ae[s] * rates[(ae, s)]
    return total


def bookings_under_map(coverage, flow, rates, avg_won):
    """Expected new-business bookings (EUR): wins per segment times the segment's average won deal."""
    n_ae = defaultdict(int)
    for segs in coverage.values():
        for s in segs:
            n_ae[s] += 1
    total = 0.0
    for ae, segs in coverage.items():
        for s in segs:
            total += flow.get(s, 0) / n_ae[s] * rates[(ae, s)] * avg_won[s]
    return total


def impact_estimate(analysis, current, proposed, cfg):
    """Point estimate and simulated range of proposed minus current, in wins and EUR."""
    im = cfg["impact"]
    flow = expected_flow(analysis)
    avg_won = {s: v["avg_won"] or 0.0 for s, v in analysis["segments"].items()}
    post = cell_posteriors(analysis, [current, proposed], analysis["k"])
    mean_rates = {key: beta_mean_sd(a, b)[0] for key, (a, b) in post.items()}
    point = {"wins_current": wins_under_map(current, flow, mean_rates),
             "wins_proposed": wins_under_map(proposed, flow, mean_rates),
             "eur_current": bookings_under_map(current, flow, mean_rates, avg_won),
             "eur_proposed": bookings_under_map(proposed, flow, mean_rates, avg_won)}
    rng = random.Random(im["seed"])
    keys = sorted(post)
    diffs_w, diffs_e = [], []
    for _ in range(im["draws"]):
        draw = {key: rng.betavariate(*post[key]) for key in keys}
        diffs_w.append(wins_under_map(proposed, flow, draw) - wins_under_map(current, flow, draw))
        diffs_e.append(bookings_under_map(proposed, flow, draw, avg_won) - bookings_under_map(current, flow, draw, avg_won))
    lo_q, hi_q = im["interval"]
    return {"point": point, "flow": flow,
            "wins_diff": {"median": percentile(diffs_w, 0.5), "lo": percentile(diffs_w, lo_q), "hi": percentile(diffs_w, hi_q)},
            "eur_diff": {"median": percentile(diffs_e, 0.5), "lo": percentile(diffs_e, lo_q), "hi": percentile(diffs_e, hi_q)},
            "p_positive": sum(x > 0 for x in diffs_e) / len(diffs_e)}


def move_signature(result):
    """Frozenset of slot changes, for comparing runs."""
    return frozenset(result["changes"])


def sensitivity_grid(tables, cfg, current, manager_of, largest, load_ok, closed_by=None):
    """Re-run the whole rule for each shrinkage strength and evidence bar. Returns a list of rows
    with the moves proposed and how many settings propose each slot change."""
    rows = []
    for k in cfg["sensitivity"]["shrinkage_k"]:
        for bar in cfg["sensitivity"]["bar_probability"]:
            c = cells_mod.with_overrides(cfg, evidence={"bar_probability": bar})
            a = cells_mod.analyse(tables, c, closed_by=closed_by, k=k)
            res = assign.propose_map(a, current, manager_of, largest, c, load_ok)
            rows.append({"k": k, "bar": bar, "changes": res["changes"], "n_drop_candidates": len(assign.drop_candidates(a, current, c))})
    counts = defaultdict(int)
    for r in rows:
        for ch in r["changes"]:
            counts[ch] += 1
    return {"rows": rows, "counts": dict(counts), "settings": len(rows)}


def replacement_impact(analysis, current, cell, cfg):
    """Expected effect of the optional line only: the flagged AE leaves the segment and an AE who performs at
    the rate of the segment's other reps takes the same share of deals. Same method and draws as impact_estimate."""
    ae, seg = cell["rep_id"], cell["segment_id"]
    stand_in = "AVERAGE:" + ae
    proposed = {a: set(s) for a, s in current.items()}
    proposed[ae].discard(seg)
    proposed[stand_in] = {seg}
    p, k = cell["segment_rate"], analysis["k"]
    cells = dict(analysis["cells"])
    cells[(stand_in, seg)] = {"post_a": k * p, "post_b": k * (1 - p)}
    return impact_estimate(dict(analysis, cells=cells), current, proposed, cfg)
