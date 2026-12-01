"""Injects finance-side errors into a finished run, to test reconciliation. Written by this build, so the test is of the build against itself.

Kinds: deleted (invoice removed), duplicate (a hand-made copy with another key), amount (net and gross changed), customer (another customer),
orphan (an invoice for a deal that does not exist). Targets are on different deals so each error has its own finding.
"""
import random

from .money import D, cents


def inject(res, cfg, seed):
    """Mutates res.finance. Returns the list of injected errors as dicts: kind, key, deal_id."""
    g = cfg["generator"]["finance_errors"]
    rnd = random.Random(f"{cfg['generator']['seed']}:finance-errors:{seed}")
    snap = res.finance.snapshot()
    pool = [i for i in snap if res.recs[i["deal_id"]].ready_at is not None]
    rnd.shuffle(pool)
    used, errors, out = set(), [], list(snap)
    customers = sorted({i["customer_id"] for i in snap})
    for kind in g["kinds"]:
        want = g["per_kind"]
        got = 0
        for inv in list(pool):
            if got >= want:
                break
            if kind == "orphan":
                out.append(dict(inv, invoice_id=f"FIN-O{len(errors):05d}", invoice_number=f"INV-O{len(errors):05d}", deal_id=f"D9{len(errors):04d}",
                                idempotency_key=f"manual-{len(errors)}", period_no=1))
                errors.append({"kind": kind, "key": f"D9{len(errors):04d}:1", "deal_id": f"D9{len(errors):04d}"})
                got += 1
                continue
            if inv["deal_id"] in used:
                continue
            used.add(inv["deal_id"])
            idx = next(i for i, x in enumerate(out) if x is not None and x["invoice_id"] == inv["invoice_id"])
            if kind == "deleted":
                out[idx] = None
            elif kind == "duplicate":
                out.append(dict(inv, invoice_id=f"FIN-D{len(errors):05d}", invoice_number=f"INV-D{len(errors):05d}", idempotency_key=f"manual-dup-{len(errors)}"))
            elif kind == "amount":
                new_net = cents(D(inv["net"]) + D("10.00"))
                out[idx] = dict(inv, net=str(new_net), gross=str(new_net + cents(new_net * D(inv["vat_rate"]) / 100)))
            elif kind == "customer":
                out[idx] = dict(inv, customer_id=next(c for c in customers if c != inv["customer_id"]))
            errors.append({"kind": kind, "key": inv["idempotency_key"], "deal_id": inv["deal_id"]})
            got += 1
    res.finance.replace_all([i for i in out if i is not None])
    return errors
