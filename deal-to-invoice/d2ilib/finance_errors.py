"""Injects finance-side errors into a finished run, to test reconciliation. Written by this build, so the test is of the build against itself.

Single kinds, each on its own invoice: deleted, duplicate (a hand-made copy with another key), amount (net, VAT and gross changed together),
customer, orphan (an invoice for a deal that does not exist), one_cent (net and gross up by 0.01), currency, vat_rate (rate changed, amounts
untouched), vat_amount (VAT changed, net and gross untouched), entity, vat_id, period_dates, due_date, void (status set to void).
Overlapping cases, which share a deal: two_on_one_deal (an amount error on one invoice and a customer error on another invoice of the same deal)
and plus_minus (+10.00 on one invoice and -10.00 on another of the same deal, so the deal total does not move).
Each injected error says which finding kind reconciliation must give, and for which key.
"""
import random
from datetime import date, timedelta

from .money import D, cents

FINDING = {"deleted": "missing", "void": "missing", "duplicate": "duplicate", "amount": "amount_mismatch", "one_cent": "amount_mismatch",
           "vat_rate": "amount_mismatch", "vat_amount": "amount_mismatch", "customer": "wrong_customer", "orphan": "invoice_without_deal",
           "currency": "currency_mismatch", "entity": "field_mismatch", "vat_id": "field_mismatch", "period_dates": "field_mismatch", "due_date": "field_mismatch", "plus": "amount_mismatch", "minus": "amount_mismatch"}


def _consistent(inv, delta):
    net = cents(D(inv["net"]) + D(delta))
    vat = cents(net * D(inv["vat_rate"]) / 100)
    return dict(inv, net=str(net), vat=str(vat), gross=str(net + vat))


def _changed(kind, inv, customers):
    if kind == "amount":
        return _consistent(inv, "10.00")
    if kind == "one_cent":
        return dict(inv, net=str(cents(D(inv["net"]) + D("0.01"))), gross=str(cents(D(inv["gross"]) + D("0.01"))))
    if kind == "customer":
        return dict(inv, customer_id=next(c for c in customers if c != inv["customer_id"]))
    if kind == "currency":
        return dict(inv, currency="USD")
    if kind == "vat_rate":
        return dict(inv, vat_rate=str(D(inv["vat_rate"]) + 1))
    if kind == "vat_amount":
        return dict(inv, vat=str(cents(D(inv["vat"]) + D("1.00"))))
    if kind == "entity":
        return dict(inv, legal_entity=inv["legal_entity"] + " Holdings")
    if kind == "vat_id":
        return dict(inv, vat_id=inv["vat_id"] + "X")
    if kind == "period_dates":
        return dict(inv, period_start=(date.fromisoformat(inv["period_start"]) + timedelta(days=1)).isoformat())
    if kind == "due_date":
        return dict(inv, due_date=(date.fromisoformat(inv["due_date"]) + timedelta(days=1)).isoformat())
    if kind == "void":
        return dict(inv, status="void")
    raise ValueError(kind)


def inject(res, cfg, seed):
    """Mutates res.finance. Returns the injected errors as dicts: kind, key, deal_id, finding (the finding kind reconciliation must give)."""
    g = cfg["generator"]["finance_errors"]
    rnd = random.Random(f"{cfg['generator']['seed']}:finance-errors:{seed}")
    snap = res.finance.snapshot()
    pool = [i for i in snap if res.recs[i["deal_id"]].ready_at is not None]
    rnd.shuffle(pool)
    used, errors, out = set(), [], list(snap)
    customers = sorted({i["customer_id"] for i in snap})

    def at(inv):
        return next(i for i, x in enumerate(out) if x is not None and x["invoice_id"] == inv["invoice_id"])

    def note(kind, inv):
        errors.append({"kind": kind, "key": inv["idempotency_key"], "deal_id": inv["deal_id"], "finding": FINDING[kind.split(":")[-1]]})

    for kind in g["kinds"]:
        got = 0
        for inv in list(pool):
            if got >= g["per_kind"]:
                break
            if kind == "orphan":
                n = len(errors)
                out.append(dict(inv, invoice_id=f"FIN-O{n:05d}", invoice_number=f"INV-O{n:05d}", deal_id=f"D9{n:04d}", idempotency_key=f"manual-{n}", period_no=1))
                errors.append({"kind": kind, "key": f"D9{n:04d}:1", "deal_id": f"D9{n:04d}", "finding": FINDING[kind]})
                got += 1
                continue
            if inv["invoice_id"] in used:
                continue
            used.add(inv["invoice_id"])
            idx = at(inv)
            if kind == "deleted":
                out[idx] = None
            elif kind == "duplicate":
                out.append(dict(inv, invoice_id=f"FIN-D{len(errors):05d}", invoice_number=f"INV-D{len(errors):05d}", idempotency_key=f"manual-dup-{len(errors)}"))
            else:
                out[idx] = _changed(kind, inv, customers)
            note(kind, inv)
            got += 1
    # overlapping cases: two unused invoices of one deal
    by_deal = {}
    for inv in pool:
        if inv["invoice_id"] not in used:
            by_deal.setdefault(inv["deal_id"], []).append(inv)
    pairs = [sorted(v, key=lambda i: i["period_no"])[:2] for v in by_deal.values() if len(v) >= 2]
    for kind in g.get("overlapping", []):
        for a, b in pairs[:g["per_kind"]]:
            if kind == "two_on_one_deal":
                out[at(a)], out[at(b)] = _consistent(a, "10.00"), _changed("customer", b, customers)
                note("two_on_one_deal:amount", a)
                note("two_on_one_deal:customer", b)
            else:
                out[at(a)], out[at(b)] = _consistent(a, "10.00"), _consistent(b, "-10.00")
                note("plus_minus:plus", a)
                note("plus_minus:minus", b)
        pairs = pairs[g["per_kind"]:]
    res.finance.replace_all([i for i in out if i is not None])
    return errors
