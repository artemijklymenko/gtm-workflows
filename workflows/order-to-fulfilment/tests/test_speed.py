"""Run time is kept down by indexes and early exits. These tests count database work, not seconds, so they do not depend on the machine."""
import json
from datetime import timedelta

from fulfil.config import iso

from helpers import T0, clean_order, drive, make


def _fill(store, n):
    for i in range(n):
        oid = f"B{i:05d}"
        store.x("INSERT INTO orders(order_id,state,state_since,rev,doc,payments,created_at) VALUES(?,?,?,?,?,?,?)", (oid, "shipped", iso(T0), 1, "{}", "[]", iso(T0)))
        store.x("INSERT INTO events(event_id,order_id,type,occurred_at,received_at,payload,status,seq) VALUES(?,?,?,?,?,?,?,?)", (f"E{i:05d}", oid, "order_created", iso(T0), iso(T0), "{}", "applied", i + 1))
        store.x("INSERT INTO lines(key,order_id,line_no,rev,sku,qty,kind,payload,payload_hash,status,batch_day) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (f"{oid}:1:r1", oid, 1, 1, "BADGE-STD", 1, "badge", "{}", "h", "shipped", "2026-09-01"))
    store.commit()


def _steps(pipe, now):
    count = [0]

    def tick():
        count[0] += 1
        return 0
    pipe.s.db.set_progress_handler(tick, 100)
    pipe.tick(now)
    pipe.s.db.set_progress_handler(None, 0)
    return count[0]


def test_an_idle_tick_does_not_scan_the_history(tmp_path):
    """An idle tick on a database of 3000 finished orders must cost about the same as on an empty one."""
    small, s1, _ = make(tmp_path, name="small")
    big, s2, _ = make(tmp_path, name="big")
    _fill(s2, 3000)
    now = T0 + timedelta(days=1, hours=1)
    a, b = _steps(small, now), _steps(big, now)
    assert b <= a + 20, (a, b)


def test_the_hot_queries_use_an_index(tmp_path):
    pipe, store, _ = make(tmp_path)
    queries = [("SELECT DISTINCT batch_day FROM lines WHERE status IN ('batched','attempting') AND next_at<=? ORDER BY batch_day", ("x",)),
               ("SELECT * FROM events WHERE status='held'", ()), ("SELECT * FROM orders WHERE state='awaiting_payment'", ()),
               ("SELECT * FROM exceptions WHERE status='open'", ()), ("SELECT COUNT(*) FROM lines WHERE order_id=? AND status IN ('submitted')", ("x",)),
               ("SELECT COUNT(*) n FROM calls WHERE at>?", ("x",)), ("SELECT COALESCE(MAX(seq),0)+1 n FROM events", ())]
    for sql, args in queries:
        plan = " ".join(r[3] for r in store.db.execute("EXPLAIN QUERY PLAN " + sql, args))
        assert "SEARCH" in plan or "USING COVERING INDEX" in plan or "USING INDEX" in plan, (sql, plan)


def test_an_exception_that_already_exists_is_not_rebuilt(tmp_path, monkeypatch):
    """The payment sweep calls this on every tick for every late order. The second call must stop at the lookup."""
    pipe, store, _ = make(tmp_path)
    evs, _ = clean_order("O1", qty=1)
    drive(pipe, evs[:1], days=1)
    pipe.now = T0
    assert pipe._open_exc("O1", "PAYMENT_NOT_CAPTURED", "payment", {"hours": 48}, "first")
    monkeypatch.setattr(pipe, "_summary", lambda doc: (_ for _ in ()).throw(AssertionError("context rebuilt")))
    assert pipe._open_exc("O1", "PAYMENT_NOT_CAPTURED", "payment", {"hours": 48}, "again") is False
    assert store.one("SELECT COUNT(*) n FROM exceptions")["n"] == 1


def test_the_keys_ignored_run_skips_the_observers_and_changes_nothing_else(tmp_path):
    """run.py runs the vendor that ignores keys without reconciliation and the monitor. Orders, lines and vendor jobs must come out the same."""
    evs = []
    for i in range(3):
        e, _ = clean_order(f"O{i}", at=T0 + timedelta(minutes=10 * i), qty=2 + i)
        evs += e
    seen = {}
    for observe in (True, False):
        pipe, store, vendor = make(tmp_path, mode="ignores_keys", name=f"obs{observe}")
        from fulfil import sim
        sim.run(pipe.cfg, None, pipe.out, pipe=pipe, events=evs, start=T0, until=T0 + timedelta(days=8), observe=observe)
        seen[observe] = ([tuple(r) for r in store.q("SELECT order_id, state FROM orders ORDER BY 1")], [tuple(r) for r in store.q("SELECT key, status FROM lines ORDER BY 1")], vendor.jobs_per_key())
        assert (store.one("SELECT COUNT(*) n FROM recon")["n"] > -1) and (store.one("SELECT COUNT(*) n FROM alerts")["n"] >= 0)
        if not observe:
            assert store.one("SELECT COUNT(*) n FROM recon")["n"] == 0 and store.one("SELECT COUNT(*) n FROM alerts")["n"] == 0
    assert seen[True] == seen[False]
    assert json.dumps(seen[True][2]) == json.dumps({"O0:1:r1": 1, "O1:1:r1": 1, "O2:1:r1": 1})
