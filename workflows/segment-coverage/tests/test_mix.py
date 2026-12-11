import pytest

from segcov import mix


def mk(i, seg, src, won):
    return {"deal_id": i, "segment_id": seg, "source": src, "outcome": "won" if won else "lost"}


# One segment. Inbound: 10 deals, 4 won. Outbound: 10 deals, 1 won. Company rate 5/20.
FIX = ([mk(f"i{n}", "S", "inbound", n < 4) for n in range(10)]
       + [mk(f"o{n}", "S", "outbound_sdr", n < 1) for n in range(10)])


def test_segment_rate_and_source_factors():
    assert mix.segment_rates(FIX)["S"] == pytest.approx(0.25)
    f = mix.source_factors(FIX)
    assert f["inbound"] == pytest.approx(1.6)
    assert f["outbound_sdr"] == pytest.approx(0.4)


def test_expected_probs_sum_to_wins():
    p = mix.expected_win_probs(FIX)
    assert p["i0"] == pytest.approx(0.4)
    assert p["o0"] == pytest.approx(0.1)
    assert sum(p.values()) == pytest.approx(5.0)


def test_mix_adjustment_gives_no_credit_for_easy_or_hard_mix():
    p = mix.expected_win_probs(FIX)
    inbound_cell = [d for d in FIX if d["source"] == "inbound"]
    out_cell = [d for d in FIX if d["source"] != "inbound"]
    e_in = sum(p[d["deal_id"]] for d in inbound_cell)
    e_out = sum(p[d["deal_id"]] for d in out_cell)
    # Inbound rep: 4 wins on 10 deals, expected 4.0 -> adjusted to 2.5 (the segment average)
    assert mix.mix_adjusted_wins(4, 10, e_in, 0.25) == pytest.approx(2.5)
    # Outbound rep: 1 win on 10 deals, expected 1.0 -> adjusted up to 2.5
    assert mix.mix_adjusted_wins(1, 10, e_out, 0.25) == pytest.approx(2.5)


def test_mix_adjustment_with_zero_expected_leaves_wins():
    assert mix.mix_adjusted_wins(0, 0, 0.0, 0.2) == 0.0


def test_reference_for_cell_whole_segment_and_leave_one_out():
    # segment: 30 deals, 6 wins, factor sum 30 (all one source). Cell: 10 deals, 0 wins, factor sum 10.
    rate, exp = mix.reference_for_cell(30, 6, 30.0, 10, 0, 10.0, 0.15, 0.01, leave_one_out=False)
    assert rate == pytest.approx(0.2) and exp == pytest.approx(2.0)
    rate, exp = mix.reference_for_cell(30, 6, 30.0, 10, 0, 10.0, 0.15, 0.01, leave_one_out=True)
    assert rate == pytest.approx(0.3) and exp == pytest.approx(3.0)      # the other 20 deals won 6


def test_reference_for_cell_floor_and_empty_rest_of_segment():
    rate, _ = mix.reference_for_cell(10, 0, 10.0, 4, 0, 4.0, 0.15, 0.01, leave_one_out=True)
    assert rate == 0.01
    rate, exp = mix.reference_for_cell(10, 3, 10.0, 10, 3, 10.0, 0.15, 0.01, leave_one_out=True)   # no other reps
    assert rate == 0.15 and exp == 0.0


def test_source_factors_with_no_wins_at_all_are_neutral():
    none = [mk(f"x{n}", "S", "inbound" if n % 2 else "outbound_sdr", False) for n in range(6)]
    assert mix.source_factors(none) == {"inbound": 1.0, "outbound_sdr": 1.0}


def test_both_sides_of_a_comparison_are_put_on_the_same_mix():
    """The rep is inbound-heavy, the other reps outbound-heavy. Both are scaled to the segment's average mix, so the ratio of
    their adjusted rates is the same as the ratio of their rates at a common mix, and without the adjustment neither side moves."""
    import os

    from fixtures import history_for, make_deal, rep

    from segcov import cells, load
    cfg = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))
    ds = [make_deal(f"i{n}", "R1", "S", "won" if n < 4 else "lost", source="inbound") for n in range(10)]            # R1: inbound only, 4 of 10
    ds += [make_deal(f"j{n}", "R2", "S", "won" if n < 4 else "lost", source="inbound") for n in range(10)]           # R2: 4 of 10 inbound
    ds += [make_deal(f"o{n}", "R2", "S", "won" if n < 1 else "lost", source="outbound_sdr") for n in range(10)]       # and 1 of 10 outbound
    t = {"deals": ds, "history": history_for(ds), "snapshots": [], "reps": [rep("R1", ["S"]), rep("R2", ["S"])], "segments": [], "accounts": []}
    adj = cells.analyse(t, cfg, k=15)["cells"][("R1", "S")]
    raw = cells.analyse(t, cfg, k=15, adjust_mix=False)["cells"][("R1", "S")]
    f = mix.source_factors([d for d in ds])
    standard = (20 * f["inbound"] + 10 * f["outbound_sdr"]) / 30                   # mean factor of the whole segment
    assert adj["adj_wins"] == pytest.approx(4 * standard / f["inbound"])
    # the other reps (R2 alone) are scaled to the same standard: 5 wins at their own mean factor
    own = (10 * f["inbound"] + 10 * f["outbound_sdr"]) / 20
    assert adj["ref_adj_wins"] == pytest.approx(5 * standard / own)
    assert adj["ref_rate_std"] == pytest.approx(adj["ref_adj_wins"] / 20)
    # neither side adjusted without the adjustment
    assert raw["adj_wins"] == 4.0 and raw["ref_adj_wins"] == 5.0 and raw["ref_rate_std"] == pytest.approx(5 / 20)
    # the point comparison (ratio of the two rates) does not depend on which common mix is chosen
    assert (adj["adj_wins"] / 10) / adj["ref_rate_std"] == pytest.approx((4 / 10 / f["inbound"]) / (5 / 20 / own))
