"""Monitor checks, as functions on plain series. They are tested on made-up series. No monitor job runs."""
import math
from collections import Counter, defaultdict
from datetime import datetime
from statistics import median

from .common import daterange


def feed_flags(daily, cfg):
    """daily: list of counts, one per day. Flags a feed that stopped, runs low, or doubled, against the trailing median."""
    m = cfg["monitor"]
    flags, zero_run, low_run = [], 0, 0
    for i, n in enumerate(daily):
        if i < m["trailing_days"]:
            continue
        base = median(daily[i - m["trailing_days"]:i])
        zero_run = zero_run + 1 if n == 0 else 0
        low_run = low_run + 1 if base >= m["low_min_base"] and 0 < n < m["feed_low_share"] * base else 0
        # a quiet feed needs a longer silence before it counts: enough days that at least this many events were expected
        stop_days = max(m["feed_stop_days"], math.ceil(m["expected_events_to_flag_stop"] / base)) if base > 0 else None
        if stop_days and zero_run == stop_days:
            flags.append((i, "stopped"))
        elif low_run == m["feed_low_days"]:
            flags.append((i, "low"))
        if base > 0 and n > m["feed_double_factor"] * base and n >= base + m["doubled_sigma"] * math.sqrt(base):
            flags.append((i, "doubled"))
    return flags


def match_drift(weekly_share, cfg):
    """weekly_share: auto-matched share per week (0 to 1). Flags a week that falls the set number of points below the trailing mean."""
    m = cfg["monitor"]
    out = []
    for i, s in enumerate(weekly_share):
        if i < m["trailing_weeks"]:
            continue
        prior = weekly_share[i - m["trailing_weeks"]:i]
        if s < sum(prior) / len(prior) - m["match_drop_points"] / 100:
            out.append(i)
    return out


def cap_flag(weekly_share_at_cap, cfg):
    """True when the share of rep-days at the cap stays above the limit for the set number of weeks in a row."""
    m, run = cfg["monitor"], 0
    for s in weekly_share_at_cap:
        run = run + 1 if s > m["cap_share_flag"] else 0
        if run >= m["cap_flag_weeks"]:
            return True
    return False


def unrouted_flag(count):
    return count > 0


def run_monitor(result, cfg):
    """Apply the checks to this run. Returns counts of flags by kind, per feed."""
    start, end = cfg["window"]["start"], cfg["window"]["end"]
    days = list(daterange(start, end))
    per_feed = defaultdict(Counter)
    for d in result["decisions"]:
        if d["final_stage"] != "intake":                      # rows that passed intake have a known feed and a valid time
            per_feed[d["feed"]][datetime.fromisoformat(d["arrived_at"]).date()] += 1
    out = {"feeds": {}, "unrouted": len(result["unrouted"])}
    for feed in sorted(cfg["feeds"]):
        daily = [per_feed[feed].get(d, 0) for d in days]
        out["feeds"][feed] = Counter(kind for _, kind in feed_flags(daily, cfg))
    return out
