import json
from datetime import timedelta

import pytest
from helpers import T0, drive, ev, make, paid, payload

from fulfil.config import iso


def test_duplicate_event_id_has_one_effect(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    e = ev("O1", "order_created", T0, p, event_id="E-DUP")
    drive(pipe, [e, e, paid("O1", T0 + timedelta(minutes=5), p["total_eur"], pid="PAY1"), paid("O1", T0 + timedelta(minutes=5), p["total_eur"], pid="PAY1")], days=1)
    assert store.one("SELECT COUNT(*) n FROM orders")["n"] == 1
    assert store.one("SELECT COUNT(*) n FROM events")["n"] == 2 or store.one("SELECT COUNT(*) n FROM events")["n"] == 3
    assert store.one("SELECT COUNT(*) n FROM dup_events")["n"] >= 1
    assert len(json.loads(store.one("SELECT payments FROM orders")["payments"])) == 1


def test_same_payment_id_in_two_events_is_one_payment(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0 + timedelta(minutes=1), p["total_eur"], pid="PAYX"), paid("O1", T0 + timedelta(minutes=2), p["total_eur"], pid="PAYX")], days=1)
    assert len(json.loads(store.one("SELECT payments FROM orders")["payments"])) == 1
    assert store.one("SELECT COUNT(*) n FROM exceptions WHERE code='DOUBLE_PAYMENT'")["n"] == 0


@pytest.mark.parametrize("raw", [
    "not json at all", "[1, 2]", json.dumps({"event_id": "x"}),
    json.dumps({"event_id": "E1", "order_id": "O1", "type": "order_exploded", "occurred_at": "2026-09-01T09:00:00", "received_at": "2026-09-01T09:00:00", "payload": {}}),
    json.dumps({"event_id": "E2", "order_id": "O1", "type": "order_created", "occurred_at": "yesterday", "received_at": "2026-09-01T09:00:00", "payload": {}}),
    json.dumps({"event_id": "E3", "order_id": "O1", "type": "order_created", "occurred_at": "2026-09-01T09:00:00", "received_at": "2026-09-01T09:00:00", "payload": "text"}),
    json.dumps({"event_id": 5, "order_id": "O1", "type": "order_created", "occurred_at": "2026-09-01T09:00:00", "received_at": "2026-09-01T09:00:00", "payload": {}}),
    json.dumps({"event_id": "E4", "order_id": "", "type": "order_created", "occurred_at": "2026-09-01T09:00:00", "received_at": "2026-09-01T09:00:00", "payload": {}}),
])
def test_malformed_lines_are_quarantined(tmp_path, raw):
    pipe, store, _ = make(tmp_path)
    good = payload()
    drive(pipe, [raw, ev("O2", "order_created", T0 + timedelta(minutes=30), good)], days=1)
    assert store.one("SELECT COUNT(*) n FROM quarantine")["n"] == 1
    assert store.one("SELECT reason FROM quarantine")["reason"]
    assert store.one("SELECT COUNT(*) n FROM orders WHERE order_id='O2'")["n"] == 1


def test_payment_before_create_is_held_then_applied(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    drive(pipe, [paid("O1", T0, p["total_eur"], recv=T0), ev("O1", "order_created", T0 - timedelta(minutes=5), p, recv=T0 + timedelta(minutes=40))], days=1)
    e = {r["type"]: r["status"] for r in store.q("SELECT type, status FROM events")}
    assert e == {"payment_captured": "applied", "order_created": "applied"}
    assert store.one("SELECT state FROM orders")["state"] not in ("awaiting_payment", "held", "received")


def test_edit_before_create_is_applied_after_create(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    drive(pipe, [ev("O1", "order_edited", T0, {"rev": 2, "changes": {"ship_to.city": "Bremen"}}, recv=T0), ev("O1", "order_created", T0, p, recv=T0 + timedelta(minutes=30))], days=1)
    doc = json.loads(store.one("SELECT doc FROM orders")["doc"])
    assert doc["ship_to"]["city"] == "Bremen"
    assert store.one("SELECT rev FROM orders")["rev"] == 2


def test_cancel_before_create_is_applied_after_create(tmp_path):
    pipe, store, _ = make(tmp_path)
    drive(pipe, [ev("O1", "order_cancelled", T0, {}, recv=T0), ev("O1", "order_created", T0, payload(), recv=T0 + timedelta(minutes=30))], days=1)
    assert store.one("SELECT state FROM orders")["state"] == "cancelled"


def test_nothing_is_lost_when_events_arrive_in_reverse_order(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    evs = [ev("O1", "order_cancelled", T0 + timedelta(hours=1), {}, recv=T0 + timedelta(minutes=1)), paid("O1", T0 + timedelta(minutes=5), p["total_eur"], recv=T0 + timedelta(minutes=2)),
           ev("O1", "order_created", T0, p, recv=T0 + timedelta(minutes=30))]
    drive(pipe, evs, days=1)
    assert store.one("SELECT COUNT(*) n FROM events WHERE status='held'")["n"] == 0
    assert store.one("SELECT state FROM orders")["state"] == "cancelled"


def test_orphan_event_opens_an_exception(tmp_path):
    pipe, store, _ = make(tmp_path)
    drive(pipe, [paid("GHOST", T0, 10.0)], days=5)
    row = store.one("SELECT * FROM exceptions WHERE code='ORPHAN_EVENT'")
    assert row and row["owner"] == "support" and row["blocking"] == 0 and row["suggested_fix"]
    assert (row["opened_at"] > iso(T0 + timedelta(hours=71)))


def test_stale_edit_is_ignored(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    evs = [ev("O1", "order_created", T0, p), ev("O1", "order_edited", T0 + timedelta(minutes=1), {"rev": 3, "changes": {"ship_to.city": "Kiel"}}),
           ev("O1", "order_edited", T0 + timedelta(minutes=2), {"rev": 2, "changes": {"ship_to.city": "Bonn"}})]
    drive(pipe, evs, days=1)
    assert json.loads(store.one("SELECT doc FROM orders")["doc"])["ship_to"]["city"] == "Kiel"
    assert store.one("SELECT COUNT(*) n FROM stale_edits")["n"] == 1


def test_second_create_for_the_same_order_is_ignored(tmp_path):
    pipe, store, _ = make(tmp_path)
    drive(pipe, [ev("O1", "order_created", T0, payload(qty=3)), ev("O1", "order_created", T0 + timedelta(minutes=3), payload(qty=9))], days=1)
    assert json.loads(store.one("SELECT doc FROM orders")["doc"])["lines"][0]["qty"] == 3


def test_edit_naming_a_missing_field_is_quarantined_not_fatal(tmp_path):
    pipe, store, _ = make(tmp_path)
    drive(pipe, [ev("O1", "order_created", T0, payload()), ev("O1", "order_edited", T0 + timedelta(minutes=1), {"rev": 2, "changes": {"lines.9.qty": 4}})], days=1)
    assert store.one("SELECT COUNT(*) n FROM quarantine")["n"] == 1
    assert store.one("SELECT state FROM orders")["state"] == "awaiting_payment"


def test_garbage_in_a_valid_envelope_never_crashes_the_feed(tmp_path):
    pipe, store, _ = make(tmp_path)
    good = payload()
    evs = [ev("BADREV", "order_created", T0, {"rev": "x", "lines": []}),
           ev("EMPTY", "order_created", T0, {}), paid("EMPTY", T0, 5.0),
           ev("NOPAY", "payment_captured", T0, {"payment_id": "p"}),
           ev("OK", "order_created", T0, good), paid("OK", T0, good["total_eur"])]
    drive(pipe, evs, days=1)
    assert store.one("SELECT COUNT(*) n FROM quarantine")["n"] >= 1
    assert store.one("SELECT state FROM orders WHERE order_id='EMPTY'")["state"] == "held"
    assert store.one("SELECT state FROM orders WHERE order_id='OK'")["state"] not in ("held", "awaiting_payment")


def test_an_order_with_a_text_ship_to_is_held_with_a_reason_not_left_silent(tmp_path):
    """A malformed order used to raise again inside the error handler: the order sat in awaiting_payment with a payment and no queue row."""
    from helpers import drive, ev, make, paid, T0
    pipe, store, _ = make(tmp_path)
    bad = {"customer_ref": None, "ship_to": "somewhere", "lines": "none", "total_eur": "n/a", "rev": 1}
    drive(pipe, [ev("O1", "order_created", T0, bad), paid("O1", T0, 5.0)], days=1)
    assert store.one("SELECT state FROM orders")["state"] == "held"
    row = store.one("SELECT code, owner, status FROM exceptions")
    assert (row["code"], row["status"]) == ("VALIDATION_ERROR", "open")
    assert store.one("SELECT COUNT(*) n FROM quarantine")["n"] == 0
