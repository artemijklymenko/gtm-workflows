"""Daily reconciliation between the shop (raw events), the pipeline (its tables) and the vendor (its API).

Six checks. The shop side is read straight from the stored events, not from the pipeline's order table, so a lost order shows up."""
import json

from .config import dt, hours, iso
from .vendor import VendorTimeout, VendorUnavailable

CHECKS = ["paid_not_submitted", "submitted_not_acknowledged", "shipped_more_than_ordered", "shipped_with_no_order", "stuck_in_state", "duplicate_jobs", "vendor_unreadable"]


def shop_view(store):
    """Orders the shop says are paid and live: {order_id: first payment time}."""
    paid, cancelled = {}, set()
    for e in store.q("SELECT order_id, type, received_at FROM events WHERE status IN ('applied','held','stale') ORDER BY received_at, event_id"):
        if e["type"] == "payment_captured":
            paid.setdefault(e["order_id"], e["received_at"])
        elif e["type"] == "order_cancelled":
            cancelled.add(e["order_id"])
    return {o: t for o, t in paid.items() if o not in cancelled}


def findings(cfg, store, vendor, now):
    """Returns a list of (check, ref, detail) true at `now`."""
    rc = cfg["reconcile"]
    out = []
    # 1 paid and not submitted: no line has reached the vendor, no person owns it, and it has waited too long
    orders = {r["order_id"]: r for r in store.q("SELECT * FROM orders")}
    for oid, t in sorted(shop_view(store).items()):
        o = orders.get(oid)
        age = hours(dt(t), now)
        if o is not None:
            # time spent held by a person does not count: measure from the later of payment and the last state change
            age = min(age, hours(dt(o["state_since"]), now))
        if age < rc["paid_not_submitted_hours"]:
            continue
        if o is None:
            out.append(("paid_not_submitted", oid, f"paid {age:.0f} hours ago, the pipeline has no such order"))
            continue
        if o["state"] in ("cancelled", "failed"):
            continue
        sent = store.one("SELECT COUNT(*) n FROM lines WHERE order_id=? AND status IN ('submitted','in_production','part_shipped','shipped')", (oid,))["n"]
        owned = store.one("SELECT COUNT(*) n FROM exceptions WHERE order_id=? AND status='open' AND blocking=1", (oid,))["n"]
        if not sent and not owned and o["state"] not in ("submitted", "in_production", "part_shipped", "shipped"):
            out.append(("paid_not_submitted", oid, f"paid {age:.0f} hours ago, state {o['state']}, nothing at the vendor, no open exception"))
    # 2 submitted and not acknowledged (pipeline side)
    for l in store.q("SELECT * FROM lines WHERE status IN ('batched','attempting')"):
        b = store.one("SELECT cut_at FROM batches WHERE batch_day=?", (l["batch_day"],))
        due = l["first_due_at"] or (b["cut_at"] if b else None)
        age = hours(dt(due), now) if due else 0
        if age >= rc["not_acknowledged_hours"]:
            out.append(("submitted_not_acknowledged", l["key"], f"{l['status']} for {age:.0f} hours since the cut-off"))
    # 5 stuck in state
    for o in store.q("SELECT * FROM orders"):
        lim = rc["stuck_hours"].get(o["state"])
        if lim and hours(dt(o["state_since"]), now) >= lim:
            out.append(("stuck_in_state", o["order_id"], f"{o['state']} for {hours(dt(o['state_since']), now):.0f} hours"))
    # vendor side
    try:
        jobs = vendor.list_jobs(now)
    except (VendorUnavailable, VendorTimeout):
        out.append(("vendor_unreadable", iso(now)[:10], "the vendor could not be read, vendor checks skipped"))
        return out
    keys = {r["key"]: r for r in store.q("SELECT * FROM lines")}
    per_key = {}
    for j in jobs:
        per_key.setdefault(j["key"], []).append(j)
        if j["shipped_qty"] > j["qty"]:
            out.append(("shipped_more_than_ordered", j["key"], f"vendor shipped {j['shipped_qty']} of {j['qty']} ordered"))
        if j["key"] not in keys:
            out.append(("shipped_with_no_order", j["key"], f"vendor job {j['job_id']} has no order here" + (" and has shipped" if j["shipped_qty"] else "")))
    for k, js in sorted(per_key.items()):
        if len([j for j in js if j["status"] != "cancelled"]) > 1:
            out.append(("duplicate_jobs", k, f"{len(js)} vendor jobs for one key"))
    for k, l in sorted(keys.items()):
        if l["status"] in ("submitted", "in_production", "part_shipped", "shipped") and k not in per_key:
            out.append(("submitted_not_acknowledged", k, "pipeline says submitted, the vendor has no job for the key"))
    return out


def run(cfg, store, vendor, now):
    day = iso(now)[:10]
    current = {}
    for c, ref, d in findings(cfg, store, vendor, now):
        current[(c, ref)] = d
    for (c, ref), d in sorted(current.items()):
        row = store.one("SELECT * FROM recon WHERE check_name=? AND ref=?", (c, ref))
        if row:
            store.x("UPDATE recon SET last_day=?, open=1, detail=? WHERE check_name=? AND ref=?", (day, d, c, ref))
        else:
            store.x("INSERT INTO recon(check_name,ref,detail,first_day,last_day,open) VALUES(?,?,?,?,?,1)", (c, ref, d, day, day))
    unreadable = any(c == "vendor_unreadable" for c, _ in current)
    for row in store.q("SELECT * FROM recon WHERE open=1"):
        if (row["check_name"], row["ref"]) not in current:
            # vendor-side findings cannot be judged on a day the vendor was unreadable
            if unreadable and row["check_name"] in ("shipped_more_than_ordered", "shipped_with_no_order", "duplicate_jobs"):
                continue
            store.x("UPDATE recon SET open=0 WHERE check_name=? AND ref=?", (row["check_name"], row["ref"]))
    store.commit()
    return current
