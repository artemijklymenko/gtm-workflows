"""Daily reconciliation between CRM closed-won deals and finance invoices.

It reads the expected invoices (from the CRM side and the builder) and the finance list. It does not read the sender's own records,
except to tag each missing invoice with the named queue it sits in, if any. A missing invoice in no queue is a silent failure.
"""
from collections import defaultdict, namedtuple
from datetime import timedelta

from .money import D

Finding = namedtuple("Finding", "kind key deal_id detail queue_state")


def expected_from_invoices(invoices, ready_at):
    """Expected rows from built invoices. `ready_at` is when the deal passed the gate."""
    return {i["idempotency_key"]: {"deal_id": i["deal_id"], "period_no": i["period_no"], "customer_id": i["customer_id"],
                                   "net": i["net"], "gross": i["gross"], "ready_at": ready_at} for i in invoices}


def reconcile(expected, finance_invoices, now, cfg, queue_state=None):
    """Findings, sorted by kind and key. `queue_state` maps a key to the named queue the sender holds it in."""
    queue_state = queue_state or {}
    tol = D(str(cfg["reconciliation"]["amount_tolerance_eur"]))
    grace = timedelta(hours=cfg["reconciliation"]["grace_hours"])
    by_slot = defaultdict(list)
    for inv in finance_invoices:
        by_slot[(inv["deal_id"], inv["period_no"])].append(inv)
    slot_of = {(e["deal_id"], e["period_no"]): k for k, e in expected.items()}
    out = []
    for key, e in sorted(expected.items()):
        found = by_slot.get((e["deal_id"], e["period_no"]), [])
        if not found:
            if now - e["ready_at"] >= grace:
                out.append(Finding("missing", key, e["deal_id"], "no invoice in finance", queue_state.get(key, "no_queue")))
            continue
        if len(found) > 1:
            out.append(Finding("duplicate", key, e["deal_id"], f"{len(found)} invoices: " + ", ".join(i["invoice_number"] for i in found), ""))
        for inv in found:
            if abs(D(inv["net"]) - D(e["net"])) > tol or abs(D(inv["gross"]) - D(e["gross"])) > tol:
                out.append(Finding("amount_mismatch", key, e["deal_id"], f"{inv['invoice_number']}: net {inv['net']} gross {inv['gross']}, expected {e['net']} and {e['gross']}", ""))
            if inv["customer_id"] != e["customer_id"]:
                out.append(Finding("wrong_customer", key, e["deal_id"], f"{inv['invoice_number']}: {inv['customer_id']}, expected {e['customer_id']}", ""))
    for slot, found in sorted(by_slot.items()):
        if slot not in slot_of:
            for inv in found:
                out.append(Finding("invoice_without_deal", f"{slot[0]}:{slot[1]}", slot[0], f"{inv['invoice_number']}: deal unknown, not closed won, or not ready", ""))
    return sorted(out, key=lambda f: (f.kind, f.key, f.detail))


def silent(findings):
    """Missing invoices that sit in no queue at all."""
    return [f for f in findings if f.kind == "missing" and f.queue_state == "no_queue"]
