"""Daily reconciliation between the expected invoices and the finance list.

It reads the expected invoices and the finance list. It does not read the sender's own records, except to tag each missing invoice with the
named queue it sits in, if any. A missing invoice in no queue is a silent failure.

The expected invoices come from the builder, the same code that made the payloads. So a wrong builder (a wrong formula, a wrong VAT rate table) is
invisible here: finance and the expectation agree and both are wrong. Only the oracle tests, which are an independent calculation, catch that.
Reconciliation catches what happens after the build: an invoice changed, deleted, voided or duplicated in finance, or one that is not on the schedule.
"""
from collections import defaultdict, namedtuple
from datetime import date, timedelta

from .money import D

Finding = namedtuple("Finding", "kind key deal_id detail queue_state")

# fields compared exactly. Money has no tolerance: a cent is a finding.
MONEY = ("net", "vat", "gross", "vat_rate")
OTHER = ("legal_entity", "vat_id", "period_start", "period_end", "payment_terms_days")
COPIED = MONEY + OTHER + ("currency", "invoice_date")


def expected_from_invoices(invoices, ready_at):
    """Expected rows from built invoices. `ready_at` is when the deal passed the gate."""
    out = {}
    for i in invoices:
        row = {"deal_id": i["deal_id"], "period_no": i["period_no"], "customer_id": i["customer_id"], "ready_at": ready_at}
        for f in COPIED:
            if f in i:
                row[f] = i[f]
        out[i["idempotency_key"]] = row
    return out


def _same_money(a, b):
    return D(a) == D(b)


def _diffs(inv, e, fields, money):
    out = []
    for f in fields:
        if f in e and f in inv and (not _same_money(inv[f], e[f]) if money else str(inv[f]) != str(e[f])):
            out.append(f"{f} {inv[f]} (expected {e[f]})")
    return out


def reconcile(expected, finance_invoices, now, cfg, queue_state=None):
    """Findings, sorted by kind and key. `queue_state` maps a key to the named queue the sender holds it in.

    Kinds: missing (no active invoice for an expected one, a void or cancelled invoice counts as none), duplicate (more than one active invoice for
    a deal and period), amount_mismatch (net, vat, gross or vat_rate, exact), currency_mismatch, wrong_customer, field_mismatch (legal entity, VAT ID,
    period dates, payment terms, invoice date for a later period, due date), invoice_without_deal."""
    queue_state = queue_state or {}
    grace = timedelta(hours=cfg["reconciliation"]["grace_hours"])
    inactive = set(cfg["reconciliation"]["inactive_statuses"])
    by_slot, voided = defaultdict(list), defaultdict(list)
    for inv in finance_invoices:
        (voided if inv.get("status") in inactive else by_slot)[(inv["deal_id"], inv["period_no"])].append(inv)
    slot_of = {(e["deal_id"], e["period_no"]): k for k, e in expected.items()}
    out = []
    for key, e in sorted(expected.items()):
        slot = (e["deal_id"], e["period_no"])
        found = by_slot.get(slot, [])
        if not found:
            if now - e["ready_at"] >= grace:
                why = "only a void or cancelled invoice in finance" if voided.get(slot) else "no invoice in finance"
                out.append(Finding("missing", key, e["deal_id"], why, queue_state.get(key, "no_queue")))
            continue
        if len(found) > 1:
            out.append(Finding("duplicate", key, e["deal_id"], f"{len(found)} invoices: " + ", ".join(i["invoice_number"] for i in found), ""))
        for inv in found:
            n = inv["invoice_number"]
            if inv.get("currency", e.get("currency")) != e.get("currency", inv.get("currency")):
                out.append(Finding("currency_mismatch", key, e["deal_id"], f"{n}: {inv['currency']}, expected {e['currency']}", ""))
            else:
                m = _diffs(inv, e, MONEY, True)
                if m:
                    out.append(Finding("amount_mismatch", key, e["deal_id"], f"{n}: " + ", ".join(m), ""))
            if inv["customer_id"] != e["customer_id"]:
                out.append(Finding("wrong_customer", key, e["deal_id"], f"{n}: {inv['customer_id']}, expected {e['customer_id']}", ""))
            o = _diffs(inv, e, OTHER, False)
            if e.get("invoice_date") and inv.get("invoice_date") != e["invoice_date"]:
                o.append(f"invoice_date {inv.get('invoice_date')} (expected {e['invoice_date']})")
            if inv.get("invoice_date") and inv.get("due_date") and "payment_terms_days" in e:
                due = (date.fromisoformat(inv["invoice_date"]) + timedelta(days=int(e["payment_terms_days"]))).isoformat()
                if inv["due_date"] != due:
                    o.append(f"due_date {inv['due_date']} (expected {due})")
            if o:
                out.append(Finding("field_mismatch", key, e["deal_id"], f"{n}: " + ", ".join(o), ""))
    for slot, found in sorted(by_slot.items()):
        if slot not in slot_of:
            for inv in found:
                out.append(Finding("invoice_without_deal", f"{slot[0]}:{slot[1]}", slot[0], f"{inv['invoice_number']}: deal unknown, not closed won, or not ready", ""))
    return sorted(out, key=lambda f: (f.kind, f.key, f.detail))


def silent(findings):
    """Missing invoices that sit in no queue at all."""
    return [f for f in findings if f.kind == "missing" and f.queue_state == "no_queue"]
