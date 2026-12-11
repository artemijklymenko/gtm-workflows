from datetime import timedelta

from helpers import EMPTY_PLAN, T0, clean_order, drive, make

from fulfil import monitor
from fulfil.config import iso

OUTAGE = {**EMPTY_PLAN, "unreachable": [["2026-09-01T13:00:00", "2026-09-02T09:00:00"]]}


def alerts(store):
    return [(r["signal"], r["started_at"], r["cleared_at"]) for r in store.q("SELECT * FROM alerts ORDER BY id")]


def test_alerts_open_and_clear(tmp_path):
    pipe, store, _ = make(tmp_path, plan=OUTAGE)
    evs, _p = clean_order("O1")
    drive(pipe, evs, days=4)
    sig = {a[0]: a for a in alerts(store)}
    assert "vendor_error_rate" in sig
    start, cleared = sig["vendor_error_rate"][1], sig["vendor_error_rate"][2]
    assert "2026-09-01T14:00:00" <= start <= "2026-09-02T09:00:00" and cleared and cleared > "2026-09-02T09:00:00"


def test_queue_age_alert_fires_when_a_line_waits_past_the_limit(tmp_path):
    pipe, store, _ = make(tmp_path)
    now = T0 + timedelta(days=2)
    store.x("INSERT INTO batches(batch_day,cut_at,file_hash,n_lines) VALUES('d',?, 'h', 1)", (iso(now - timedelta(hours=27)),))
    store.x("INSERT INTO lines(key,order_id,line_no,rev,sku,qty,kind,payload,payload_hash,status,batch_day) VALUES('K','O',1,1,'BADGE-STD',1,'badge','{}','h','attempting','d')")
    monitor.evaluate(pipe.cfg, store, now)
    assert [a[0] for a in alerts(store)] == ["queue_age_hours"]
    store.x("UPDATE lines SET status='submitted'")
    monitor.evaluate(pipe.cfg, store, now + timedelta(hours=1))
    assert alerts(store)[0][2] is not None


def test_queue_age_inside_the_limit_is_quiet(tmp_path):
    pipe, store, _ = make(tmp_path)
    now = T0 + timedelta(days=2)
    store.x("INSERT INTO batches(batch_day,cut_at,file_hash,n_lines) VALUES('d',?, 'h', 1)", (iso(now - timedelta(hours=20)),))
    store.x("INSERT INTO lines(key,order_id,line_no,rev,sku,qty,kind,payload,payload_hash,status,batch_day) VALUES('K','O',1,1,'BADGE-STD',1,'badge','{}','h','attempting','d')")
    monitor.evaluate(pipe.cfg, store, now)
    assert alerts(store) == []


def test_error_rate_needs_a_minimum_number_of_calls(tmp_path):
    pipe, store, _ = make(tmp_path)
    now = T0 + timedelta(days=2)
    for i in range(3):
        store.x("INSERT INTO calls(at,op,ok) VALUES(?,?,0)", (iso(now - timedelta(hours=1)), "submit"))
    monitor.evaluate(pipe.cfg, store, now)
    assert alerts(store) == []
    store.x("INSERT INTO calls(at,op,ok) VALUES(?,?,0)", (iso(now - timedelta(hours=1)), "submit"))
    monitor.evaluate(pipe.cfg, store, now)
    assert [a[0] for a in alerts(store)] == ["vendor_error_rate"]


def test_waiting_exceptions_alert_counts_only_old_open_ones(tmp_path):
    pipe, store, _ = make(tmp_path)
    now = T0 + timedelta(days=10)
    for i in range(10):
        store.x("INSERT INTO exceptions(order_id,code,subject,owner,blocking,opened_at,status) VALUES(?,?,?,?,?,?,?)", (f"O{i}", "ADDR_POSTCODE_MISSING", "address", "customer", 1, iso(now - timedelta(hours=49)), "open"))
    monitor.evaluate(pipe.cfg, store, now)
    assert [a[0] for a in alerts(store)] == ["exceptions_waiting"]
    store.x("UPDATE exceptions SET status='resolved' WHERE order_id='O0'")
    monitor.evaluate(pipe.cfg, store, now + timedelta(hours=1))
    assert alerts(store)[0][2] is not None


def test_signals_do_not_call_the_vendor(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=OUTAGE)
    vendor.list_jobs = vendor.submit = vendor.lookup = lambda *a, **k: (_ for _ in ()).throw(AssertionError("monitor touched the vendor"))
    monitor.evaluate(pipe.cfg, store, T0 + timedelta(hours=14))


def test_queue_age_counts_from_the_first_cut_off_not_the_latest_redrive(tmp_path):
    long = {**EMPTY_PLAN, "unreachable": [["2026-09-01T13:00:00", "2026-09-03T12:00:00"]]}
    pipe, store, _ = make(tmp_path, plan=long)
    evs, _p = clean_order("O1")
    drive(pipe, evs, days=5)
    a = [x for x in alerts(store) if x[0] == "queue_age_hours"]
    assert a and a[0][1] < "2026-09-02T18:00:00" and a[0][2] is not None
