"""The promotion bar: when may the fit tier become visible?

Written down before any new data. All conditions must hold, on closed deals that were NOT used to
derive the rubric. Thresholds are in config.yaml under `promotion`.
"""
from .evaluate import auc, bootstrap, paired_auc_difference


def estimate_new_deals_needed(half_width_now, n_now, true_auc):
    """Rough arithmetic, NOT a simulation or a power calculation.

    The AUC interval half-width shrinks roughly with 1/sqrt(deals). If the true AUC were
    `true_auc`, the lower bound reaches 0.5 when the half-width equals true_auc - 0.5. At that
    size, the lower bound clears 0.5 only about half the time; roughly double it for good odds.
    """
    gap = true_auc - 0.5
    return None if gap <= 0 or not half_width_now else round(n_now * (half_width_now / gap) ** 2)


def evaluate_promotion(rows, rubric, cfg, derived_through=None):
    """rows: dicts with score, tier, segment_score, won (0/1), close_date (optional).

    Returns a list of {name, passed, detail}. The bar passes only if every condition passes.
    """
    pc = cfg["promotion"]
    out = []
    wins = [int(r["won"]) for r in rows]
    n = len(rows)
    if not n or sum(wins) in (0, n):
        return [{"name": "enough deals", "passed": False, "detail": f"{n} deals, {sum(wins)} won: nothing to evaluate"}]
    dates = [r.get("close_date") for r in rows]
    if derived_through and all(dates):
        late = sorted(d for d in dates if d <= derived_through)
        out.append({"name": "deals were not used to derive the rubric", "passed": not late,
                    "detail": f"rubric derived from deals closed through {derived_through}; "
                              f"{len(late)} of {n} deals closed on or before that date"})
    else:
        out.append({"name": "deals were not used to derive the rubric", "passed": False,
                    "detail": "close dates or the rubric's derivation date are missing; cannot confirm"})
    scores = [r["score"] for r in rows]
    tiers = [r["tier"] for r in rows]
    b = bootstrap(scores, tiers, wins, pc["bootstrap_runs"], pc["seed"])
    a_lo, a_hi = b["auc_ci"]
    point_auc = auc(scores, wins)
    out.append({"name": f"95% lower bound of AUC above {pc['min_auc_lower_bound']:.2f}",
                "passed": a_lo is not None and a_lo > pc["min_auc_lower_bound"],
                "detail": f"AUC {point_auc:.2f}, 95% interval {a_lo:.2f} to {a_hi:.2f}"})
    g_lo, g_hi = b["gap_ci"]
    ta = [w for t, w in zip(tiers, wins) if t == "A"]
    tc = [w for t, w in zip(tiers, wins) if t == "C"]
    if g_lo is None or not ta or not tc:
        out.append({"name": "lower bound of tier A minus tier C win rate above 0", "passed": False,
                    "detail": f"tier A has {len(ta)} deals, tier C has {len(tc)}: gap cannot be estimated"})
    else:
        gap = 100 * (sum(ta) / len(ta) - sum(tc) / len(tc))
        out.append({"name": f"lower bound of tier A minus tier C win rate above {pc['min_gap_lower_bound_pp']:.0f}",
                    "passed": g_lo > pc["min_gap_lower_bound_pp"],
                    "detail": f"A {sum(ta)}/{len(ta)} vs C {sum(tc)}/{len(tc)}; gap {gap:+.1f} points, 95% interval {g_lo:+.1f} to {g_hi:+.1f}"})
    if pc["must_beat_segment_only"]:
        d = paired_auc_difference(scores, [r["segment_score"] for r in rows], wins, pc["bootstrap_runs"], pc["seed"])
        lo, hi = d["ci"]
        out.append({"name": "rubric beats segment-only (paired AUC difference, lower bound above 0)",
                    "passed": lo is not None and lo > 0,
                    "detail": f"rubric AUC minus segment-only AUC (negative means the rubric is lower) {d['diff']:+.2f}, 95% interval {lo:+.2f} to {hi:+.2f}"})
    if pc["require_reviewed_by"]:
        who = rubric.get("reviewed_by")
        out.append({"name": "a named sales leader has signed off the rubric file (reviewed_by)", "passed": bool(who),
                    "detail": f"reviewed_by: {who}"})
    return out


def bar_passed(results):
    return all(r["passed"] for r in results)


def auc_half_width(rows, cfg):
    """Half the width of the 95% AUC interval on these deals (None if it cannot be computed)."""
    pc = cfg["promotion"]
    wins = [int(r["won"]) for r in rows]
    lo, hi = bootstrap([r["score"] for r in rows], [r["tier"] for r in rows], wins, pc["bootstrap_runs"], pc["seed"])["auc_ci"]
    return None if lo is None else (hi - lo) / 2
