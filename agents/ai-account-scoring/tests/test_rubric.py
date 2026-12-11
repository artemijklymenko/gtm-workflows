import math
from acctscore.rubric import derive_points, segment_rates, score_from_points, tier_cutoffs
from acctscore.features import band_label, size_label, segment_size_cuts

RC = {"min_deals_per_value": 2, "prior_wins": 1.0, "points_scale": 20,
      "max_abs_points": 15, "min_abs_points": 0}

# S1: 4 deals, 2 wins -> 0.5.  S2: 4 deals, 1 win -> 0.25
ROWS = [("S1", "X", True), ("S1", "X", True), ("S1", "Y", False), ("S1", "Y", False),
        ("S2", "X", False), ("S2", "Y", False), ("S2", "Y", False), ("S2", "Y", True)]


def test_segment_rates():
    assert segment_rates(ROWS) == {"S1": 0.5, "S2": 0.25}


def test_points_hand_computed():
    # X: n=3 wins=2 expected=0.5+0.5+0.25=1.25 -> 20*ln(3/2.25)=5.75 -> 6
    # Y: n=5 wins=1 expected=0.5+0.5+0.75=1.75 -> 20*ln(2/2.75)=-6.37 -> -6
    out = derive_points(ROWS, segment_rates(ROWS), RC)
    assert out["X"]["points"] == 6 and out["X"]["expected_wins"] == 1.25
    assert out["Y"]["points"] == -6 and out["Y"]["n"] == 5


def test_small_sample_guard_gives_zero():
    rc = dict(RC, min_deals_per_value=4)
    out = derive_points(ROWS, segment_rates(ROWS), rc)
    assert out["X"]["points"] == 0 and "not enough data" in out["X"]["note"]
    assert out["Y"]["points"] == -6


def test_cap_and_noise_floor():
    rows = [("S", "A", True)] * 30 + [("S", "B", False)] * 30
    rc = dict(RC, min_deals_per_value=5, max_abs_points=5)
    out = derive_points(rows, segment_rates(rows), rc)
    assert out["A"]["points"] == 5 and out["B"]["points"] == -5
    flat = [("S", "A", True), ("S", "A", False)] * 10
    out = derive_points(flat, segment_rates(flat), dict(rc, min_abs_points=2))
    assert out["A"]["points"] == 0


def test_rubric_ignores_pure_segment_effect():
    # Label equals segment. Segment base rates differ a lot, so a plain win-rate
    # rubric would give big points. Within-segment, expected == actual: no points.
    rows = [("HI", "hi", w) for w in [True] * 10 + [False] * 10] + \
           [("LO", "lo", w) for w in [True] * 2 + [False] * 18]
    out = derive_points(rows, segment_rates(rows), dict(RC, prior_wins=0.5, min_abs_points=1, min_deals_per_value=5))
    assert out["hi"]["points"] == 0 and out["lo"]["points"] == 0


def test_score_and_tiers():
    attrs = {"a": {"x": {"points": 5}, "y": {"points": -3}}, "b": {"p": {"points": 2}}}
    assert score_from_points({"a": "x", "b": "p"}, attrs) == 7
    assert score_from_points({"a": "y", "b": "zzz"}, attrs) == -3
    cuts = tier_cutoffs(list(range(1, 11)), 0.2, 0.3)   # scores 1..10
    assert cuts == {"A_min": 9, "C_max": 3}


def test_band_and_size_labels():
    assert band_label(10, [20, 50]) == "<20"
    assert band_label(20, [20, 50]) == "20-49"
    assert band_label(50, [20, 50]) == "50+"
    assert band_label(None, [20, 50]) == "missing"
    accts = {str(i): {"segment_id": "S", "employees": e} for i, e in enumerate([10, 20, 30, 40, 50, 60])}
    cuts = segment_size_cuts(accts, 3)
    assert cuts == {"S": [30, 50]}
    assert [size_label(e, "S", cuts) for e in (10, 30, 60)] == ["low", "mid", "high"]
