"""Small-sample statistics: shrinkage, intervals, probabilities. Standard library only."""
import math


def raw_rate(wins, n):
    """Wins over closed deals. None when there are no deals."""
    return wins / n if n else None


def shrunk_rate(wins, n, segment_rate, k):
    """Blend the rep's rate with the segment rate as if k average deals were added."""
    return (wins + k * segment_rate) / (n + k)


def wilson_interval(wins, n, z=1.96):
    """Wilson score interval for a raw win rate. (0, 1) when n is 0."""
    if n == 0:
        return (0.0, 1.0)
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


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


def normal_cdf(x):
    """Standard normal cumulative probability."""
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def prob_above(a, b, threshold):
    """Approximate P(true rate > threshold) for Beta(a, b), using a normal approximation."""
    mean, sd = beta_mean_sd(a, b)
    if sd == 0:
        return 0.5 if mean == threshold else float(mean > threshold)
    return 1 - normal_cdf((threshold - mean) / sd)


def credible_interval(a, b, z=1.96):
    """Approximate interval for Beta(a, b): mean +/- z sd, clipped to [0, 1]."""
    mean, sd = beta_mean_sd(a, b)
    return (max(0.0, mean - z * sd), min(1.0, mean + z * sd))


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


def poisson_binomial_z(wins, probs):
    """z-score of observed wins against the sum of expected win probabilities."""
    mean = sum(probs)
    var = sum(p * (1 - p) for p in probs)
    if var <= 0:
        return 0.0
    return (wins - mean) / math.sqrt(var)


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
