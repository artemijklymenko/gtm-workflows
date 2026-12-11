"""The pipeline: intake, order state, validation, queueing, vendor batches, tracking, notifications and exceptions.

All state is in SQLite (store.py). One method, `tick(now)`, does the work that is due at that simulated time."""
import copy
import csv
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from .config import FMT, dt, hours, iso
from .printspec import COLUMNS, build_payload, line_key, payload_hash, rows_for
from .states import StateMachine
from .validate import Failure, apply_fixes, validate
from .vendor import VendorTimeout, VendorUnavailable

# Codes that validate() produces. Only these clear themselves when the condition goes away.
VALIDATION_CODES = {"ADDR_POSTCODE_MISSING", "ADDR_POSTCODE_FORMAT", "COUNTRY_NOT_SHIPPED", "NAME_TOO_LONG", "PHOTO_REF_MISSING", "PERSONALISATION_COUNT", "OUT_OF_STOCK", "CUSTOMS_MISSING",
                    "QTY_OUT_OF_RANGE", "STAFF_NO_FORMAT", "DUPLICATE_STAFF_NO", "PAYMENT_AMOUNT_MISMATCH", "DOUBLE_PAYMENT", "ACCOUNT_NOT_FOUND", "VALIDATION_ERROR"}
CRASH_POINTS = ["after_cut", "after_file", "after_mark", "after_call", "after_record"]
ACTIVE_LINE = ("pending", "batched", "attempting", "holding", "submitted", "in_production", "part_shipped", "shipped")
WITH_VENDOR = ("batched", "attempting", "submitted", "in_production", "part_shipped", "shipped")


class SimulatedCrash(Exception):
    pass


def set_path(doc, path, value):
    parts = path.split(".")
    node = doc
    for p in parts[:-1]:
        node = node[int(p)] if isinstance(node, list) else node[p]
    last = parts[-1]
    if isinstance(node, list):
        node[int(last)] = value
    else:
        node[last] = value


class Pipeline:
    def __init__(self, cfg, store, vendor, inputs, out_dir, crash_hook=None):
        self.cfg, self.s, self.vendor, self.inp = cfg, store, vendor, inputs
        self.out = Path(out_dir)
        self.sm = StateMachine(cfg)
        self.crash_hook = crash_hook
        self.now = None

    # ------------------------------------------------------------ small helpers
    def crash(self, point):
        if self.crash_hook:
            self.crash_hook(point)

    def _call(self, op, ok, detail=""):
        self.s.x("INSERT INTO calls(at,op,ok,detail) VALUES(?,?,?,?)", (iso(self.now), op, 1 if ok else 0, detail))

    def _order(self, oid):
        return self.s.one("SELECT * FROM orders WHERE order_id=?", (oid,))

    def _doc(self, o):
        return json.loads(o["doc"])

    def _save_doc(self, oid, doc, rev=None):
        if rev is None:
            self.s.x("UPDATE orders SET doc=? WHERE order_id=?", (json.dumps(doc, sort_keys=True), oid))
        else:
            self.s.x("UPDATE orders SET doc=?, rev=? WHERE order_id=?", (json.dumps(doc, sort_keys=True), rev, oid))

    def _move(self, oid, to, reason=""):
        o = self._order(oid)
        frm = o["state"]
        if frm == to:
            return True
        if not self.sm.can(frm, to):
            self.s.x("INSERT INTO refused(order_id,from_state,to_state,at) VALUES(?,?,?,?)", (oid, frm, to, iso(self.now)))
            return False
        self.s.x("UPDATE orders SET state=?, state_since=? WHERE order_id=?", (to, iso(self.now), oid))
        self.s.x("INSERT INTO transitions(order_id,from_state,to_state,at,reason) VALUES(?,?,?,?,?)", (oid, frm, to, iso(self.now), reason))
        return True

    def _notify(self, oid, kind, qualifier="", detail=""):
        o = self._order(oid)
        key = f"{oid}|{kind}|{qualifier}"
        self.s.x("INSERT OR IGNORE INTO notifications(dedupe_key,order_id,account_id,kind,at,detail) VALUES(?,?,?,?,?,?)", (key, oid, o["account_id"] or "", kind, iso(self.now), detail))

    def _summary(self, doc):
        """One line for the queue row. Must never raise: it runs while a malformed order is being reported."""
        parts = []
        lines = doc.get("lines") if isinstance(doc, dict) else None
        for l in lines if isinstance(lines, list) else []:
            if isinstance(l, dict):
                parts.append(f"{l.get('qty')} x {l.get('sku')}")
        ship = doc.get("ship_to") if isinstance(doc, dict) else None
        ship = ship if isinstance(ship, dict) else {}
        return "; ".join(parts) + f" to {ship.get('city', '?')}, {ship.get('country', '?')}"

    def _open_exc(self, oid, code, subject, params, detail=""):
        row = self.s.one("SELECT * FROM exceptions WHERE order_id=? AND code=? AND subject=?", (oid, code, subject))
        if row and not (row["status"] == "resolved" and (row["resolution"] or "").startswith("condition cleared")):
            return False
        rule = self.cfg["validation"]["rules"][code]
        try:
            fix = rule["fix"].format(**params)
        except (KeyError, IndexError, ValueError):
            fix = rule["fix"]
        o = self._order(oid)
        ctx = ""
        if o:
            acc = self.inp["accounts"].get(o["account_id"] or "")
            ctx = f"{(acc or {}).get('name') or 'guest buyer'} | " + self._summary(self._doc(o))
        if row:
            self.s.x("UPDATE exceptions SET status='open', resolved_at=NULL, resolution=NULL, detail=?, suggested_fix=? WHERE id=?", (f"{detail} | {ctx}", fix, row["id"]))
            return True
        self.s.x("INSERT INTO exceptions(order_id,code,subject,owner,blocking,opened_at,detail,suggested_fix,status) VALUES(?,?,?,?,?,?,?,?,?)",
                 (oid, code, subject, rule["owner"], 1 if rule["blocking"] else 0, iso(self.now), f"{detail} | {ctx}", fix, "open"))
        if rule["owner"] == "customer" and rule["blocking"]:
            self._notify(oid, "info_needed", f"{code}|{subject}", f"{code}: {detail}")
        return True

    def _close_exc(self, oid, code, subject, how):
        self.s.x("UPDATE exceptions SET status='resolved', resolved_at=?, resolution=? WHERE order_id=? AND code=? AND subject=? AND status='open'", (iso(self.now), how, oid, code, subject))

    def _open_blocking(self, oid):
        return self.s.one("SELECT COUNT(*) n FROM exceptions WHERE order_id=? AND status='open' AND blocking=1", (oid,))["n"]

    # ------------------------------------------------------------ intake
    def ingest(self, raw, now):
        """One raw line from the shop feed. Never raises on bad data."""
        self.now = now
        try:
            ev = json.loads(raw)
            if not isinstance(ev, dict):
                raise ValueError("not an object")
            for f in ("event_id", "order_id", "type", "occurred_at", "received_at", "payload"):
                if f not in ev:
                    raise ValueError(f"missing {f}")
            if not isinstance(ev["event_id"], str) or not ev["event_id"] or not isinstance(ev["order_id"], str) or not ev["order_id"]:
                raise ValueError("event_id and order_id must be non-empty text")
            if ev["type"] not in self.cfg["intake"]["event_types"]:
                raise ValueError(f"unknown type {ev['type']!r}")
            if not isinstance(ev["payload"], dict):
                raise ValueError("payload is not an object")
            dt(ev["occurred_at"]), dt(ev["received_at"])
        except (ValueError, TypeError) as e:
            self.s.x("INSERT INTO quarantine(at,raw,reason) VALUES(?,?,?)", (iso(now), str(raw)[:300], str(e)))
            self.s.commit()
            return "quarantined"
        if self.s.one("SELECT 1 FROM events WHERE event_id=?", (ev["event_id"],)):
            self.s.x("INSERT INTO dup_events(event_id,received_at) VALUES(?,?)", (ev["event_id"], iso(now)))
            self.s.commit()
            return "duplicate"
        seq = self.s.one("SELECT COALESCE(MAX(seq),0)+1 n FROM events")["n"]
        self.s.x("INSERT INTO events(event_id,order_id,type,occurred_at,received_at,payload,status,seq) VALUES(?,?,?,?,?,?,?,?)",
                 (ev["event_id"], ev["order_id"], ev["type"], ev["occurred_at"], ev["received_at"], json.dumps(ev["payload"], sort_keys=True), "new", seq))
        try:
            self._process_event(ev["event_id"])
        except Exception as e:  # one bad event must not stop the feed
            self.s.x("UPDATE events SET status='error' WHERE event_id=?", (ev["event_id"],))
            self.s.x("INSERT INTO quarantine(at,raw,reason) VALUES(?,?,?)", (iso(now), ev["event_id"], f"processing error: {type(e).__name__}: {e}"))
        self.s.commit()
        return "ok"

    def _process_event(self, event_id):
        e = self.s.one("SELECT * FROM events WHERE event_id=?", (event_id,))
        oid, typ, payload = e["order_id"], e["type"], json.loads(e["payload"])
        order = self._order(oid)
        if typ == "order_created":
            if order:
                self.s.x("UPDATE events SET status='ignored' WHERE event_id=?", (event_id,))
                return
            self.s.x("INSERT INTO orders(order_id,state,state_since,account_id,created_at,rev,doc,payments) VALUES(?,?,?,?,?,?,?,?)",
                     (oid, "received", iso(self.now), payload.get("customer_ref"), e["occurred_at"], int(payload.get("rev") or 1), json.dumps(payload, sort_keys=True), "[]"))
            self.s.x("INSERT INTO transitions(order_id,from_state,to_state,at,reason) VALUES(?,?,?,?,?)", (oid, "-", "received", iso(self.now), "order_created"))
            self._move(oid, "awaiting_payment", "waiting for payment")
            self.s.x("UPDATE events SET status='applied' WHERE event_id=?", (event_id,))
            held = self.s.q("SELECT event_id FROM events WHERE order_id=? AND status='held' ORDER BY occurred_at, event_id", (oid,))
            for h in held:
                self._process_event(h["event_id"])
            return
        if not order:
            self.s.x("UPDATE events SET status='held' WHERE event_id=?", (event_id,))
            return
        self.s.x("UPDATE events SET status='applied' WHERE event_id=?", (event_id,))
        if typ == "payment_captured":
            self._on_payment(oid, payload)
        elif typ == "order_edited":
            self._on_edit(oid, payload, event_id)
        elif typ == "order_cancelled":
            self._on_cancel(oid)

    def _on_payment(self, oid, p):
        o = self._order(oid)
        pays = json.loads(o["payments"])
        if any(x["payment_id"] == p.get("payment_id") for x in pays):
            return
        try:
            amt = float(p["amount_eur"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("payment without a numeric amount")
        pays.append({"payment_id": str(p.get("payment_id")), "amount_eur": amt, "at": iso(self.now)})
        self.s.x("UPDATE orders SET payments=?, paid_at=COALESCE(paid_at, ?) WHERE order_id=?", (json.dumps(pays), iso(self.now), oid))
        self._close_exc(oid, "PAYMENT_NOT_CAPTURED", "payment", "condition cleared: payment arrived")
        if o["state"] in ("awaiting_payment", "held", "validated", "queued"):
            self._after_change(oid)
        else:
            for f in validate(self._doc(o), self.cfg, pays, None, None, True):
                if f.code == "DOUBLE_PAYMENT":
                    self._open_exc(oid, f.code, f.subject, f.params, f.detail)

    def _on_edit(self, oid, p, event_id):
        o = self._order(oid)
        rev = p.get("rev")
        if not isinstance(rev, int) or rev <= o["rev"]:
            self.s.x("UPDATE events SET status='stale' WHERE event_id=?", (event_id,))
            self.s.x("INSERT INTO stale_edits(order_id,event_id,at) VALUES(?,?,?)", (oid, event_id, iso(self.now)))
            return
        if o["state"] in ("cancelled", "failed"):
            return
        doc = self._doc(o)
        with_vendor = self.s.one("SELECT COUNT(*) n FROM lines WHERE order_id=? AND status IN ('batched','attempting','submitted','in_production','part_shipped','shipped')", (oid,))["n"]
        try:
            for path, val in sorted((p.get("changes") or {}).items()):
                set_path(doc, path, val)
        except (KeyError, IndexError, ValueError, TypeError):
            self.s.x("UPDATE events SET status='error' WHERE event_id=?", (event_id,))
            self.s.x("INSERT INTO quarantine(at,raw,reason) VALUES(?,?,?)", (iso(self.now), event_id, "edit names a field that does not exist"))
            return
        self._save_doc(oid, doc, rev)
        if with_vendor or o["state"] == "shipped":
            self._open_exc(oid, "EDIT_AFTER_SUBMISSION", f"rev{rev}", {}, f"edit rev {rev} arrived with {with_vendor} line(s) at the vendor")
            return
        self._after_change(oid)

    def _on_cancel(self, oid):
        o = self._order(oid)
        if o["state"] == "shipped":
            self._open_exc(oid, "CANCEL_TOO_LATE", "cancel", {"why": "already shipped"}, "buyer asked to cancel after the parcel shipped")
            return
        if o["state"] in ("cancelled", "failed"):
            return
        n_vendor = self.s.one("SELECT COUNT(*) n FROM lines WHERE order_id=? AND status IN ('batched','attempting','submitted','in_production','part_shipped','shipped')", (oid,))["n"]
        if n_vendor:
            self.s.x("INSERT OR IGNORE INTO cancel_requests(order_id,requested_at,status,next_at) VALUES(?,?,?,?)", (oid, iso(self.now), "pending", iso(self.now)))
            return
        self._cancel_order(oid, "cancelled by buyer before the vendor had it")

    def _cancel_order(self, oid, why):
        if not self._move(oid, "cancelled", why):
            return
        self.s.x("UPDATE lines SET status='cancelled' WHERE order_id=? AND status IN ('pending','holding')", (oid,))
        self.s.x("UPDATE reservations SET active=0 WHERE order_id=?", (oid,))
        self.s.x("UPDATE exceptions SET status='resolved', resolved_at=?, resolution=? WHERE order_id=? AND status='open'", (iso(self.now), "order cancelled", oid))
        self._notify(oid, "cancelled", "", why)

    def _fail_order(self, oid, why):
        """An order nobody can fulfil. Not the same as a cancel: the buyer did not ask for it."""
        if not self._move(oid, "failed", why):
            return
        self.s.x("UPDATE lines SET status='cancelled' WHERE order_id=? AND status IN ('pending','holding')", (oid,))
        self.s.x("UPDATE reservations SET active=0 WHERE order_id=?", (oid,))
        self.s.x("UPDATE exceptions SET status='resolved', resolved_at=?, resolution=? WHERE order_id=? AND status='open'", (iso(self.now), "order failed: " + why, oid))
        self._notify(oid, "order_failed", "", why)

    # ------------------------------------------------------------ validation and queueing
    def _stock_available(self, sku, oid):
        levels = self.inp["stock_levels"].get(sku)
        if not levels:
            return 0
        today = self.now.strftime("%Y-%m-%d")
        period = [l for l in levels if l[0] <= today]
        if not period:
            return 0
        start, on_hand = period[-1]
        used = self.s.one("SELECT COALESCE(SUM(qty),0) n FROM reservations WHERE sku=? AND active=1 AND order_id!=? AND at>=?", (sku, oid, start))["n"]
        return on_hand - used

    def _after_change(self, oid):
        """Run validation for an order that is paid and not yet with the vendor."""
        o = self._order(oid)
        if o["state"] in ("awaiting_payment", "held", "validated", "queued") and json.loads(o["payments"]):
            try:
                self._validate_and_queue(oid)
            except Exception as e:  # one bad order must not stop the others
                self._open_exc(oid, "VALIDATION_ERROR", "order", {"why": f"{type(e).__name__}: {e}"}, f"{type(e).__name__}: {e}")
                self._move(oid, "held", "validation error") or self._move(oid, "validated", "validation error") and self._move(oid, "held", "validation error")
                self.s.x("UPDATE orders SET ever_held=1 WHERE order_id=?", (oid,))
        elif o["state"] == "awaiting_payment":
            pass

    def _validate_and_queue(self, oid):
        o = self._order(oid)
        doc = self._doc(o)
        new, fixes = apply_fixes(doc, self.cfg)
        for f in fixes:
            dup = self.s.one("SELECT 1 FROM fixes WHERE order_id=? AND rule=? AND field=? AND before=? AND applied=?", (oid, f["rule"], f["field"], f["before"], f["applied"]))
            if not dup:
                self.s.x("INSERT INTO fixes(order_id,rule,field,before,after,at,applied) VALUES(?,?,?,?,?,?,?)", (oid, f["rule"], f["field"], f["before"], f["after"], iso(self.now), f["applied"]))
                if f["applied"]:
                    self.s.x("UPDATE orders SET autofixed=1 WHERE order_id=?", (oid,))
        if new != doc:
            self._save_doc(oid, new)
            doc = new
        pays = json.loads(o["payments"])
        fails = validate(doc, self.cfg, pays, lambda sku: self._stock_available(sku, oid), self.inp["accounts"], bool(o["stock_override"]))
        have = {(f.code, f.subject) for f in fails}
        for f in fails:
            self._open_exc(oid, f.code, f.subject, f.params, f.detail)
        for r in self.s.q("SELECT code, subject FROM exceptions WHERE order_id=? AND status='open'", (oid,)):
            if r["code"] in VALIDATION_CODES and (r["code"], r["subject"]) not in have:
                self._close_exc(oid, r["code"], r["subject"], "condition cleared: the data now passes")
        blocking = self._open_blocking(oid)
        o = self._order(oid)
        if blocking:
            self.s.x("UPDATE orders SET ever_held=1 WHERE order_id=?", (oid,))
            if o["state"] == "queued":
                self._supersede_pending(oid)
            if o["state"] in ("awaiting_payment", "validated", "queued"):
                self._move(oid, "held", "blocking exception open")
            return
        if o["state"] in ("awaiting_payment", "held"):
            self._move(oid, "validated", "validation passed")
        o = self._order(oid)
        if o["state"] == "validated" or o["state"] == "queued":
            self._enqueue(oid, doc, o)

    def _supersede_pending(self, oid):
        self.s.x("UPDATE lines SET status='superseded' WHERE order_id=? AND status='pending'", (oid,))
        self.s.x("UPDATE reservations SET active=0 WHERE order_id=?", (oid,))

    def _enqueue(self, oid, doc, o):
        """Create vendor lines from the validated order. A line whose print data is unchanged keeps its key."""
        built = []
        for line in doc["lines"]:
            existing = self.s.q("SELECT * FROM lines WHERE order_id=? AND line_no=? AND status!='superseded' AND status!='cancelled' ORDER BY rev DESC", (oid, line["line_no"]))
            maxrev = self.s.one("SELECT COALESCE(MAX(rev),0) n FROM lines WHERE order_id=? AND line_no=?", (oid, line["line_no"]))["n"]
            probe = build_payload(oid, doc, line, maxrev or 1, self.cfg)
            same = [e for e in existing if e["payload_hash"] == payload_hash(probe | {"key": e["key"]})]
            if same:
                built.append(None)
                continue
            for e in existing:
                if e["status"] in ("pending", "holding"):
                    self.s.x("UPDATE lines SET status='superseded' WHERE key=?", (e["key"],))
            rev = maxrev + 1
            payload = build_payload(oid, doc, line, rev, self.cfg)
            built.append(payload)
        for payload in built:
            if payload is None:
                continue
            self.s.x("INSERT INTO lines(key,order_id,line_no,rev,sku,qty,kind,payload,payload_hash,status,queued_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                     (payload["key"], oid, payload["line_no"], int(payload["key"].rsplit("r", 1)[1]), payload["sku"], payload["qty"], payload["kind"], json.dumps(payload, sort_keys=True), payload_hash(payload), "pending", iso(self.now)))
        self.s.x("UPDATE reservations SET active=0 WHERE order_id=?", (oid,))
        for line in doc["lines"]:
            if self.cfg["catalogue"][line["sku"]]["kind"] == "terminal":
                self.s.x("INSERT INTO reservations(order_id,sku,qty,at,active) VALUES(?,?,?,?,1)", (oid, line["sku"], line["qty"], iso(self.now)))
        o = self._order(oid)
        if o["state"] == "validated":
            self._move(oid, "queued", "lines queued for the vendor")
            self._notify(oid, "order_confirmed", "", self._summary(doc))

    # ------------------------------------------------------------ people (simulated)
    def _apply_resolutions(self):
        rows = self.s.q("SELECT * FROM exceptions WHERE status='open'")
        for e in rows:
            r = self.inp["resolutions"].get((e["order_id"], e["code"]))
            if not r or r["action"] == "silent":
                continue
            k = f"res:{e['order_id']}:{e['code']}:{e['subject']}"
            if self.s.get_meta(k):
                continue
            if hours(dt(e["opened_at"]), self.now) < r["delay_hours"]:
                continue
            self.s.set_meta(k, iso(self.now))
            oid = e["order_id"]
            act = r["action"]
            try:
                if act == "patch":
                    o = self._order(oid)
                    doc = self._doc(o)
                    for path, val in sorted(r["patch"].items()):
                        set_path(doc, path, val)
                    self._save_doc(oid, doc, o["rev"] + 1)
                    if e["code"] == "VENDOR_REJECTED_LINE":
                        self._close_exc(oid, e["code"], e["subject"], "fixed by " + e["owner"])
                        self._release_after_fix(oid, e["subject"])
                    else:
                        self._after_change(oid)
                elif act == "cancel":
                    self._cancel_order(oid, "cancelled by " + e["owner"] + " after an exception")
                elif act == "fail":
                    self._fail_order(oid, "cannot be fulfilled, closed by " + e["owner"])
                elif act == "acknowledge":
                    self._close_exc(oid, e["code"], e["subject"], "acknowledged by " + e["owner"])
                    if e["code"] == "ACCOUNT_NOT_FOUND":
                        pass
                elif act == "stock_override":
                    self.s.x("UPDATE orders SET stock_override=1 WHERE order_id=?", (oid,))
                    self._after_change(oid)
                elif act == "add_payment":
                    o = self._order(oid)
                    pays = json.loads(o["payments"])
                    pays.append({"payment_id": r["payment"]["payment_id"], "amount_eur": float(r["payment"]["amount_eur"]), "at": iso(self.now)})
                    self.s.x("UPDATE orders SET payments=? WHERE order_id=?", (json.dumps(pays), oid))
                    self._after_change(oid)
            except (KeyError, IndexError, ValueError, TypeError) as ex:
                self.s.x("INSERT INTO quarantine(at,raw,reason) VALUES(?,?,?)", (iso(self.now), k, f"resolution could not be applied: {ex}"))

    def _release_after_fix(self, oid, subject):
        """A vendor-rejected line was fixed by a person. Re-queue it with a new revision if its data changed."""
        o = self._order(oid)
        if o["state"] == "held":
            self._move(oid, "validated", "line fixed")
        try:
            o = self._order(oid)
            doc = self._doc(o)
            new, _ = apply_fixes(doc, self.cfg)
            self._save_doc(oid, new)
            if not any(f.code for f in validate(new, self.cfg, json.loads(o["payments"]), lambda sku: self._stock_available(sku, oid), None, True) if f.code in self.cfg["validation"]["rules"] and self.cfg["validation"]["rules"][f.code]["blocking"]):
                held = self.s.q("SELECT * FROM lines WHERE order_id=? AND status='holding'", (oid,))
                for h in held:
                    self.s.x("UPDATE lines SET status='superseded' WHERE key=?", (h["key"],))
                self._enqueue(oid, new, self._order(oid))
                o = self._order(oid)
                if o["state"] == "validated":
                    self._move(oid, "queued", "line released")
        except Exception as e:
            self._open_exc(oid, "VALIDATION_ERROR", "order", {"why": str(e)}, str(e))
            self._move(oid, "held", "release failed")

    # ------------------------------------------------------------ sweeps
    def _sweeps(self):
        v = self.cfg["validation"]
        for o in self.s.q("SELECT * FROM orders WHERE state='awaiting_payment'"):
            if not json.loads(o["payments"]) and hours(dt(o["created_at"]), self.now) >= v["payment_wait_hours"]:
                self._open_exc(o["order_id"], "PAYMENT_NOT_CAPTURED", "payment", {"hours": v["payment_wait_hours"]}, f"no capture {v['payment_wait_hours']} hours after {o['created_at']}")
        for e in self.s.q("SELECT * FROM events WHERE status='held'"):
            if hours(dt(e["received_at"]), self.now) >= self.cfg["intake"]["orphan_hold_hours"]:
                self._open_exc(e["order_id"], "ORPHAN_EVENT", e["event_id"], {"kind": e["type"], "order_id": e["order_id"]}, f"{e['type']} held since {e['received_at']}")

    # ------------------------------------------------------------ batches
    def _cutoff(self, day):
        h, m = self.cfg["sim"]["cutoff"].split(":")
        return datetime(day.year, day.month, day.day, int(h), int(m))

    def _cut_batch_if_due(self):
        day = self.now.date()
        cut = self._cutoff(day)
        if self.now < cut:
            return
        d = day.isoformat()
        if self.s.one("SELECT 1 FROM batches WHERE batch_day=?", (d,)):
            return
        max_r = self.cfg["batching"]["max_redrives"]
        for l in self.s.q("SELECT * FROM lines WHERE status='holding' AND hold_reason='vendor_unreachable'"):
            if l["redrives"] < max_r:
                self.s.x("UPDATE lines SET status='pending', redrives=redrives+1, attempts=0 WHERE key=?", (l["key"],))
                self.s.x("INSERT INTO holding_log(key,at,reason,event) VALUES(?,?,?,?)", (l["key"], iso(self.now), l["hold_reason"], "redriven"))
            else:
                self._open_exc(l["order_id"], "VENDOR_SUBMIT_FAILED", l["key"], {"key": l["key"], "attempts": l["attempts"] + l["redrives"] * 6}, f"holding since redrives ran out")
                self._to_held(l["order_id"])
        lines = self.s.q("SELECT * FROM lines WHERE status='pending' ORDER BY key")
        self.s.x("UPDATE lines SET status='batched', batch_day=?, next_at=?, first_due_at=COALESCE(first_due_at, ?) WHERE status='pending'", (d, iso(self.now), iso(self.now)))
        self.s.x("INSERT INTO batches(batch_day,cut_at,file_hash,n_lines) VALUES(?,?,?,?)", (d, iso(self.now), "", len(lines)))
        self.s.commit()
        self.crash("after_cut")
        if lines:
            self._write_batch_file(d, lines)
        self.crash("after_file")

    def _to_held(self, oid):
        o = self._order(oid)
        if o["state"] in ("queued", "validated", "awaiting_payment"):
            self._move(oid, "held", "line stopped at the vendor stage")
            self.s.x("UPDATE orders SET ever_held=1 WHERE order_id=?", (oid,))

    def _write_batch_file(self, day, lines):
        rows = []
        for l in lines:
            rows += rows_for(json.loads(l["payload"]), day)
        d = self.out / "vendor_batches"
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"batch_{day}.csv"
        with open(p, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
            w.writeheader()
            for r in rows:
                w.writerow(r)
        h = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
        self.s.x("UPDATE batches SET file_hash=? WHERE batch_day=?", (h, day))
        self.s.commit()

    def _send_due(self):
        due = self.s.q("SELECT DISTINCT batch_day FROM lines WHERE status IN ('batched','attempting') AND next_at<=? ORDER BY batch_day", (iso(self.now),))
        for d in due:
            self._send(d["batch_day"])

    def _backoff(self, attempts):
        sched = self.cfg["batching"]["retry_minutes"]
        return sched[attempts - 1] if attempts - 1 < len(sched) else None

    def _fail_lines(self, keys, why):
        """The outcome is unknown or the vendor said retry. Schedule the next attempt, or move to the holding list."""
        for k in keys:
            l = self.s.one("SELECT * FROM lines WHERE key=?", (k,))
            m = self._backoff(l["attempts"])
            if m is None:
                self.s.x("UPDATE lines SET status='holding', hold_reason='vendor_unreachable', next_at=NULL WHERE key=?", (k,))
                self.s.x("INSERT INTO holding_log(key,at,reason,event) VALUES(?,?,?,?)", (k, iso(self.now), "vendor_unreachable", "held: " + why))
            else:
                self.s.x("UPDATE lines SET next_at=? WHERE key=?", (iso(self.now + timedelta(minutes=m)), k))

    def _record_submitted(self, key, job_id, via_lookup):
        self.s.x("UPDATE lines SET status='submitted', maybe_sent=0, job_id=?, via_lookup=?, submitted_at=?, next_at=NULL WHERE key=?", (job_id, 1 if via_lookup else 0, iso(self.now), key))

    def _send(self, day):
        ready = self.s.q("SELECT * FROM lines WHERE batch_day=? AND status IN ('batched','attempting') AND next_at<=? ORDER BY key", (day, iso(self.now)))
        unknown = [l for l in ready if l["status"] == "attempting" or l["maybe_sent"]]
        touched = set()
        if unknown:
            try:
                found = self.vendor.lookup([l["key"] for l in unknown], self.now)
                self._call("lookup", True)
            except (VendorUnavailable, VendorTimeout):
                self._call("lookup", False, "unreachable")
                for l in unknown:
                    self.s.x("UPDATE lines SET status='attempting', attempts=attempts+1 WHERE key=?", (l["key"],))
                self._fail_lines([l["key"] for l in unknown], "lookup failed")
                self.s.commit()
                return
            for l in unknown:
                if l["key"] in found:
                    self._record_submitted(l["key"], found[l["key"]]["job_id"], True)
                    touched.add(l["order_id"])
                else:
                    self.s.x("UPDATE lines SET status='batched', maybe_sent=0 WHERE key=?", (l["key"],))
            self.s.commit()
        for _ in range(self.cfg["vendor"]["max_batch_loops"]):
            todo = self.s.q("SELECT * FROM lines WHERE batch_day=? AND status='batched' AND next_at<=? ORDER BY key", (day, iso(self.now)))
            if not todo:
                break
            keys = [l["key"] for l in todo]
            for k in keys:
                self.s.x("UPDATE lines SET status='attempting', maybe_sent=1, attempts=attempts+1 WHERE key=?", (k,))
            self.s.commit()
            self.crash("after_mark")
            payloads = [json.loads(l["payload"]) for l in todo]
            try:
                resp = self.vendor.submit(day, payloads, self.now)
            except (VendorUnavailable, VendorTimeout) as ex:
                self._call("submit", False, type(ex).__name__)
                self._fail_lines(keys, type(ex).__name__)
                self.s.commit()
                return
            self.crash("after_call")
            self._call("submit", True, resp["status"])
            if resp["status"] == "rejected":
                bad = set(resp.get("keys", []))
                rest = [k for k in keys if k not in bad]
                for k in keys:
                    self.s.x("UPDATE lines SET status='batched', maybe_sent=0 WHERE key=?", (k,))
                for k in sorted(bad):
                    self._hold_rejected(k, resp["reason"])
                if resp.get("retryable"):
                    self._fail_lines(rest, resp["reason"])
                    for k in rest:
                        self.s.x("UPDATE lines SET status='batched' WHERE key=? AND status!='holding'", (k,))
                    self.s.commit()
                    return
                self.s.commit()
                continue
            for r in resp["lines"]:
                if r["status"] == "accepted":
                    self._record_submitted(r["key"], r["job_id"], False)
                    touched.add(r["key"].split(":")[0])
                else:
                    self._hold_rejected(r["key"], r.get("reason", "rejected"))
            self.s.commit()
            self.crash("after_record")
            break
        for oid in sorted(touched):
            self._advance(oid)
        self.s.commit()

    def _hold_rejected(self, key, reason):
        l = self.s.one("SELECT * FROM lines WHERE key=?", (key,))
        self.s.x("UPDATE lines SET status='holding', hold_reason=?, next_at=NULL WHERE key=?", (reason, key))
        self.s.x("INSERT INTO holding_log(key,at,reason,event) VALUES(?,?,?,?)", (key, iso(self.now), reason, "held: vendor named this line"))
        self._open_exc(l["order_id"], "VENDOR_REJECTED_LINE", key, {"key": key, "why": reason}, f"{reason} on {key}")
        self._to_held(l["order_id"])

    def recover(self, now):
        """After a restart: lines marked attempting have an unknown outcome. They get a lookup at the next send, which is due now."""
        self.now = now
        self.s.x("UPDATE lines SET next_at=? WHERE status='attempting' AND (next_at IS NULL OR next_at>?)", (iso(now), iso(now)))
        for b in self.s.q("SELECT * FROM batches WHERE n_lines>0 AND file_hash=''"):
            lines = self.s.q("SELECT * FROM lines WHERE batch_day=? ORDER BY key", (b["batch_day"],))
            self._write_batch_file(b["batch_day"], lines)
        self.s.commit()

    # ------------------------------------------------------------ order state from lines
    def _advance(self, oid):
        o = self._order(oid)
        if o["state"] in ("shipped", "cancelled", "failed"):
            return
        ls = self.s.q("SELECT * FROM lines WHERE order_id=? AND status IN ('pending','batched','attempting','holding','submitted','in_production','part_shipped','shipped')", (oid,))
        if not ls or any(l["status"] in ("pending", "batched", "attempting", "holding") for l in ls):
            return
        sts = [l["status"] for l in ls]
        if all(s == "shipped" for s in sts):
            target = "shipped"
        elif any(s in ("part_shipped", "shipped") for s in sts):
            target = "part_shipped"
        elif any(s == "in_production" for s in sts):
            target = "in_production"
        else:
            target = "submitted"
        order = ["queued", "submitted", "in_production", "part_shipped", "shipped"]
        if o["state"] == "held":
            self._move(oid, "validated", "all lines with the vendor") and self._move(oid, "queued", "all lines with the vendor")
            o = self._order(oid)
        if o["state"] not in order:
            return
        if order.index(o["state"]) >= order.index(target):
            return
        steps = (["submitted"] if o["state"] == "queued" else []) + ([target] if target != "submitted" else [])
        for st in steps:
            self._move(oid, st, "vendor progress")
            if st == "submitted":
                self.s.x("UPDATE orders SET first_submitted_at=COALESCE(first_submitted_at,?) WHERE order_id=?", (iso(self.now), oid))
        cur = self._order(oid)["state"]
        if cur == "in_production":
            self._notify(oid, "in_production")
        if cur == "part_shipped":
            self._notify(oid, "part_shipped", str(sum(l["shipped_qty"] for l in ls)), self._tracking_text(oid))
        if cur == "shipped":
            self._notify(oid, "shipped", "", self._tracking_text(oid))

    def _tracking_text(self, oid):
        return ",".join(sorted({l["tracking"] for l in self.s.q("SELECT tracking FROM lines WHERE order_id=? AND tracking IS NOT NULL AND tracking!=''", (oid,))}))

    # ------------------------------------------------------------ vendor updates, cancellations
    def _poll(self):
        cur = self.s.get_meta("cursor", "")
        try:
            ups, new = self.vendor.updates(cur or None, self.now)
            self._call("updates", True)
        except (VendorUnavailable, VendorTimeout):
            self._call("updates", False, "unreachable")
            return
        touched = set()
        for u in ups:
            if self.s.one("SELECT 1 FROM updates_seen WHERE update_id=?", (u["update_id"],)):
                self.s.set_meta("repeated_updates", int(self.s.get_meta("repeated_updates", 0)) + 1)
                continue
            self.s.x("INSERT INTO updates_seen(update_id,at) VALUES(?,?)", (u["update_id"], iso(self.now)))
            l = self.s.one("SELECT * FROM lines WHERE key=?", (u["key"],))
            if not l or l["status"] in ("cancelled", "superseded", "holding", "pending"):
                continue
            if u["kind"] == "in_production":
                if l["status"] == "submitted":
                    self.s.x("UPDATE lines SET status='in_production' WHERE key=?", (l["key"],))
            elif u["kind"] == "shipped":
                qty = max(l["shipped_qty"], int(u["qty_shipped"]))
                trk = u["tracking_no"]
                status = "shipped" if qty >= l["qty"] else "part_shipped"
                prior = self.s.one("SELECT order_id FROM tracking WHERE tracking_no=?", (trk,))
                if prior and prior["order_id"] != l["order_id"]:
                    self._open_exc(l["order_id"], "TRACKING_CONFLICT", trk, {"tracking": trk, "first": prior["order_id"], "second": l["order_id"]}, f"{trk} already belongs to {prior['order_id']}")
                    trk = ""
                elif trk:
                    self.s.x("INSERT OR IGNORE INTO tracking(tracking_no,order_id) VALUES(?,?)", (trk, l["order_id"]))
                self.s.x("UPDATE lines SET status=?, shipped_qty=?, tracking=? WHERE key=?", (status, qty, trk or l["tracking"] or "", l["key"]))
            touched.add(l["order_id"])
        if new:
            self.s.set_meta("cursor", new)
        for oid in sorted(touched):
            self._advance(oid)

    def _cancel_requests(self):
        for r in self.s.q("SELECT * FROM cancel_requests WHERE status='pending' AND next_at<=?", (iso(self.now),)):
            oid = r["order_id"]
            ls = self.s.q("SELECT * FROM lines WHERE order_id=? AND status IN ('pending','batched','attempting','submitted','in_production','part_shipped','shipped')", (oid,))
            try:
                results = []
                for l in ls:
                    if l["status"] == "pending":
                        results.append("cancelled")
                    else:
                        res = self.vendor.cancel(l["key"], self.now)
                        results.append(res["result"] if res["result"] != "refused" else "refused:" + res["why"])
                self._call("cancel", True)
            except (VendorUnavailable, VendorTimeout):
                self._call("cancel", False, "unreachable")
                self.s.x("UPDATE cancel_requests SET next_at=? WHERE order_id=?", (iso(self.now + timedelta(minutes=60)), oid))
                continue
            if all(x in ("cancelled", "unknown") for x in results):
                self.s.x("UPDATE lines SET status='cancelled' WHERE order_id=? AND status IN ('pending','batched','attempting','submitted','in_production')", (oid,))
                self.s.x("UPDATE cancel_requests SET status='done' WHERE order_id=?", (oid,))
                self._cancel_order(oid, "cancelled by buyer, vendor agreed")
            else:
                refused = [x for x in results if x.startswith("refused")]
                self.s.x("UPDATE cancel_requests SET status='refused' WHERE order_id=?", (oid,))
                self._open_exc(oid, "CANCEL_TOO_LATE", "cancel", {"why": refused[0][8:] if refused else "unknown"}, "buyer asked to cancel after the vendor had the order")
            self.s.commit()

    # ------------------------------------------------------------ the clock
    def tick(self, now):
        self.now = now
        self._apply_resolutions()
        self.s.commit()
        self._sweeps()
        self._cut_batch_if_due()
        self._send_due()
        self._cancel_requests()
        if now.minute == 0:
            self._poll()
        self.s.commit()
