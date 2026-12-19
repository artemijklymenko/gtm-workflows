import os

import pytest

from segcov import impact, load

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))


def fake(a_x=2.0, b_x=18.0, scale=1.0):
    return {"closed": [{"segment_id": "S"}] * 20, "k": 15, "segment_rate": {"S": 0.15},
            "segments": {"S": {"avg_won": 1000.0}},
            "cells": {("X", "S"): {"post_a": a_x * scale, "post_b": b_x * scale},
                      ("Y", "S"): {"post_a": 4.0 * scale, "post_b": 16.0 * scale}}}


CUR = {"X": {"S"}, "Y": {"S"}}
PROP = {"Z": {"S"}, "Y": {"S"}}


def test_expected_flow_counts_closed_deals_per_segment():
    assert impact.expected_flow(fake()) == {"S": 20}


def test_point_estimate_hand_computed():
    a = fake()
    out = impact.impact_estimate(a, CUR, PROP, CFG)
    p = out["point"]
    # current: 10 x 0.10 + 10 x 0.20 = 3.0 ; proposed: Z has no history -> prior 0.15: 10 x 0.15 + 10 x 0.20 = 3.5
    assert p["wins_current"] == pytest.approx(3.0)
    assert p["wins_proposed"] == pytest.approx(3.5)
    assert p["eur_proposed"] - p["eur_current"] == pytest.approx(500.0)


def test_range_brackets_the_point_and_is_ordered():
    out = impact.impact_estimate(fake(), CUR, PROP, CFG)
    d = out["eur_diff"]
    assert d["lo"] <= d["median"] <= d["hi"]
    assert d["lo"] < 500 < d["hi"]            # noisy cells: the range is wide and includes zero
    assert d["lo"] < 0 < d["hi"]


def test_more_evidence_narrows_the_range():
    wide = impact.impact_estimate(fake(scale=1), CUR, PROP, CFG)["eur_diff"]
    narrow = impact.impact_estimate(fake(scale=20), CUR, PROP, CFG)["eur_diff"]
    assert (narrow["hi"] - narrow["lo"]) < (wide["hi"] - wide["lo"])


def test_same_seed_gives_same_range():
    a = impact.impact_estimate(fake(), CUR, PROP, CFG)["eur_diff"]
    b = impact.impact_estimate(fake(), CUR, PROP, CFG)["eur_diff"]
    assert a == b


def test_identical_maps_give_zero_difference():
    out = impact.impact_estimate(fake(), CUR, CUR, CFG)
    assert out["eur_diff"]["median"] == pytest.approx(0.0, abs=1e-9)
    assert out["wins_diff"]["lo"] == pytest.approx(0.0, abs=1e-9)
