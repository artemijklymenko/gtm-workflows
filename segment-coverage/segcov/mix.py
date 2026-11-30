"""Mix adjustment: compare reps as if they had worked the segment's average source mix."""
from collections import defaultdict


def win_rate(deals):
    """Wins over deals in a list of closed deals. 0.0 for an empty list."""
    return sum(d["outcome"] == "won" for d in deals) / len(deals) if deals else 0.0


def segment_rates(closed):
    """Win rate per segment id."""
    by = defaultdict(list)
    for d in closed:
        by[d["segment_id"]].append(d)
    return {s: win_rate(v) for s, v in by.items()}


def source_factors(closed):
    """Company-wide win rate of each source divided by the company win rate."""
    overall = win_rate(closed)
    by = defaultdict(list)
    for d in closed:
        by[d["source"]].append(d)
    return {src: win_rate(v) / overall for src, v in by.items()}


def expected_win_probs(closed):
    """Expected win probability per deal id: segment rate x source factor, rescaled per segment
    so that expected wins in the segment equal actual wins."""
    seg_rate = segment_rates(closed)
    factor = source_factors(closed)
    raw = {d["deal_id"]: seg_rate[d["segment_id"]] * factor[d["source"]] for d in closed}
    by = defaultdict(list)
    for d in closed:
        by[d["segment_id"]].append(d)
    probs = {}
    for seg, ds in by.items():
        wins = sum(d["outcome"] == "won" for d in ds)
        total = sum(raw[d["deal_id"]] for d in ds)
        scale = wins / total if total else 0.0
        for d in ds:
            probs[d["deal_id"]] = raw[d["deal_id"]] * scale
    return probs


def mix_adjusted_wins(wins, n, expected_wins, segment_rate):
    """Scale a cell's wins to what they would be at the segment's average mix.
    adjusted = wins x (n x segment_rate) / expected_wins. Unchanged when expected is 0."""
    if expected_wins <= 0:
        return float(wins)
    return wins * (n * segment_rate) / expected_wins
