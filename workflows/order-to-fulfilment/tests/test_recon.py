import json
from datetime import timedelta

from helpers import EMPTY_PLAN, T0, clean_order, drive, ev, make, paid, payload

from fulfil import recon
from fulfil.config import iso

NOW = T0 + timedelta(days=3)


def plan(**kw):
    return {**EMPTY_PLAN, **kw}


def add_order(store, oid, state, since, paid_at=None, payments=True):
    store.x("INSERT INTO orders(order_id,state,state_since,rev,doc,payments,created_at) VALUES(?,?,?,?,?,?,?)", (oid, state, iso(since), 1, "{}", json.dumps([{"payment_id": "P", "amount_eur": 1, "at": iso(paid_at or since)}] if payments else []), iso(since)))
    if payments:
        store.x("INSERT INTO events(event_id,order_id,type,occurred_at,received_at,payload,status,seq) VALUES(?,?,?,?,?,?,?,?)", (f"E-{oid}", oid, "payment_captured", iso(paid_at or since), iso(paid_at or since), "{}", "applied", 1))
    store.commit()


def finds(pipe, now=NOW):
    return {(c, r) for c, r, _ in recon.findings(pipe.cfg, pipe.s, pipe.vendor, now)}


def test_paid_and_not_submitted_is_found(tmp_path):
    pipe, store, _ = make(tmp_path)
    add_order(store, "O1", "queued", T0)
    assert ("paid_not_submitted", "O1") in finds(pipe)


def test_paid_and_not_submitted_ignores_a_recent_payment(tmp_path):
    pipe, store, _ = make(tmp_path)
    add_order(store, "O1", "queued", NOW - timedelta(hours=5))
    assert ("paid_not_submitted", "O1") not in finds(pipe)


def test_paid_and_not_submitted_ignores_an_order_a_person_owns(tmp_path):
    pipe, store, _ = make(tmp_path)
    add_order(store, "O1", "held", T0)
    store.x("INSERT INTO exceptions(order_id,code,subject,owner,blocking,opened_at,status) VALUES('O1','ADDR_POSTCODE_MISSING','address','customer',1,?, 'open')", (iso(T0),))
    assert ("paid_not_submitted", "O1") not in finds(pipe)


def test_time_spent_held_does_not_count_against_the_pipeline(tmp_path):
    pipe, store, _ = make(tmp_path)
    add_order(store, "O1", "queued", NOW - timedelta(hours=2), paid_at=T0)
    assert ("paid_not_submitted", "O1") not in finds(pipe)


def test_a_paid_order_the_pipeline_never_heard_of_is_found(tmp_path):
    pipe, store, _ = make(tmp_path)
    store.x("INSERT INTO events(event_id,order_id,type,occurred_at,received_at,payload,status,seq) VALUES('E9','LOST','payment_captured',?,?,'{}','held',1)", (iso(T0), iso(T0)))
    store.commit()
    assert ("paid_not_submitted", "LOST") in finds(pipe)


def test_a_cancelled_order_is_not_expected_at_the_vendor(tmp_path):
    pipe, store, _ = make(tmp_path)
    add_order(store, "O1", "cancelled", T0)
    store.x("INSERT INTO events(event_id,order_id,type,occurred_at,received_at,payload,status,seq) VALUES('E2','O1','order_cancelled',?,?,'{}','applied',2)", (iso(T0), iso(T0)))
    store.commit()
    assert ("paid_not_submitted", "O1") not in finds(pipe)


def test_submitted_and_not_acknowledged_is_found(tmp_path):
    pipe, store, _ = make(tmp_path)
    store.x("INSERT INTO batches(batch_day,cut_at,file_hash,n_lines) VALUES('2026-09-03',?, 'h', 1)", (iso(NOW - timedelta(hours=5)),))
    store.x("INSERT INTO lines(key,order_id,line_no,rev,sku,qty,kind,payload,payload_hash,status,batch_day) VALUES('O1:1:r1','O1',1,1,'BADGE-STD',1,'badge','{}','h','attempting','2026-09-03')")
    store.commit()
    assert ("submitted_not_acknowledged", "O1:1:r1") in finds(pipe)


def test_pipeline_says_submitted_but_the_vendor_has_no_job(tmp_path):
    pipe, store, _ = make(tmp_path)
    store.x("INSERT INTO lines(key,order_id,line_no,rev,sku,qty,kind,payload,payload_hash,status) VALUES('O1:1:r1','O1',1,1,'BADGE-STD',1,'badge','{}','h','submitted')")
    store.commit()
    assert ("submitted_not_acknowledged", "O1:1:r1") in finds(pipe)


def test_stuck_in_state_uses_the_limit_for_that_state(tmp_path):
    pipe, store, _ = make(tmp_path)
    add_order(store, "A", "held", NOW - timedelta(hours=119))
    add_order(store, "B", "held", NOW - timedelta(hours=121))
    add_order(store, "C", "shipped", T0)
    f = finds(pipe)
    assert ("stuck_in_state", "B") in f and ("stuck_in_state", "A") not in f and ("stuck_in_state", "C") not in f


def test_vendor_side_findings(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=plan(overship=["O1"], ghost_jobs=[{"key": "SO-99001:1:r0", "qty": 3, "ship_at": "2026-09-02T10:00:00"}]))
    evs, _ = clean_order("O1", qty=4)
    drive(pipe, evs, days=9)
    f = finds(pipe, now=T0 + timedelta(days=9))
    assert ("shipped_more_than_ordered", "O1:1:r1") in f
    assert ("shipped_with_no_order", "SO-99001:1:r0") in f


def test_a_vendor_that_ignores_keys_shows_duplicate_jobs(tmp_path):
    pipe, store, vendor = make(tmp_path, mode="ignores_keys")
    evs, _ = clean_order("O1")
    drive(pipe, evs, days=2)
    line = json.loads(store.one("SELECT payload FROM lines")["payload"])
    vendor.submit("2026-09-01", [line], T0 + timedelta(days=2))
    assert ("duplicate_jobs", "O1:1:r1") in finds(pipe, now=T0 + timedelta(days=2, hours=1))


def test_vendor_unreadable_skips_vendor_checks(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=plan(overship=["O1"], unreachable=[["2026-09-10T00:00:00", "2026-09-11T00:00:00"]]))
    evs, _ = clean_order("O1", qty=4)
    drive(pipe, evs, days=9)
    add_order(store, "STUCK", "queued", T0)
    f = finds(pipe, now=T0 + timedelta(days=9, hours=12))
    kinds = {c for c, _ in f}
    assert "vendor_unreadable" in kinds and "shipped_more_than_ordered" not in kinds
    assert ("paid_not_submitted", "STUCK") in f


def test_findings_open_stay_open_and_close_when_fixed(tmp_path):
    pipe, store, _ = make(tmp_path)
    add_order(store, "O1", "queued", T0)
    recon.run(pipe.cfg, store, pipe.vendor, NOW)
    recon.run(pipe.cfg, store, pipe.vendor, NOW + timedelta(days=1))
    row = store.one("SELECT * FROM recon WHERE check_name='paid_not_submitted'")
    assert (row["first_day"], row["last_day"], row["open"]) == ("2026-09-04", "2026-09-05", 1)
    store.x("UPDATE orders SET state='cancelled'")
    recon.run(pipe.cfg, store, pipe.vendor, NOW + timedelta(days=2))
    assert store.one("SELECT open FROM recon WHERE check_name='paid_not_submitted'")["open"] == 0


def test_a_clean_run_has_no_findings_except_in_flight_waits(tmp_path):
    pipe, store, _ = make(tmp_path)
    evs, _p = clean_order("O1")
    drive(pipe, evs, days=9)
    assert {c for c, _ in finds(pipe, now=T0 + timedelta(days=9))} == set()
