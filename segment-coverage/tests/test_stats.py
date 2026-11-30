import pytest

from segcov import stats


def test_shrunk_rate_hand_computed():
    # (3 wins + 15 * 0.20) / (10 + 15) = 6 / 25
    assert stats.shrunk_rate(3, 10, 0.20, 15) == pytest.approx(0.24)


def test_shrunk_rate_moves_towards_segment_with_fewer_deals():
    seg = 0.20
    small = stats.shrunk_rate(5, 5, seg, 15)     # raw 100 percent
    large = stats.shrunk_rate(50, 50, seg, 15)   # raw 100 percent
    assert seg < small < large < 1.0
    assert small == pytest.approx((5 + 3) / 20)


def test_shrunk_rate_with_no_deals_is_segment_rate():
    assert stats.shrunk_rate(0, 0, 0.2, 15) == pytest.approx(0.2)


def test_wilson_interval_five_of_ten():
    lo, hi = stats.wilson_interval(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-3)
    assert hi == pytest.approx(0.7634, abs=1e-3)


def test_wilson_interval_no_deals_is_everything():
    assert stats.wilson_interval(0, 0) == (0.0, 1.0)


def test_posterior_params_and_mean():
    a, b = stats.posterior_params(3, 10, 0.2, 15)
    assert (a, b) == pytest.approx((6.0, 19.0))
    mean, sd = stats.beta_mean_sd(a, b)
    assert mean == pytest.approx(0.24)
    assert sd == pytest.approx((6 * 19 / (25 ** 2 * 26)) ** 0.5)


def test_prob_above_symmetric_is_half():
    assert stats.prob_above(10, 10, 0.5) == pytest.approx(0.5)


def test_prob_above_falls_as_threshold_rises():
    assert stats.prob_above(10, 10, 0.4) > stats.prob_above(10, 10, 0.6)


def test_evidence_label_boundaries():
    assert stats.evidence_label(25, 25, 12) == "strong"
    assert stats.evidence_label(24, 25, 12) == "moderate"
    assert stats.evidence_label(12, 25, 12) == "moderate"
    assert stats.evidence_label(11, 25, 12) == "thin"


def test_percentile_and_median():
    assert stats.median([1, 3, 2]) == 2
    assert stats.percentile([0, 10], 0.75) == pytest.approx(7.5)
    assert stats.median([]) is None


def test_prob_above_degenerate_posterior_does_not_divide_by_zero():
    assert stats.prob_above(0.0, 25.0, 0.0) == pytest.approx(0.5)
    assert stats.prob_above(0.0, 25.0, 0.1) == 0.0


def test_poisson_binomial_tail_two_coins_hand_computed():
    # coins 0.5 and 0.2: P(0)=0.4, P(1)=0.5, P(2)=0.1
    assert stats.poisson_binomial_tail(1, [0.5, 0.2]) == pytest.approx(0.6)
    assert stats.poisson_binomial_tail(2, [0.5, 0.2]) == pytest.approx(0.1)
    assert stats.poisson_binomial_tail(0, [0.5, 0.2]) == pytest.approx(1.0)
