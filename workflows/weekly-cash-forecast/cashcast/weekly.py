"""Pieces of the weekly report: ageing, top late payers and the bridge from last week's forecast."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from . import forecast as fc
from .ledger import ZERO

AGEING_LABELS = ["Current", "1-30", "31-60", "61-90", "90+"]


def ageing(snapshot, cut, buckets):
    """Open balance by days past due. Current means not yet due (due on or after the Monday)."""
    out = [ZERO] * (len(buckets) + 2)
    counts = [0] * len(out)
    for s in snapshot.values():
        if s.balance <= 0:
            continue
        past = (cut - s.invoice.due_date).days
        if past <= 0:
            i = 0
        else:
            i = 1
            for b in buckets:
                if past > b:
                    i += 1
        out[i] += s.balance
        counts[i] += 1
    return list(zip(AGEING_LABELS, out, counts))


def top_late_payers(snapshot, history, world, cut, n):
    """Customers ranked by their own typical lateness, among those with enough history to say."""
    open_by = defaultdict(lambda: ZERO)
    for s in snapshot.values():
        open_by[s.invoice.customer_id] += s.balance
    rows = []
    for cid, v in history.by_cust.items():
        days, basis = history.typical(cid)
        if basis != "customer":
            continue
        rows.append({"customer_id": cid, "name": world.name(cid), "typical": days, "latest": v[-1][3], "settled": len(v),
                     "trend": history.trend(cid), "open": open_by[cid]})
    rows.sort(key=lambda r: (-r["typical"], r["customer_id"]))
    return rows[:n]


def _by_key(fcst, weeks):
    out = {}
    for ln in fcst.lines:
        if ln.week and weeks[0] <= ln.week <= weeks[1]:
            out[ln.key] = out.get(ln.key, ZERO) + ln.amount
    return out


def _collected_keys(ledger, prev_cut, cur_cut):
    """Keys of invoices that received a payment between the two Mondays and are fully paid on the later one."""
    out = set()
    for iid, lst in ledger.payments.items():
        if any(prev_cut <= d < cur_cut for d, _, _ in lst):
            inv = ledger.invoices[iid]
            if ledger.state(inv, cur_cut).settled_on is not None:
                out.add(inv.key)
    return out


def received_between(ledger, prev_cut, cur_cut):
    """Cash actually received on days prev_cut <= d < cur_cut."""
    return sum((a for lst in ledger.payments.values() for d, a, _ in lst if prev_cut <= d < cur_cut), ZERO)


def bridge(prev, cur, world, ledger=None):
    """From last Monday's 13-week total to this Monday's, key by key. Returns the walk and the detail lists.
    With the ledger, a line that left the forecast because the invoice was paid is called collected, not removed."""
    collected = _collected_keys(ledger, prev.cut, cur.cut) if ledger is not None else set()
    hz = cur.horizon
    prev_lines = {ln.key: ln for ln in prev.lines}
    cur_lines = {ln.key: ln for ln in cur.lines}
    p1 = _by_key(prev, (1, 1))
    pw = _by_key(prev, (2, hz))
    cw = _by_key(cur, (1, hz - 1))
    c_last = sum((ln.amount for ln in cur.lines if ln.week == hz), ZERO)
    steps = defaultdict(lambda: ZERO)
    who = defaultdict(list)
    for key in sorted(set(pw) | set(cw)):
        p, c = pw.get(key, ZERO), cw.get(key, ZERO)
        if p == c:
            continue
        delta = c - p
        cust = key[0]
        if p > 0 and c == 0:
            now = cur_lines.get(key)
            if now is not None and (now.week is None or now.week >= hz):
                tag = "pushed_out"
            else:
                tag = "collected" if key in collected else "gone"
        elif p == 0 and c > 0:
            if p1.get(key, ZERO) > 0:
                tag = "slipped_in"
            elif key in prev_lines:
                tag = "came_in"
            else:
                tag = "new"
        else:
            tag = "re_estimated"
        steps[tag] += delta
        who[tag].append((abs(delta), cust, delta, key))
    for t in who:
        who[t].sort(key=lambda x: (-x[0], x[3]))
    p_total = prev.total()
    p_first = sum(p1.values(), ZERO)
    walk = [("Last Monday's 13-week forecast", p_total), ("Less week 1, now past", -p_first)]
    order = [("slipped_in", "Slipped in from last week"), ("pushed_out", "Pushed later than the window"), ("collected", "Collected ahead of its forecast week"), ("gone", "Written off or removed"),
             ("came_in", "Came into the window"), ("new", "New invoices and contracts"), ("re_estimated", "Re-estimated amounts")]
    for tag, label in order:
        walk.append((label, steps.get(tag, ZERO)))
    walk.append(("New week 13", c_last))
    walk.append(("This Monday's 13-week forecast", cur.total()))
    check = p_total - p_first + sum(steps.values(), ZERO) + c_last
    return {"walk": walk, "closes": check == cur.total(), "who": {t: [(cust, world.name(cust), d) for _, cust, d, _ in v[:5]] for t, v in who.items()},
            "week1": _week1(prev, cur, p1), "received": received_between(ledger, prev.cut, cur.cut) if ledger is not None else None}


def _week1(prev, cur, p1):
    """What last Monday expected for the week that just ended, and what happened to it."""
    cur_lines = {ln.key: ln for ln in cur.lines}
    expected = sum(p1.values(), ZERO)
    still_open = ZERO
    slipped = []
    for ln in prev.lines:
        if ln.week != 1:
            continue
        now = cur_lines.get(ln.key)
        if now is not None:
            still_open += ln.amount
            slipped.append((ln.amount, ln.customer_id, now.expected_date, now.week))
    slipped.sort(key=lambda x: (-x[0], x[1]))
    return {"expected": expected, "still_open": still_open, "slipped": slipped[:5]}
