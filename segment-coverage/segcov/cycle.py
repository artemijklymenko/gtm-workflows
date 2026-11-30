"""Cycle length: time in each stage compared with the typical time for that stage, size band and source."""
from collections import defaultdict

from .stats import median

OPEN_STAGES = ["Discovery", "Qualified", "Solution Fit", "Proposal", "Negotiation"]


def size_band_edges(amounts, quantiles):
    """Cut points between size bands, taken from quantiles of the amounts."""
    s = sorted(amounts)
    return [s[min(len(s) - 1, round(q * len(s)))] for q in quantiles]


def size_band(amount, edges):
    """0 for the smallest band, up to len(edges)."""
    return sum(amount >= e for e in edges)


def stage_durations(history):
    """deal_id -> list of (stage, days spent). The final closed stage has no duration."""
    by = defaultdict(list)
    for h in history:
        by[h["deal_id"]].append(h)
    out = {}
    for did, rows in by.items():
        rows.sort(key=lambda r: r["change_seq"])
        spans = []
        for cur, nxt in zip(rows, rows[1:]):
            spans.append((cur["to_stage"], (nxt["changed_at"] - cur["changed_at"]).total_seconds() / 86400))
        out[did] = spans
    return out


def typical_days(deals, durations, edges, min_obs=5):
    """Return a function (stage, band, source) -> median days. Falls back to (stage, band),
    then to stage alone, when fewer than min_obs observations exist."""
    full, by_band, by_stage = defaultdict(list), defaultdict(list), defaultdict(list)
    for d in deals:
        band = size_band(d["amount_eur"], edges)
        for stage, days in durations.get(d["deal_id"], []):
            full[(stage, band, d["source"])].append(days)
            by_band[(stage, band)].append(days)
            by_stage[stage].append(days)

    def lookup(stage, band, source):
        for table, key in ((full, (stage, band, source)), (by_band, (stage, band)), (by_stage, stage)):
            if len(table.get(key, [])) >= min_obs:
                return median(table[key])
        return median(by_stage.get(stage, [])) or 0.0

    return lookup


def deal_cycle(deal, durations, edges, lookup):
    """(actual days, expected days) for one deal, summed over the stages it passed through."""
    band = size_band(deal["amount_eur"], edges)
    spans = durations.get(deal["deal_id"], [])
    actual = sum(days for _, days in spans)
    expected = sum(lookup(stage, band, deal["source"]) for stage, _ in spans)
    return actual, expected


def shrunk_cycle_ratio(actual, expected, avg_expected_per_deal, pseudo_deals):
    """Cycle ratio blended towards 1.0 as if pseudo_deals typical deals were added."""
    pad = pseudo_deals * avg_expected_per_deal
    return (actual + pad) / (expected + pad) if (expected + pad) else 1.0
