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
    if overall == 0:                      # no wins anywhere: no source stands out
        return {src: 1.0 for src in by}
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


def reference_for_cell(seg_n, seg_w, seg_f, n, w, f, fallback_rate, floor, leave_one_out):
    """Rate the cell is compared with, and the wins its deals would earn at that rate.
    seg_n, seg_w, seg_f: closed deals, wins and the sum of source factors in the whole segment.
    n, w, f: the same for the cell. With leave_one_out the cell's own deals are removed from the segment first,
    so a rep is judged against the other reps; otherwise against the whole segment.
    The expected wins give each deal its source factor's share of the reference wins."""
    if leave_one_out:
        n_ref, w_ref, f_ref = seg_n - n, seg_w - w, seg_f - f
    else:
        n_ref, w_ref, f_ref = seg_n, seg_w, seg_f
    rate = w_ref / n_ref if n_ref > 0 else fallback_rate
    expected = w_ref * f / f_ref if f_ref > 0 else 0.0
    return max(rate, floor), expected


def at_standard_mix(wins, n, factor_sum, standard):
    """Wins that a group of n deals would have had at the standard mix, where 'standard' is the mean source factor
    of the mix everything is put on. The group's own mean factor is factor_sum / n.
    Unchanged when the group is empty or its factor sum is 0. Used for both sides of a comparison, so a rep and the
    other reps are put on the same footing (the segment's average source mix)."""
    if n <= 0 or factor_sum <= 0:
        return float(wins)
    return wins * standard / (factor_sum / n)
