"""Small builders for tests: a pipeline over temporary files, events, and a short simulation."""
import json
from datetime import datetime, timedelta

from fulfil import sim
from fulfil.config import FMT, iso, load_config
from fulfil.pipeline import Pipeline
from fulfil.store import Store
from fulfil.vendor import Vendor

EMPTY_PLAN = {"unreachable": [], "file_truncated_days": [], "lost_response_days": [], "partial": {}, "overship": [], "dup_tracking": [], "dup_update_orders": [], "ghost_jobs": [], "unreadable_photo_refs": []}
T0 = datetime(2026, 9, 1, 9, 0, 0)


def cfg():
    return load_config()


def make(tmp_path, mode="honours_keys", plan=None, stock=None, resolutions=None, crash=None, name="w", accounts=None):
    c = cfg()
    work = tmp_path / name
    work.mkdir(parents=True, exist_ok=True)
    inputs = {"resolutions": resolutions or {}, "stock_levels": stock or {"TERM-W1": [("2026-01-01", 1000)], "TERM-W1-POE": [("2026-01-01", 1000)]},
              "accounts": accounts if accounts is not None else {"A0001": {"name": "Test Account"}}, "vendor_plan": plan or EMPTY_PLAN}
    vendor = Vendor(work / "vendor.db", plan or EMPTY_PLAN, c, mode, 1)
    store = Store(work / "state.db")
    pipe = Pipeline(c, store, vendor, inputs, work / "out", crash)
    return pipe, store, vendor


def reopen(pipe, tmp_path, crash=None, name="w"):
    """What a restart is: new connections to the same files, new objects, nothing in memory."""
    c = pipe.cfg
    work = tmp_path / name
    pipe.s.close()
    plan = pipe.vendor.plan
    mode = pipe.vendor.mode
    pipe.vendor.close()
    vendor = Vendor(work / "vendor.db", plan, c, mode, 1)
    store = Store(work / "state.db")
    return Pipeline(c, store, vendor, pipe.inp, work / "out", crash)


def people(n, start=1):
    return [{"name": f"Person Number{i}", "role_line": "Technician", "staff_no": f"{i:05d}", "photo_ref": f"ph/0001/{i:04d}.jpg"} for i in range(start, start + n)]


def payload(qty=3, terminals=0, country="Germany", account="A0001", total=None, extra=None):
    lines = [{"line_no": 1, "sku": "BADGE-STD", "qty": qty, "personalisation": people(qty)}]
    if terminals:
        lines.append({"line_no": 2, "sku": "TERM-W1", "qty": terminals})
    t = round(qty * 8.90 + terminals * 349.0, 2) if total is None else total
    p = {"customer_ref": account, "ship_to": {"company": "Test Account", "line1": "Depot Lane 1", "city": "Hamburg", "postcode": "20095", "country": country}, "lines": lines, "total_eur": t, "customs": None, "rev": 1}
    if extra:
        p.update(extra)
    return p


_n = [0]


def ev(order_id, typ, at, body, recv=None, event_id=None):
    _n[0] += 1
    return json.dumps({"event_id": event_id or f"E{_n[0]:06d}", "order_id": order_id, "type": typ, "occurred_at": iso(at), "received_at": iso(recv or at), "payload": body}, sort_keys=True)


def paid(order_id, at, amount, pid=None, recv=None):
    return ev(order_id, "payment_captured", at, {"payment_id": pid or f"P-{order_id}", "amount_eur": amount}, recv)


def clean_order(order_id, at=T0, **kw):
    p = payload(**kw)
    return [ev(order_id, "order_created", at, p), paid(order_id, at + timedelta(minutes=5), p["total_eur"])], p


def drive(pipe, events, start=T0, until=None, days=4):
    until = until or (start + timedelta(days=days))
    return sim.run(pipe.cfg, None, pipe.out, pipe=pipe, events=events, start=start, until=until)
