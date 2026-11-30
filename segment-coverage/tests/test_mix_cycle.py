import datetime as dt

import pytest

from segcov import cycle, mix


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


def t(day):
    return dt.datetime(2026, 1, 1) + dt.timedelta(days=day)


def h(did, seq, to, day):
    return {"deal_id": did, "change_seq": seq, "to_stage": to, "changed_at": t(day), "amount_eur": 1.0}


HIST = [h("d1", 1, "Discovery", 0), h("d1", 2, "Qualified", 10), h("d1", 3, "Closed Won", 30),
        h("d2", 1, "Discovery", 0), h("d2", 2, "Qualified", 20), h("d2", 3, "Closed Lost", 30),
        h("d3", 1, "Discovery", 0), h("d3", 2, "Qualified", 30), h("d3", 3, "Closed Lost", 60)]
DEALS = [{"deal_id": x, "amount_eur": 100.0, "source": "inbound"} for x in ("d1", "d2", "d3")]


def test_stage_durations():
    dur = cycle.stage_durations(HIST)
    assert dur["d1"] == [("Discovery", 10), ("Qualified", 20)]


def test_cycle_ratio_per_deal_against_typical():
    dur = cycle.stage_durations(HIST)
    edges = [1000.0, 2000.0]
    look = cycle.typical_days(DEALS, dur, edges, min_obs=1)
    assert look("Discovery", 0, "inbound") == 20 and look("Qualified", 0, "inbound") == 20
    a1, e1 = cycle.deal_cycle(DEALS[0], dur, edges, look)
    a3, e3 = cycle.deal_cycle(DEALS[2], dur, edges, look)
    assert (a1, e1) == (30, 40) and (a3, e3) == (60, 40)


def test_shrunk_cycle_ratio_hand_computed():
    # one deal 30 actual vs 40 expected, one pseudo deal of 40 typical days
    assert cycle.shrunk_cycle_ratio(30, 40, 40, 1) == pytest.approx(70 / 80)


def test_fallback_when_few_observations():
    dur = cycle.stage_durations(HIST)
    look = cycle.typical_days(DEALS, dur, [1000.0, 2000.0], min_obs=5)
    assert look("Discovery", 0, "inbound") == 20     # falls back to the stage median
    assert look("Discovery", 2, "partner") == 20


def test_size_band_edges_and_band():
    edges = cycle.size_band_edges([1, 2, 3, 4, 5, 6], [0.3333, 0.6667])
    assert edges == [3, 5]
    assert [cycle.size_band(x, edges) for x in (1, 3, 4, 5, 9)] == [0, 1, 1, 2, 2]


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
