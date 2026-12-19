"""Rep-by-segment performance table with evidence strength. Built in named steps:
scope the deals, set the segment references, score each cell, then the rep-level record."""
import copy
import datetime as dt
from collections import defaultdict

from . import mix, stats
from .load import current_map, deals_in_scope


def creation_amounts(history):
    """deal_id -> amount at creation (first stage-history row)."""
    first = {}
    for h in sorted(history, key=lambda r: (r["deal_id"], r["change_seq"])):
        first.setdefault(h["deal_id"], h["amount_eur"])
    return first


def months_between(start, end):
    """Whole months from start to end."""
    return (end.year - start.year) * 12 + end.month - start.month - (1 if end.day < start.day else 0)


def scope_deals(tables, cfg, closed_by=None, created_by=None):
    """Step 1. Closed deals (the rates) and all new-business deals created in the window (the pipeline).
    closed_by keeps deals closed on or before a date; created_by keeps deals created on or before a date."""
    closed = deals_in_scope(tables["deals"], cfg, closed_only=True) if closed_by is None \
        else deals_in_scope(tables["deals"], cfg, closed_by=closed_by)
    created = deals_in_scope(tables["deals"], cfg)
    if closed_by is not None:
        created = [d for d in created if d["created_date"] <= closed_by]
    if created_by is not None:
        closed = [d for d in closed if d["created_date"] <= created_by]
        created = [d for d in created if d["created_date"] <= created_by]
    return closed, created


def segment_totals(closed, factors):
    """Step 2. Per segment: closed deals, wins, and the sum of source factors. The comparator rate of every cell
    is worked out from these, with or without the cell's own deals."""
    n, w, f = defaultdict(int), defaultdict(int), defaultdict(float)
    for d in closed:
        n[d["segment_id"]] += 1
        w[d["segment_id"]] += d["outcome"] == "won"
        f[d["segment_id"]] += factors[d["source"]]
    return n, w, f


def average_won_size(closed):
    """Average amount of won deals per segment, with the company average as the fallback for a segment with no wins."""
    seg_won = defaultdict(list)
    for d in closed:
        if d["outcome"] == "won":
            seg_won[d["segment_id"]].append(d["amount_eur"])
    all_won = [x for v in seg_won.values() for x in v]
    overall = sum(all_won) / len(all_won) if all_won else 0.0
    return {s: (sum(seg_won[s]) / len(seg_won[s]) if seg_won.get(s) else overall) for s in {d["segment_id"] for d in closed}}


def score_cell(ds, seg, totals, company_rate, factors, ev, k, loo, adjust_mix):
    """Step 3, the statistics of one cell: the comparator rate, mix-adjusted wins, the shrunk rate and its exact Beta posterior.
    With adjust_mix both sides are put on the segment's average source mix: the rep's wins and the comparator's wins
    (the other reps, or the whole segment) are each scaled to that mix. Without it neither side is adjusted."""
    n = len(ds)
    wins = sum(d["outcome"] == "won" for d in ds)
    f_cell = sum(factors[d["source"]] for d in ds)
    raw_ref_rate, expected = mix.reference_for_cell(totals[0][seg], totals[1][seg], totals[2][seg], n, wins, f_cell,
                                                    company_rate, ev["min_prior_rate"], loo)
    if loo:
        n_ref, w_ref, f_ref = totals[0][seg] - n, totals[1][seg] - wins, totals[2][seg] - f_cell
    else:
        n_ref, w_ref, f_ref = totals[0][seg], totals[1][seg], totals[2][seg]
    standard = totals[2][seg] / totals[0][seg]               # mean source factor of the whole segment
    if adjust_mix:
        adj = mix.at_standard_mix(wins, n, f_cell, standard)
        w_ref_adj = min(mix.at_standard_mix(w_ref, n_ref, f_ref, standard), n_ref)
        centre_rate = company_rate * standard                # the company rate at the segment's average mix
    else:
        adj, w_ref_adj, centre_rate = float(wins), float(w_ref), company_rate
    ref_rate = max(w_ref_adj / n_ref, ev["min_prior_rate"]) if n_ref > 0 else max(company_rate, ev["min_prior_rate"])
    a, b = stats.posterior_params(adj, n, ref_rate, k)
    lo, hi = stats.credible_interval(a, b, ev["interval_level"])
    kc = ev["comparator_prior_weight"]
    centre = min(max(centre_rate, ev["min_prior_rate"]), 1 - ev["min_prior_rate"])
    a_ref, b_ref = w_ref_adj + kc * centre, (n_ref - w_ref_adj) + kc * (1 - centre)
    p_above = stats.prob_greater(a, b, a_ref, b_ref)           # both rates uncertain
    return {"closed": n, "wins": wins, "raw_rate": wins / n if n else None, "segment_rate": raw_ref_rate, "ref_rate_std": ref_rate,
            "comparator": "other reps" if loo else "whole segment", "expected_wins": expected, "adj_wins": adj,
            "ref_adj_wins": w_ref_adj, "shrunk_adj_rate": stats.beta_mean_sd(a, b)[0], "ci_lo": lo, "ci_hi": hi,
            "p_above": p_above, "p_below": 1 - p_above, "p_above_fixed_ref": stats.prob_above(a, b, ref_rate),
            "ref_closed": n_ref, "ref_wins": w_ref, "post_a": a, "post_b": b,
            "label": stats.evidence_label(n, ev["label_strong_min_deals"], ev["label_moderate_min_deals"])}


def describe_cell(ds, ae, pipeline_amount, tenure_months, covers_now, ev):
    """Step 4, the plain facts of one cell: bookings, deal size, source mix, pipeline, whether the rep is still ramping."""
    won = [d["amount_eur"] for d in ds if d["outcome"] == "won"]
    src = defaultdict(int)
    for d in ds:
        src[d["source"]] += 1
    return {"covers_now": covers_now, "avg_won_size": sum(won) / len(won) if won else None, "bookings": sum(won),
            "pipeline": pipeline_amount, "source_mix": {s: c / len(ds) for s, c in src.items()} if ds else {},
            "ramping": tenure_months < ev["new_rep_months"]}


def analyse(tables, cfg, closed_by=None, k=None, adjust_mix=True, leave_one_out=None, created_by=None):
    """Build every cell metric from the steps above.
    k overrides the shrinkage strength (sensitivity grid). adjust_mix=False skips the source-mix adjustment.
    leave_one_out compares each rep with the segment's other reps (default from config); False uses the whole segment.
    closed_by and created_by restrict the deals (stability and mature-cohort checks)."""
    ev = cfg["evidence"]
    k = ev["shrinkage_k"] if k is None else k
    loo = ev["leave_one_out"] if leave_one_out is None else leave_one_out
    as_of = dt.date.fromisoformat(str(cfg["as_of"]))
    closed, created = scope_deals(tables, cfg, closed_by, created_by)
    first_amt = creation_amounts(tables["history"])
    company_rate = mix.win_rate(closed)
    seg_rate = mix.segment_rates(closed)
    probs = mix.expected_win_probs(closed)
    factors = mix.source_factors(closed)
    totals = segment_totals(closed, factors)
    avg_won = average_won_size(closed)

    groups, pipe = defaultdict(list), defaultdict(float)
    for d in closed:
        groups[(d["owner_ae_id"], d["segment_id"])].append(d)
    for d in created:
        pipe[(d["owner_ae_id"], d["segment_id"])] += first_amt.get(d["deal_id"], d["amount_eur"])

    covers = current_map(tables["reps"])
    start = {r["rep_id"]: r["start_date"] for r in tables["reps"]}
    cells = {}
    for (ae, seg) in sorted(set(groups) | {(a, s) for a, segs in covers.items() for s in segs}):
        ds = groups.get((ae, seg), [])
        cells[(ae, seg)] = {"rep_id": ae, "segment_id": seg,
                            **score_cell(ds, seg, totals, company_rate, factors, ev, k, loo, adjust_mix),
                            **describe_cell(ds, ae, pipe.get((ae, seg), 0.0), months_between(start[ae], as_of), seg in covers.get(ae, set()), ev)}
    segs = {s: {"closed": totals[0][s], "wins": totals[1][s], "rate": seg_rate[s], "avg_won": avg_won.get(s)} for s in seg_rate}
    return {"cells": cells, "closed": closed, "company_rate": company_rate, "segment_rate": seg_rate, "segments": segs,
            "source_factors": factors, "k": k, "rep_index": rep_index(closed, probs, ev["bar_probability"]),
            "pipeline_deals": created, "first_amount": first_amt}


def rep_index(closed, probs, bar):
    """Rep-level record across all segments: wins against the wins the deals' own segment and source predict.
    Shown for context only; no recommendation rests on it. The check that matters is the second one:
    the same record without the rep's best cell (the cell with the most wins above expectation).
    'tail' is the exact chance that an average rep with these deals wins this many or more."""
    out = {}
    by_rep = defaultdict(lambda: defaultdict(list))
    for d in closed:
        by_rep[d["owner_ae_id"]][d["segment_id"]].append(d)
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
                    "tail": tail,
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
