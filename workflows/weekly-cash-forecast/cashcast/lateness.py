"""Typical lateness of a customer, and its trend, from invoices settled before the cut."""
from collections import defaultdict
from statistics import median


def weighted_median(values, weights):
    """Smallest value where the running weight reaches half. At exactly half, the mean of that value and the next."""
    pairs = sorted(zip(values, weights), key=lambda p: p[0])
    total = sum(w for _, w in pairs)
    run = 0.0
    for i, (v, w) in enumerate(pairs):
        run += w
        if run * 2 > total + 1e-12:
            return float(v)
        if abs(run * 2 - total) <= 1e-12 and i + 1 < len(pairs):
            return (v + pairs[i + 1][0]) / 2
    return float(pairs[-1][0])


def theil_sen(ys):
    slopes = [(ys[j] - ys[i]) / (j - i) for i in range(len(ys)) for j in range(i + 1, len(ys))]
    return median(slopes) if slopes else 0.0


def round_half_up(x):
    import math
    return int(math.floor(x + 0.5))


class History:
    """Settled-invoice lateness for every customer, as known on one Monday."""

    def __init__(self, snapshot, segment_of, cfg):
        self.cfg = cfg
        by_cust = defaultdict(list)
        for s in snapshot.values():
            if s.settled_on is not None:
                by_cust[s.invoice.customer_id].append((s.invoice.due_date, s.invoice.invoice_id, s.settled_on, s.lateness))
        self.by_cust = {c: sorted(v) for c, v in by_cust.items()}
        seg = defaultdict(list)
        for c, v in self.by_cust.items():
            for due, iid, settled, late in v:
                seg[segment_of(c)].append((settled, iid, late))
        self.seg = {k: [x[2] for x in sorted(v)[-cfg["lateness"]["segment_history"]:]] for k, v in seg.items()}
        allv = sorted((settled, iid, late) for v in seg.values() for settled, iid, late in v)
        self.company = [x[2] for x in allv[-cfg["lateness"]["segment_history"]:]]
        self.segment_of = segment_of

    def count(self, cid):
        return len(self.by_cust.get(cid, []))

    def typical(self, cid):
        """Returns (days, basis) where basis is customer, segment, company or none."""
        lc = self.cfg["lateness"]
        v = self.by_cust.get(cid, [])
        if len(v) >= lc["min_history"]:
            last = [x[3] for x in v[-lc["history_invoices"]:]]
            w = [lc["decay"] ** (len(last) - 1 - i) for i in range(len(last))]
            return weighted_median(last, w), "customer"
        seg = self.seg.get(self.segment_of(cid), [])
        if len(seg) >= lc["segment_min"]:
            return float(median(seg)), "segment"
        if self.company:
            return float(median(self.company)), "company"
        return 0.0, "none"

    def trend(self, cid):
        """Days of extra lateness to add for a customer who is getting later (or earlier). 0 when the evidence is thin."""
        tc = self.cfg["trend"]
        v = self.by_cust.get(cid, [])
        if len(v) < tc["min_invoices"]:
            return 0.0
        ys = [x[3] for x in v[-tc["window"]:]]
        slope = theil_sen(ys)
        if abs(slope) < tc["min_slope_days"]:
            return 0.0
        return max(-tc["cap_days"], min(tc["cap_days"], slope * tc["steps_ahead"]))
