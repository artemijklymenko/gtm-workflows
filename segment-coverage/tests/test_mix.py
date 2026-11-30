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
