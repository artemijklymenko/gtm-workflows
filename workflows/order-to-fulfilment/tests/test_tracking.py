import json
from datetime import timedelta

from helpers import EMPTY_PLAN, T0, clean_order, drive, make


def plan(**kw):
    return {**EMPTY_PLAN, **kw}


def test_repeated_update_has_no_second_effect(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=plan(dup_update_orders=["O1"]))
    evs, _ = clean_order("O1")
    drive(pipe, evs, days=9)
    assert int(store.get_meta("repeated_updates", 0)) >= 1
    assert store.one("SELECT COUNT(*) n FROM notifications WHERE kind='shipped'")["n"] == 1
    assert [r["to_state"] for r in store.q("SELECT to_state FROM transitions WHERE to_state='shipped'")] == ["shipped"]


def test_same_tracking_number_on_two_orders_opens_an_exception(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=plan(dup_tracking=["O1", "O2"]))
    a, _ = clean_order("O1")
    b, _ = clean_order("O2", at=T0 + timedelta(minutes=30))
    drive(pipe, a + b, days=9)
    row = store.one("SELECT * FROM exceptions WHERE code='TRACKING_CONFLICT'")
    assert row["order_id"] == "O2" and row["owner"] == "support" and row["blocking"] == 0
    assert "O1" in row["suggested_fix"]
    note = {r["order_id"]: r["detail"] for r in store.q("SELECT order_id, detail FROM notifications WHERE kind='shipped'")}
    assert note["O1"].startswith("TRK-") and note["O2"] == ""


def test_notification_written_once(tmp_path):
    pipe, store, _ = make(tmp_path)
    evs, _p = clean_order("O1")
    drive(pipe, evs, days=1)
    pipe.now = T0
    for _ in range(3):
        pipe._notify("O1", "shipped", "", "TRK-X")
    assert store.one("SELECT COUNT(*) n FROM notifications WHERE kind='shipped'")["n"] == 1


def test_notifications_follow_the_order_through_the_states(tmp_path):
    pipe, store, _ = make(tmp_path)
    evs, _p = clean_order("O1")
    drive(pipe, evs, days=9)
    kinds = [r["kind"] for r in store.q("SELECT kind FROM notifications ORDER BY at, rowid")]
    assert kinds == ["order_confirmed", "in_production", "shipped"]
    assert store.one("SELECT detail FROM notifications WHERE kind='shipped'")["detail"].startswith("TRK-")


def test_partial_shipment_gives_part_shipped_then_shipped(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=plan(partial={"O1": {"first_share": 0.6, "complete": True}}))
    evs, _p = clean_order("O1", qty=10)
    drive(pipe, evs, days=14)
    assert [r["to_state"] for r in store.q("SELECT to_state FROM transitions WHERE order_id='O1' AND at>'2026-09-01T14:00:00' ORDER BY id")][-3:] == ["in_production", "part_shipped", "shipped"]
    kinds = [r["kind"] for r in store.q("SELECT kind FROM notifications")]
    assert kinds.count("part_shipped") == 1 and kinds.count("shipped") == 1
    assert store.one("SELECT shipped_qty FROM lines")["shipped_qty"] == 10


def test_a_partial_shipment_that_never_completes_stays_part_shipped(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=plan(partial={"O1": {"first_share": 0.6, "complete": False}}))
    evs, _p = clean_order("O1", qty=10)
    drive(pipe, evs, days=14)
    assert store.one("SELECT state FROM orders")["state"] == "part_shipped"
    assert store.one("SELECT shipped_qty FROM lines")["shipped_qty"] == 6


def test_shipping_more_than_ordered_is_recorded_not_hidden(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=plan(overship=["O1"]))
    evs, _p = clean_order("O1", qty=4)
    drive(pipe, evs, days=9)
    assert store.one("SELECT shipped_qty, qty FROM lines")["shipped_qty"] == 5
    assert store.one("SELECT state FROM orders")["state"] == "shipped"


def test_an_update_for_a_key_the_pipeline_does_not_know_is_ignored_safely(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=plan(ghost_jobs=[{"key": "SO-99001:1:r0", "qty": 3, "ship_at": "2026-09-02T10:00:00"}]))
    evs, _p = clean_order("O1")
    drive(pipe, evs, days=9)
    assert store.one("SELECT COUNT(*) n FROM orders")["n"] == 1
    assert store.one("SELECT state FROM orders")["state"] == "shipped"
