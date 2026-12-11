"""The small-sample guard: when a difference between two periods may be called a change."""
import math
import random
from dataclasses import dataclass


@dataclass
class Rate:
    num: float
    den: float

    @property
    def value(self):
        return None if not self.den else self.num / self.den


@dataclass
class Verdict:
    called: bool
    direction: str     # up, down or none
    reason: str
    relative: object   # relative change, or None
    n_cur: int
    n_prior: int
    looked_big: bool   # relative change at or above the threshold, whatever the verdict

    @property
    def text(self):
        if self.called:
            return "%s (%s)" % ("up" if self.direction == "up" else "down", self.reason)
        return "no clear change (%s)" % self.reason


def _relative(cur, prior):
    if prior in (None, 0) or cur is None:
        return None
    return (cur - prior) / abs(prior)


def _decide(cur, prior, n_cur, n_prior, significant, sig_text, cfg):
    g = cfg["change_guard"]
    rel = _relative(cur, prior)
    looked_big = rel is not None and abs(rel) >= g["min_relative_change"]
    if min(n_cur, n_prior) < g["min_deals"]:
        return Verdict(False, "none", "only %d deals in the smaller period, the minimum is %d"
                       % (min(n_cur, n_prior), g["min_deals"]), rel, n_cur, n_prior, looked_big)
    if rel is None:
        return Verdict(False, "none", "no prior figure to compare with", rel, n_cur, n_prior, False)
    if abs(rel) < g["min_relative_change"]:
        return Verdict(False, "none", "move of %+.1f%% is under the %d%% threshold"
                       % (100 * rel, round(100 * g["min_relative_change"])), rel, n_cur, n_prior, False)
    if not significant:
        return Verdict(False, "none", "move of %+.1f%% is inside the noise, %s" % (100 * rel, sig_text),
                       rel, n_cur, n_prior, True)
    return Verdict(True, "up" if rel > 0 else "down", "%+.1f%%, %s" % (100 * rel, sig_text), rel, n_cur, n_prior, True)


def judge_count(cur_n, prior_n, cfg):
    """Two counts of events over equal periods. Poisson: the difference has a variance of the sum."""
    total = cur_n + prior_n
    z = abs(cur_n - prior_n) / math.sqrt(total) if total else 0.0
    return _decide(cur_n, prior_n, cur_n, prior_n, z >= cfg["change_guard"]["z"], "z = %.2f" % z, cfg)


def judge_rate(cur, prior, cfg):
    """Two proportions. Pooled two-sample z test."""
    n1, n0 = cur.den, prior.den
    if not n1 or not n0:
        return _decide(cur.value, prior.value, int(n1), int(n0), False, "no deals", cfg)
    p = (cur.num + prior.num) / (n1 + n0)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n0))
    z = abs(cur.value - prior.value) / se if se else 0.0
    return _decide(cur.value, prior.value, int(n1), int(n0), z >= cfg["change_guard"]["z"], "z = %.2f" % z, cfg)


def judge_total(cur_amounts, prior_amounts, cfg):
    """Two totals of amounts. A compound Poisson total has a variance of the sum of squared amounts."""
    t1, t0 = sum(cur_amounts), sum(prior_amounts)
    var = sum(x * x for x in cur_amounts) + sum(x * x for x in prior_amounts)
    z = abs(t1 - t0) / math.sqrt(var) if var else 0.0
    return _decide(t1, t0, len(cur_amounts), len(prior_amounts), z >= cfg["change_guard"]["z"], "z = %.2f" % z, cfg)


def bootstrap_interval(a, b, stat, resamples, level, seed):
    """Percentile interval of stat(a) - stat(b) over independent resamples. Deterministic for a seed."""
    rng = random.Random(seed)
    diffs = []
    for _ in range(resamples):
        ra = [a[rng.randrange(len(a))] for _ in a]
        rb = [b[rng.randrange(len(b))] for _ in b]
        diffs.append(stat(ra) - stat(rb))
    diffs.sort()
    lo = diffs[int((1 - level) / 2 * resamples)]
    hi = diffs[min(resamples - 1, int((1 + level) / 2 * resamples))]
    return lo, hi


def judge_bootstrap(cur_items, prior_items, stat, cfg, seed):
    """Two samples compared through a statistic (mean, median, ratio). Significant when the interval excludes zero."""
    g = cfg["change_guard"]
    if not cur_items or not prior_items:
        return _decide(None, None, len(cur_items), len(prior_items), False, "no deals", cfg)
    c, p = stat(cur_items), stat(prior_items)
    n_small = min(len(cur_items), len(prior_items))
    if n_small < g["min_deals"]:  # skip the resampling, the verdict does not depend on it
        return _decide(c, p, len(cur_items), len(prior_items), False, "", cfg)
    lo, hi = bootstrap_interval(cur_items, prior_items, stat, g["bootstrap_resamples"], g["interval"], seed)
    significant = lo > 0 or hi < 0
    return _decide(c, p, len(cur_items), len(prior_items), significant,
                   "95%% interval for the difference %.4g to %.4g" % (lo, hi), cfg)
