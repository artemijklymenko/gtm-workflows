"""Capacity and hiring view: open deals an AE can hold, and load per segment."""
from collections import defaultdict

from .stats import percentile


def weekly_open_counts(snapshots, deals_by_id):
    """Return (per_ae, per_segment, weeks): lists of weekly open-deal counts per AE and per segment,
    and the number of snapshot weeks. All sources count, because every open deal takes AE time."""
    ae_week = defaultdict(lambda: defaultdict(int))
    seg_week = defaultdict(lambda: defaultdict(int))
    weeks = set()
    for row in snapshots:
        d = deals_by_id.get(row["deal_id"])
        if d is None:
            continue
        w = row["snapshot_date"]
        weeks.add(w)
        ae_week[d["owner_ae_id"]][w] += 1
        seg_week[d["segment_id"]][w] += 1
    return ae_week, seg_week, sorted(weeks)


def ae_capacity(ae_week, weeks, aes, q):
    """Capacity per AE: the q-th percentile of that AE's weekly open-deal counts, then the median across AEs
    so that one busy AE does not set the bar. Returns (per-AE dict, typical capacity)."""
    per = {ae: percentile([ae_week[ae].get(w, 0) for w in weeks], q) for ae in aes}
    vals = sorted(per.values())
    mid = len(vals) // 2
    typical = vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2
    return per, typical


def segment_demand(seg_week, weeks):
    """Average open deals per segment over the weeks."""
    return {s: sum(c.get(w, 0) for w in weeks) / len(weeks) for s, c in seg_week.items()}


def segment_capacity(coverage, cap_per_ae):
    """Each AE's capacity is split evenly across the segments the AE covers."""
    out = defaultdict(float)
    for ae, segs in coverage.items():
        for s in segs:
            out[s] += cap_per_ae[ae] / len(segs)
    return dict(out)


def load_view(coverage, demand, cap_per_ae, typical_cap, cfg):
    """Per segment: demand, capacity, load ratio, status and AE-equivalent shortfall (positive) or spare (negative)."""
    cap = segment_capacity(coverage, cap_per_ae)
    c = cfg["capacity"]
    out = {}
    for s in sorted(set(demand) | set(cap)):
        d, k = demand.get(s, 0.0), cap.get(s, 0.0)
        ratio = d / k if k else float("inf")
        status = "over" if ratio > c["over_load_ratio"] else "spare" if ratio < c["spare_load_ratio"] else "balanced"
        out[s] = {"demand": d, "capacity": k, "load_ratio": ratio, "status": status,
                  "ae_gap": (d - k) / typical_cap if typical_cap else 0.0}
    return out


def hiring_view(view, cfg):
    """Segments where the shortfall is at least the hiring threshold in AEs. Empty list means no hire."""
    t = cfg["capacity"]["hire_min_ae_shortfall"]
    return sorted([(s, v["ae_gap"]) for s, v in view.items() if v["ae_gap"] >= t], key=lambda x: -x[1])


def make_load_ok(current, demand, cap_per_ae, typical_cap, cfg):
    """Return a function that says whether a proposed map keeps every segment's load at or below
    the larger of its current load and the over-load ratio."""
    base = load_view(current, demand, cap_per_ae, typical_cap, cfg)
    limit = cfg["capacity"]["over_load_ratio"]

    def load_ok(coverage):
        new = load_view(coverage, demand, cap_per_ae, typical_cap, cfg)
        return all(new[s]["load_ratio"] <= max(base[s]["load_ratio"], limit) for s in new)

    return load_ok
