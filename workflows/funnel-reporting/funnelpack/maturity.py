"""The maturity rule: when is a creation cohort old enough to report a win rate on."""
import math

from . import cal


def nearest_rank(values, q):
    """Smallest value such that at least a share q of the values are at or below it."""
    if not values:
        return None
    ordered = sorted(values)
    k = max(1, math.ceil(q * len(ordered)))
    return ordered[k - 1]


def resolved_cycle_days(deals):
    return [(d.close - d.created).days for d in deals if d.outcome != "open"]


def maturity_days(deals, cfg):
    p = nearest_rank(resolved_cycle_days(deals), cfg["maturity"]["percentile"])
    if p is None:
        return cfg["maturity"]["floor_days"]
    return max(cfg["maturity"]["floor_days"], p)


def is_mature(month, as_of, days):
    """A creation month is mature when its last day plus the maturity age is on or before the as-of date."""
    return cal.month_end(month).toordinal() + days <= as_of.toordinal()


def mature_months(window_start, as_of, days):
    return [m for m in cal.months_between(window_start, as_of) if is_mature(m, as_of, days)]
