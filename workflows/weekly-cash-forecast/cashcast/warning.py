"""Early warning to customer success: customers whose lateness is trending up."""
from collections import defaultdict

from .lateness import History, theil_sen


def flags(snapshot, history, cfg, cut, world=None):
    """Customers flagged on one Monday: {customer_id: (type, slope, latest)}. A customer known to have churned is not flagged."""
    ec = cfg["early_warning"]
    out = {}
    for cid, v in history.by_cust.items():
        if world is not None and world.churned_known(cid, cut):
            continue
        ys = [x[3] for x in v[-ec["window"]:]]
        if len(v) >= ec["min_invoices"]:
            slope = theil_sen(ys)
            if slope >= ec["min_slope_days"] and ys[-1] >= ec["min_latest_lateness"]:
                out[cid] = ("trend", slope, ys[-1])
    worst = {}
    for s in snapshot.values():
        cid = s.invoice.customer_id
        if s.balance > 0 and cid not in out and not (world is not None and world.churned_known(cid, cut)) and len(history.by_cust.get(cid, [])) >= 2:
            past = (cut - s.invoice.due_date).days
            recent = [x[3] for x in history.by_cust[cid][-ec["breach_lookback"]:]]
            if past > max(max(recent), 0) + ec["breach_margin_days"]:
                if cid not in worst or past > worst[cid][1]:
                    worst[cid] = ("breach", float(past), float(past))
    out.update(worst)
    return out


def weekly(ledger, world, cfg, cuts):
    """Run the flags over every Monday. Returns {customer_id: {"first": date, "last": date, "type": str, "slope": x, "latest": y, "n": weeks}}."""
    seen = {}
    last_cut = None
    for m in cuts:
        snap = ledger.snapshot(m)
        hist = History(snap, world.segment, cfg)
        for cid, (typ, slope, latest) in flags(snap, hist, cfg, m, world).items():
            r = seen.setdefault(cid, {"first": m, "weeks": 0})
            r.update({"last": m, "type": typ, "slope": slope, "latest": latest})
            r["weeks"] += 1
        last_cut = m
    return seen, last_cut
