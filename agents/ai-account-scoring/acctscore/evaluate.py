"""Honest evaluation: derive on earlier deals, test on later deals, compare with baselines."""
import random

from .features import account_labels, segment_size_cuts
from .rubric import build_rubric, score_from_points, segment_rates, tier_cutoffs


def time_split(deals, cutoff):
    """Train = closed before cutoff. Test = closed on or after cutoff (ISO dates compare as text)."""
    train = [d for d in deals if d["close_date"] < cutoff]
    test = [d for d in deals if d["close_date"] >= cutoff]
    return train, test


def labels_for(accounts, cfg, train_deals):
    """Labels for every account, plus the size cuts used.

    The size cuts come from the accounts that appear in `train_deals` ONLY. Accounts first seen after the
    cut-off must not influence the rubric, not even through a headcount quantile. (Before review fix 5 the
    cuts used every account.) `train_deals` is required so that it cannot be forgotten.
    """
    train_ids = {d["account_id"] for d in train_deals}
    cuts = segment_size_cuts({k: a for k, a in accounts.items() if k in train_ids}, cfg["rubric"]["size_in_segment_cuts"])
    return {aid: account_labels(a, cfg, cuts) for aid, a in accounts.items()}, cuts


def tier_for(score, cut):
    """A, B or C from a score and the cut-offs."""
    if score >= cut["A_min"]:
        return "A"
    if score <= cut["C_max"]:
        return "C"
    return "B"


def auc(scores, wins):
    """Chance a random won deal outscores a random lost deal (ties count half)."""
    pos = [s for s, w in zip(scores, wins) if w]
    neg = [s for s, w in zip(scores, wins) if not w]
    if not pos or not neg:
        return None
    total = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg)
    return total / (len(pos) * len(neg))


def tier_table(tiers, wins):
    """Per tier: deals, wins, win rate."""
    out = {}
    for t in "ABC":
        idx = [i for i, x in enumerate(tiers) if x == t]
        w = sum(wins[i] for i in idx)
        out[t] = {"n": len(idx), "wins": w, "rate": (w / len(idx)) if idx else None}
    return out


def ac_gap(tiers, wins):
    """Win rate of tier A minus tier C, in percentage points (None if a tier is empty)."""
    t = tier_table(tiers, wins)
    if t["A"]["n"] == 0 or t["C"]["n"] == 0:
        return None
    return 100 * (t["A"]["rate"] - t["C"]["rate"])


def bootstrap(scores, tiers, wins, runs, seed):
    """95% interval for the A-minus-C gap and the AUC, resampling test deals."""
    rng = random.Random(seed)
    n = len(wins)
    gaps, aucs = [], []
    for _ in range(runs):
        idx = [rng.randrange(n) for _ in range(n)]
        g = ac_gap([tiers[i] for i in idx], [wins[i] for i in idx])
        a = auc([scores[i] for i in idx], [wins[i] for i in idx])
        if g is not None:
            gaps.append(g)
        if a is not None:
            aucs.append(a)
    def q(xs, p):
        return sorted(xs)[int(p * (len(xs) - 1))] if xs else None
    return {"gap_ci": (q(gaps, 0.025), q(gaps, 0.975)), "auc_ci": (q(aucs, 0.025), q(aucs, 0.975)),
            "gap_runs_with_both_tiers": len(gaps)}


def paired_auc_difference(scores_a, scores_b, wins, runs, seed):
    """AUC of A minus AUC of B on the same deals, with a 95% interval from paired resampling.

    Both scores are evaluated on the same resampled deals each time, so the interval is for the
    difference, not for two separate numbers.
    """
    rng = random.Random(seed)
    n = len(wins)
    diffs = []
    for _ in range(runs):
        idx = [rng.randrange(n) for _ in range(n)]
        w = [wins[i] for i in idx]
        a, b = auc([scores_a[i] for i in idx], w), auc([scores_b[i] for i in idx], w)
        if a is not None and b is not None:
            diffs.append(a - b)
    diffs.sort()
    q = lambda p: diffs[int(p * (len(diffs) - 1))] if diffs else None
    point = None
    if auc(scores_a, wins) is not None and auc(scores_b, wins) is not None:
        point = auc(scores_a, wins) - auc(scores_b, wins)
    return {"diff": point, "ci": (q(0.025), q(0.975))}


def permutation_pvalue(scores, wins, runs, seed):
    """How often shuffled outcomes give an AUC as far from chance as the observed one.

    Returns {observed, p_higher, p_two_sided}. p_higher: share of shuffles with AUC at least as high as observed
    (a small value would mean 'better than chance'). p_two_sided: share at least as far from 0.5 in either direction.
    """
    obs = auc(scores, wins)
    if obs is None:
        return None
    rng = random.Random(seed)
    w = list(wins)
    hi = far = 0
    for _ in range(runs):
        rng.shuffle(w)
        a = auc(scores, w)
        hi += a >= obs
        far += abs(a - 0.5) >= abs(obs - 0.5)
    return {"observed": obs, "p_higher": (hi + 1) / (runs + 1), "p_two_sided": (far + 1) / (runs + 1), "runs": runs}


def within_segment_aucs(scores, wins, segs):
    """AUC of the scores inside each segment (None when a segment has no wins or no losses)."""
    out = {}
    for sg in sorted(set(segs)):
        idx = [i for i, x in enumerate(segs) if x == sg]
        w = [wins[i] for i in idx]
        out[sg] = {"n": len(idx), "wins": sum(w), "auc": auc([scores[i] for i in idx], w)}
    return out


def observed_vs_expected(tiers, wins, segs, tier):
    """Within-segment check: wins in a tier vs wins expected if each deal won at its segment's test rate."""
    rates = segment_rates([(s, None, w) for s, w in zip(segs, wins)])
    idx = [i for i, t in enumerate(tiers) if t == tier]
    return sum(wins[i] for i in idx), round(sum(rates[segs[i]] for i in idx), 2)


def by_segment(tiers, wins, segs):
    """Tier table inside each segment."""
    out = {}
    for s in sorted(set(segs)):
        idx = [i for i, x in enumerate(segs) if x == s]
        out[s] = tier_table([tiers[i] for i in idx], [wins[i] for i in idx])
    return out


def run_evaluation(train_deals, test_deals, accounts, labels, size_cuts, cfg):
    """Derive on train, score test with the rubric and with the baselines."""
    ev = cfg["evaluation"]
    rubric = build_rubric(train_deals, accounts, labels, size_cuts, cfg)
    attrs = rubric["attributes"]
    wins = [int(d["outcome"] == "won") for d in test_deals]
    segs = [d["segment_id"] for d in test_deals]

    # method 1: rubric
    sc = [score_from_points(labels[d["account_id"]], attrs) for d in test_deals]
    tr = [tier_for(s, rubric["tiers"]) for s in sc]

    # method 2: segment only (train win rate of the segment, same quantile shares)
    rates = rubric["segment_base_rates"]
    seg_train = [rates[d["segment_id"]] for d in train_deals]
    seg_cut = tier_cutoffs(seg_train, cfg["rubric"]["tier_a_top_share"], cfg["rubric"]["tier_c_bottom_share"])
    sg_sc = [rates.get(s, 0.0) for s in segs]
    sg_tr = [tier_for(s, seg_cut) for s in sg_sc]

    result = {"rubric": rubric, "n_train": len(train_deals), "n_test": len(test_deals),
              "test_wins": sum(wins), "test_rate": sum(wins) / len(wins), "methods": {}}
    for name, scores, tiers in (("rubric", sc, tr), ("segment_only", sg_sc, sg_tr)):
        a_o, a_e = observed_vs_expected(tiers, wins, segs, "A")
        c_o, c_e = observed_vs_expected(tiers, wins, segs, "C")
        result["methods"][name] = {
            "tiers": tier_table(tiers, wins), "gap_pp": ac_gap(tiers, wins), "auc": auc(scores, wins),
            "boot": bootstrap(scores, tiers, wins, ev["bootstrap_runs"], ev["seed"]),
            "A_obs_vs_expected_in_segment": (a_o, a_e), "C_obs_vs_expected_in_segment": (c_o, c_e),
            "by_segment": by_segment(tiers, wins, segs)}
    result["test_rows"] = [{"segment": sg, "won": w, "rubric_score": a, "segment_score": b, "rubric_tier": t1, "segment_tier": t2}
                           for sg, w, a, b, t1, t2 in zip(segs, wins, sc, sg_sc, tr, sg_tr)]
    result["methods"]["no_scoring"] = {"rate": result["test_rate"], "gap_pp": 0.0, "auc": 0.5}
    return result
