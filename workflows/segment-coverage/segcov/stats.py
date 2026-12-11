"""Small-sample statistics: shrinkage, intervals, probabilities. Standard library only."""
import math
from functools import lru_cache


def posterior_params(adj_wins, n, segment_rate, k):
    """Beta parameters (a, b) of the blended estimate: adjusted wins plus k segment-average deals."""
    a = adj_wins + k * segment_rate
    b = (n - adj_wins) + k * (1 - segment_rate)
    return a, b


def prob_text(x, digits=0):
    """A probability as text. Never 100% or 0%: values above 0.99 show as '>99%' and values below 0.01 as '<1%'.
    One function for every report, chart and log line, so the display rule is applied everywhere."""
    if x is None:
        return "-"
    if x > 0.99:
        return ">99%"
    if x < 0.01:
        return "<1%"
    return f"{100 * x:.{digits}f}%"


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


def beta_from_mean_sd(mean, sd):
    """Beta(a, b) with the given mean and standard deviation (method of moments). The sd is capped at what a Beta allows."""
    mean = min(max(mean, 1e-6), 1 - 1e-6)
    var = max(min(sd * sd, mean * (1 - mean) * 0.99), 1e-8)
    n = mean * (1 - mean) / var - 1
    return mean * n, (1 - mean) * n


@lru_cache(maxsize=200000)
def prob_greater(a1, b1, a2, b2, points=500):
    """P(X > Y) for independent X ~ Beta(a1, b1) and Y ~ Beta(a2, b2): both rates uncertain.
    Numerical integration on a grid that is dense near 0 and 1. Ties count half, so two identical
    distributions give exactly 0.5 and swapping X and Y gives exactly 1 minus the result."""
    a1, b1, a2, b2 = (max(v, 1e-6) for v in (a1, b1, a2, b2))      # a Beta needs positive parameters
    xs = [0.5 * (1 - math.cos(math.pi * (i + 0.5) / points)) for i in range(points)]
    edges = [0.5 * (1 - math.cos(math.pi * i / points)) for i in range(points + 1)]

    def masses(a, b):
        const = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        m = [math.exp(const + (a - 1) * math.log(x) + (b - 1) * math.log1p(-x)) * (edges[i + 1] - edges[i]) for i, x in enumerate(xs)]
        t = sum(m)
        return [v / t for v in m]

    mx, my = masses(a1, b1), masses(a2, b2)
    below_y, total = 0.0, 0.0
    for i in range(points):
        total += mx[i] * (below_y + my[i] / 2)
        below_y += my[i]
    return total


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
