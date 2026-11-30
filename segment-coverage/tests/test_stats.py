import pytest

from segcov import stats


def test_shrinkage_weights_hand_computed():
    # 3 wins in 10 deals, segment 20 percent, k = 15: (3 + 15 x 0.20) / (10 + 15) = 0.24, the mean of the posterior
    a, b = stats.posterior_params(3, 10, 0.20, 15)
    assert stats.beta_mean_sd(a, b)[0] == pytest.approx(0.24)


def test_a_rate_on_few_deals_moves_less_than_the_same_rate_on_many():
    seg = 0.20
    small = stats.beta_mean_sd(*stats.posterior_params(5, 5, seg, 15))[0]       # raw 100 percent on 5 deals
    large = stats.beta_mean_sd(*stats.posterior_params(50, 50, seg, 15))[0]     # raw 100 percent on 50 deals
    assert seg < small < large < 1.0
    assert small == pytest.approx((5 + 3) / 20)


def test_no_deals_gives_the_segment_rate():
    assert stats.beta_mean_sd(*stats.posterior_params(0, 0, 0.2, 15))[0] == pytest.approx(0.2)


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
    assert stats.percentile([0, 10], 0.75) == pytest.approx(7.5)
    assert stats.percentile([], 0.5) is None


def test_prob_above_degenerate_posterior_does_not_divide_by_zero():
    assert stats.prob_above(0.0, 25.0, 0.0) == pytest.approx(0.5)
    assert stats.prob_above(0.0, 25.0, 0.1) == 0.0


def test_poisson_binomial_tail_two_coins_hand_computed():
    # coins 0.5 and 0.2: P(0)=0.4, P(1)=0.5, P(2)=0.1
    assert stats.poisson_binomial_tail(1, [0.5, 0.2]) == pytest.approx(0.6)
    assert stats.poisson_binomial_tail(2, [0.5, 0.2]) == pytest.approx(0.1)
    assert stats.poisson_binomial_tail(0, [0.5, 0.2]) == pytest.approx(1.0)


def _numeric_cdf(a, b, x, steps=200000):
    """Independent check: midpoint-rule integral of the Beta density."""
    import math
    norm = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b))
    h = x / steps
    return sum(norm * ((i + 0.5) * h) ** (a - 1) * (1 - (i + 0.5) * h) ** (b - 1) for i in range(steps)) * h


def test_beta_cdf_hand_checked_values():
    assert stats.beta_cdf(1, 1, 0.3) == pytest.approx(0.3)
    assert stats.beta_cdf(1, 4, 0.2) == pytest.approx(1 - 0.8 ** 4)            # Beta(1, b): 1 - (1 - x)^b
    assert stats.beta_cdf(2, 3, 0.4) == pytest.approx(6 * 0.16 - 8 * 0.064 + 3 * 0.0256)   # 0.5248, worked by hand
    assert stats.beta_cdf(5, 5, 0.5) == pytest.approx(0.5)
    assert stats.beta_cdf(3, 7, 0.0) == 0.0 and stats.beta_cdf(3, 7, 1.0) == 1.0


def test_beta_cdf_agrees_with_numerical_integration():
    for a, b, x in [(2.5, 30.0, 0.05), (3.2, 39.8, 0.147), (8.0, 20.0, 0.3), (1.2, 6.0, 0.5), (25.0, 4.0, 0.8)]:
        assert stats.beta_cdf(a, b, x) == pytest.approx(_numeric_cdf(a, b, x), abs=1e-5)


def test_exact_probability_differs_from_the_normal_approximation_in_the_tail():
    # A skewed posterior near zero: Beta(2.5, 30) above 0.2. The exact value (checked by numerical integration)
    # is 1.75 percent. A normal curve with the same mean and spread says 0.4 percent, more than four times too small.
    import math
    a, b = 2.5, 30.0
    mean, sd = stats.beta_mean_sd(a, b)
    normal = 1 - 0.5 * (1 + math.erf((0.2 - mean) / sd / math.sqrt(2)))
    assert stats.prob_above(a, b, 0.2) == pytest.approx(1 - _numeric_cdf(a, b, 0.2, 400000), abs=1e-6)
    assert stats.prob_above(a, b, 0.2) == pytest.approx(0.0175, abs=5e-4)
    assert stats.prob_above(a, b, 0.2) > 4 * normal


def test_beta_quantile_inverts_the_cdf_and_interval_holds_95_percent():
    lo, hi = stats.credible_interval(6.0, 19.0)
    assert stats.beta_cdf(6.0, 19.0, hi) - stats.beta_cdf(6.0, 19.0, lo) == pytest.approx(0.95, abs=1e-6)
    assert stats.beta_quantile(1, 1, 0.37) == pytest.approx(0.37, abs=1e-9)


def test_two_sided_probability_of_identical_distributions_is_one_half():
    assert stats.prob_greater(3, 7, 3, 7) == pytest.approx(0.5, abs=1e-9)
    assert stats.prob_greater(0.4, 9, 0.4, 9) == pytest.approx(0.5, abs=1e-9)


def test_two_sided_probability_swaps_to_one_minus():
    p = stats.prob_greater(4, 11, 9, 20)
    assert stats.prob_greater(9, 20, 4, 11) == pytest.approx(1 - p, abs=1e-9)


def test_a_very_large_comparator_sample_reproduces_the_one_sided_answer():
    a, b = 4.0, 11.0
    rate = 0.2
    one_sided = stats.prob_above(a, b, rate)
    two_sided = stats.prob_greater(a, b, rate * 100000, (1 - rate) * 100000)
    assert two_sided == pytest.approx(one_sided, abs=2e-3)


def test_a_small_comparator_sample_pulls_the_answer_toward_one_half():
    a, b = 8.0, 12.0
    big = stats.prob_greater(a, b, 0.2 * 10000, 0.8 * 10000)
    small = stats.prob_greater(a, b, 0.2 * 10, 0.8 * 10)
    assert 0.5 < small < big


def test_two_sided_probability_matches_brute_force_integration_on_a_hand_case():
    # X ~ Beta(1, 1) (uniform), Y ~ Beta(2, 1) (density 2y): P(X > Y) = integral of (1 - x^2) dx... = 1/3
    assert stats.prob_greater(1, 1, 2, 1) == pytest.approx(1 / 3, abs=2e-3)


def test_beta_from_mean_sd_round_trips():
    a, b = stats.beta_from_mean_sd(0.2, 0.05)
    m, sd = stats.beta_mean_sd(a, b)
    assert m == pytest.approx(0.2) and sd == pytest.approx(0.05)
