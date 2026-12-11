"""The promotion bar on tiny hand-made sets: one that passes every condition, one that fails each."""
import random
import pytest
from acctscore.config import load_config
from acctscore.promotion import bar_passed, estimate_new_deals_needed, evaluate_promotion

CFG = load_config()
CFG["promotion"] = dict(CFG["promotion"], bootstrap_runs=300)
SIGNED = {"reviewed_by": "Head of Sales (fictional)"}
UNSIGNED = {"reviewed_by": None}


def row(score, tier, won, seg=0.2, date="2027-02-01"):
    return {"score": score, "tier": tier, "segment_score": seg, "won": won, "close_date": date}


def strong_set():
    """120 deals. The score separates wins from losses well; the segment score is the same for every deal."""
    rng = random.Random(3)
    rows = []
    for i in range(120):
        tier = "ABC"[i % 3]
        p = {"A": 0.7, "B": 0.4, "C": 0.1}[tier]
        won = rng.random() < p
        rows.append(row({"A": 5, "B": 0, "C": -5}[tier] + rng.randint(0, 1), tier, won))
    return rows


def weak_set():
    """Same size, but the score is unrelated to the outcome."""
    rng = random.Random(4)
    return [row(rng.randint(-5, 5), "ABC"[i % 3], rng.random() < 0.3) for i in range(120)]


def by_name(results):
    return {r["name"].split(" (")[0]: r["passed"] for r in results}


def test_passing_set_passes_every_condition():
    res = evaluate_promotion(strong_set(), SIGNED, CFG, derived_through="2026-06-30")
    assert len(res) == 5 and bar_passed(res), [r for r in res if not r["passed"]]


def test_failing_set_fails_auc_gap_and_segment_comparison_but_not_the_date_rule():
    res = evaluate_promotion(weak_set(), SIGNED, CFG, derived_through="2026-06-30")
    assert not bar_passed(res)
    flags = [r["passed"] for r in res]
    assert flags[0] is True and flags[1:4] == [False, False, False] and flags[4] is True


def test_each_condition_can_fail_alone():
    assert not bar_passed(evaluate_promotion(strong_set(), UNSIGNED, CFG, "2026-06-30"))          # no sign-off
    assert not bar_passed(evaluate_promotion(strong_set(), SIGNED, CFG, "2027-06-30"))           # deals used to derive the rubric
    assert not bar_passed(evaluate_promotion(strong_set(), SIGNED, CFG, None))                    # cannot confirm the dates
    only_a = [r for r in strong_set() if r["tier"] != "C"]                                        # no tier C deals: no gap
    res = evaluate_promotion(only_a, SIGNED, CFG, "2026-06-30")
    assert any("cannot be estimated" in r["detail"] for r in res) and not bar_passed(res)


def test_set_where_segment_only_does_as_well_does_not_pass():
    rows = [dict(r, segment_score=r["score"]) for r in strong_set()]     # segment-only scores identical to the rubric
    res = evaluate_promotion(rows, SIGNED, CFG, "2026-06-30")
    paired = [r for r in res if "segment-only" in r["name"]][0]
    assert paired["passed"] is False


def test_degenerate_input_does_not_raise():
    assert not bar_passed(evaluate_promotion([], SIGNED, CFG))
    assert not bar_passed(evaluate_promotion([row(1, "A", True)] * 3, SIGNED, CFG))


def test_sample_size_arithmetic_is_hand_computable():
    # half-width 0.10 at 200 deals; true AUC 0.55 means the half-width must fall to 0.05: n x 4
    assert estimate_new_deals_needed(0.10, 200, 0.55) == 800
    assert estimate_new_deals_needed(0.10, 200, 0.60) == 200
    assert estimate_new_deals_needed(0.10, 200, 0.50) is None
