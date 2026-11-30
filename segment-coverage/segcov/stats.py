"""Small-sample statistics: shrinkage, intervals, probabilities. Standard library only."""
import math


def shrunk_rate(wins, n, segment_rate, k):
    """Blend the rep's rate with the segment rate as if k average deals were added."""
    return (wins + k * segment_rate) / (n + k)


def posterior_params(adj_wins, n, segment_rate, k):
    """Beta parameters (a, b) of the blended estimate: adjusted wins plus k segment-average deals."""
    a = adj_wins + k * segment_rate
    b = (n - adj_wins) + k * (1 - segment_rate)
    return a, b


def beta_mean_sd(a, b):
    """Mean and standard deviation of a Beta(a, b)."""
    mean = a / (a + b)
    var = a * b / ((a + b) ** 2 * (a + b + 1))
    return mean, math.sqrt(var)


def _beta_cf(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz method)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        num = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + num * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + num / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        num = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + num * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + num / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return h


def beta_cdf(a, b, x):
    """Exact P(X <= x) for X ~ Beta(a, b): the regularised incomplete beta function."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_cf(a, b, x) / a
    return 1.0 - front * _beta_cf(b, a, 1.0 - x) / b


def prob_above(a, b, threshold):
    """Exact P(true rate > threshold) for Beta(a, b)."""
    if a <= 0 or b <= 0:                      # degenerate posterior: all mass at one end
        mean = a / (a + b) if a + b > 0 else 0.0
        return 0.5 if mean == threshold else float(mean > threshold)
    return 1.0 - beta_cdf(a, b, threshold)


def beta_quantile(a, b, q):
    """Value x with P(X <= x) = q, found by bisection."""
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if beta_cdf(a, b, mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def credible_interval(a, b, level=0.95):
    """Central interval of Beta(a, b) holding the given probability."""
    tail = (1 - level) / 2
    return (beta_quantile(a, b, tail), beta_quantile(a, b, 1 - tail))


def evidence_label(n, strong_min, moderate_min):
    """strong / moderate / thin from the number of closed deals."""
    if n >= strong_min:
        return "strong"
    if n >= moderate_min:
        return "moderate"
    return "thin"


def percentile(values, q):
    """Linear-interpolated percentile (q in 0..1) of a list. None when empty."""
    if not values:
        return None
    s = sorted(values)
    pos = q * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def median(values):
    """Median of a list. None when empty."""
    return percentile(values, 0.5)


def poisson_binomial_tail(wins, probs):
    """Exact P(wins >= observed) when each deal wins independently with its own probability.
    Built by adding one deal at a time to the distribution of the number of wins."""
    dist = [1.0]
    for p in probs:
        new = [0.0] * (len(dist) + 1)
        for i, x in enumerate(dist):
            new[i] += x * (1 - p)
            new[i + 1] += x * p
        dist = new
    return sum(dist[int(round(wins)):])
