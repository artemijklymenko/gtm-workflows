"""Rep-by-segment performance table with evidence strength."""
import copy
import datetime as dt
from collections import defaultdict

from . import cycle, mix, stats
from .load import ae_reps, current_map, deals_in_scope


def creation_amounts(history):
    """deal_id -> amount at creation (first stage-history row)."""
    first = {}
    for h in sorted(history, key=lambda r: (r["deal_id"], r["change_seq"])):
        first.setdefault(h["deal_id"], h["amount_eur"])
    return first


def months_between(start, end):
    """Whole months from start to end."""
    return (end.year - start.year) * 12 + end.month - start.month - (1 if end.day < start.day else 0)


def analyse(tables, cfg, closed_by=None, k=None, adjust_mix=True, leave_one_out=None, created_by=None):
    """Build every cell metric. closed_by limits closed deals (and pipeline created) to a date.
    k overrides the shrinkage strength (used by the sensitivity check).
    adjust_mix=False skips the source-mix adjustment (used to show what the adjustment changes).
    created_by keeps only deals created on or before a date (the mature-cohort check).
    leave_one_out compares each rep with the segment's other reps (default from config); False compares with the whole segment."""
    ev = cfg["evidence"]
    k = ev["shrinkage_k"] if k is None else k
    loo = ev["leave_one_out"] if leave_one_out is None else leave_one_out
    as_of = dt.date.fromisoformat(str(cfg["as_of"]))
    closed = deals_in_scope(tables["deals"], cfg, closed_only=True) if closed_by is None \
        else deals_in_scope(tables["deals"], cfg, closed_by=closed_by)
    created_scope = deals_in_scope(tables["deals"], cfg)
    if closed_by is not None:
        created_scope = [d for d in created_scope if d["created_date"] <= closed_by]
    if created_by is not None:
        closed = [d for d in closed if d["created_date"] <= created_by]
        created_scope = [d for d in created_scope if d["created_date"] <= created_by]
    first_amt = creation_amounts(tables["history"])

    company_rate = mix.win_rate(closed)
    seg_rate = mix.segment_rates(closed)
    probs = mix.expected_win_probs(closed)
    factors = mix.source_factors(closed)

    edges = cycle.size_band_edges([d["amount_eur"] for d in closed], cfg["deals"]["size_band_quantiles"])
    durations = cycle.stage_durations(tables["history"])
    lookup = cycle.typical_days(closed, durations, edges)
    cyc = {d["deal_id"]: cycle.deal_cycle(d, durations, edges, lookup) for d in closed}
    avg_expected = sum(e for _, e in cyc.values()) / len(cyc)

    seg_won = defaultdict(list)
    for d in closed:
        if d["outcome"] == "won":
            seg_won[d["segment_id"]].append(d["amount_eur"])
    all_won = [x for v in seg_won.values() for x in v]
    overall_won = sum(all_won) / len(all_won)
    seg_avg_won = {s: (sum(seg_won[s]) / len(seg_won[s]) if seg_won.get(s) else overall_won) for s in seg_rate}

    groups = defaultdict(list)
    for d in closed:
        groups[(d["owner_ae_id"], d["segment_id"])].append(d)
    pipe = defaultdict(float)
    for d in created_scope:
        pipe[(d["owner_ae_id"], d["segment_id"])] += first_amt.get(d["deal_id"], d["amount_eur"])

    seg_n, seg_w, seg_f = defaultdict(int), defaultdict(int), defaultdict(float)
    for d in closed:
        seg_n[d["segment_id"]] += 1
        seg_w[d["segment_id"]] += d["outcome"] == "won"
        seg_f[d["segment_id"]] += factors[d["source"]]

    covers = current_map(tables["reps"])
    rep_by_id = {r["rep_id"]: r for r in tables["reps"]}
    keys = set(groups) | {(a, s) for a, segs in covers.items() for s in segs}
    cells = {}
    for (ae, seg) in sorted(keys):
        ds = groups.get((ae, seg), [])
        n = len(ds)
        wins = sum(d["outcome"] == "won" for d in ds)
        f_cell = sum(factors[d["source"]] for d in ds)
        p_seg, e_wins = mix.reference_for_cell(seg_n[seg], seg_w[seg], seg_f[seg], n, wins, f_cell, company_rate,
                                               ev["min_prior_rate"], loo)
        adj = mix.mix_adjusted_wins(wins, n, e_wins, p_seg) if adjust_mix else float(wins)
        a, b = stats.posterior_params(adj, n, p_seg, k)
        mean, _ = stats.beta_mean_sd(a, b)
        lo, hi = stats.credible_interval(a, b, ev["interval_level"])
        won_amts = [d["amount_eur"] for d in ds if d["outcome"] == "won"]
        m = ev["size_shrinkage_wins"]
        size = (sum(won_amts) + m * seg_avg_won[seg]) / (len(won_amts) + m)
        act = sum(cyc[d["deal_id"]][0] for d in ds)
        exp = sum(cyc[d["deal_id"]][1] for d in ds)
        src_count = defaultdict(int)
        for d in ds:
            src_count[d["source"]] += 1
        tenure = months_between(rep_by_id[ae]["start_date"], as_of)
        cells[(ae, seg)] = {
            "rep_id": ae, "segment_id": seg, "covers_now": seg in covers.get(ae, set()),
            "closed": n, "wins": wins, "raw_rate": wins / n if n else None,
            "segment_rate": p_seg, "expected_wins": e_wins, "adj_wins": adj,
            "adj_rate": adj / n if n else None,
            "shrunk_rate": stats.shrunk_rate(wins, n, p_seg, k), "shrunk_adj_rate": mean,
            "ci_lo": lo, "ci_hi": hi, "comparator": "other reps" if loo else "whole segment",
            "p_above": stats.prob_above(a, b, p_seg), "p_below": 1 - stats.prob_above(a, b, p_seg),
            "post_a": a, "post_b": b,
            "cycle_ratio": act / exp if exp else None,
            "cycle_ratio_shrunk": cycle.shrunk_cycle_ratio(act, exp, avg_expected, ev["cycle_shrinkage_deals"]),
            "avg_won_size": sum(won_amts) / len(won_amts) if won_amts else None,
            "avg_won_size_shrunk": size,
            "bookings": sum(won_amts), "pipeline": pipe.get((ae, seg), 0.0),
            "source_mix": {s: c / n for s, c in src_count.items()} if n else {},
            "label": stats.evidence_label(n, ev["label_strong_min_deals"], ev["label_moderate_min_deals"]),
            "rep_tenure_months": tenure, "ramping": tenure < ev["new_rep_months"],
        }

    reps = rep_index(closed, probs, company_rate, k, ev["bar_probability"])
    segs = {}
    for s in seg_rate:
        ds = [d for d in closed if d["segment_id"] == s]
        segs[s] = {"closed": len(ds), "wins": sum(d["outcome"] == "won" for d in ds), "rate": seg_rate[s],
                   "avg_won": seg_avg_won.get(s)}
    return {"cells": cells, "closed": closed, "company_rate": company_rate, "segment_rate": seg_rate,
            "segments": segs, "source_factors": factors, "probs": probs, "size_edges": edges,
            "k": k, "rep_index": reps, "pipeline_deals": created_scope, "first_amount": first_amt}


def rep_index(closed, probs, company_rate, k, bar):
    """Rep-level record across all segments: wins against the wins the deals' own segment and source predict.
    Shown for context only; no recommendation rests on it. The check that matters is the second one:
    the same record without the rep's best cell (the cell with the most wins above expectation).
    'tail' is the exact chance that an average rep with these deals wins this many or more."""
    out = {}
    by_rep = defaultdict(lambda: defaultdict(list))
    for d in closed:
        by_rep[d["owner_ae_id"]][d["segment_id"]].append(d)
    pad = k * company_rate
    for rep, segs in by_rep.items():
        per_seg = {}
        for seg, ds in segs.items():
            ps = [probs[d["deal_id"]] for d in ds]
            per_seg[seg] = {"closed": len(ds), "wins": sum(d["outcome"] == "won" for d in ds), "probs": ps, "expected": sum(ps)}
        best = max(per_seg, key=lambda s: per_seg[s]["wins"] - per_seg[s]["expected"])
        all_ps = [p for v in per_seg.values() for p in v["probs"]]
        wins = sum(v["wins"] for v in per_seg.values())
        rest = [v for s, v in per_seg.items() if s != best]
        ps_x = [p for v in rest for p in v["probs"]]
        wins_x, exp_x = sum(v["wins"] for v in rest), sum(ps_x)
        tail = stats.poisson_binomial_tail(wins, all_ps)
        tail_x = stats.poisson_binomial_tail(wins_x, ps_x) if ps_x else 1.0
        out[rep] = {"closed": sum(v["closed"] for v in per_seg.values()), "wins": wins, "expected": sum(all_ps),
                    "ratio": wins / sum(all_ps) if all_ps else None,
                    "ratio_shrunk": (wins + pad) / (sum(all_ps) + pad), "tail": tail,
                    "best_segment": best, "best_wins": per_seg[best]["wins"], "best_closed": per_seg[best]["closed"],
                    "best_expected": per_seg[best]["expected"],
                    "wins_ex_best": wins_x, "expected_ex_best": exp_x, "closed_ex_best": sum(v["closed"] for v in rest),
                    "tail_ex_best": tail_x, "holds_ex_best": tail <= 1 - bar and tail_x <= 1 - bar}
    return out


def with_overrides(cfg, **sections):
    """Copy of the config with section values replaced, e.g. with_overrides(cfg, evidence={'bar_probability': .9})."""
    c = copy.deepcopy(cfg)
    for sec, vals in sections.items():
        c[sec].update(vals)
    return c
