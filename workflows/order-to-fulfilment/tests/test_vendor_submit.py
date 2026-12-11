import csv
import json
from datetime import datetime, timedelta

import pytest
from helpers import EMPTY_PLAN, T0, cfg, clean_order, drive, ev, make, paid, payload

from fulfil.printspec import build_payload, payload_hash
from fulfil.vendor import Vendor, VendorTimeout, VendorUnavailable


def plan(**kw):
    return {**EMPTY_PLAN, **kw}


def test_one_file_per_day_cut_at_the_cut_off(tmp_path):
    pipe, store, _ = make(tmp_path)
    a, _p = clean_order("A")
    b, _q = clean_order("B", at=T0 + timedelta(hours=1))
    c, _r = clean_order("C", at=T0 + timedelta(days=1, hours=2))
    drive(pipe, a + b + c, days=3)
    files = sorted(p.name for p in (pipe.out / "vendor_batches").glob("*.csv"))
    assert files == ["batch_2026-09-01.csv", "batch_2026-09-02.csv"]
    rows = list(csv.DictReader(open(pipe.out / "vendor_batches" / files[0])))
    assert sorted({r["key"] for r in rows}) == ["A:1:r1", "B:1:r1"]
    assert store.one("SELECT cut_at FROM batches WHERE batch_day='2026-09-01'")["cut_at"] == "2026-09-01T14:00:00"


def test_nothing_is_cut_before_the_cut_off(tmp_path):
    pipe, store, _ = make(tmp_path)
    evs, _p = clean_order("A")
    drive(pipe, evs, until=T0 + timedelta(hours=4, minutes=45))
    assert store.one("SELECT COUNT(*) n FROM batches")["n"] == 0


def test_a_day_with_no_lines_writes_no_file(tmp_path):
    pipe, store, _ = make(tmp_path)
    drive(pipe, [], days=2)
    assert not list((pipe.out / "vendor_batches").glob("*")) if (pipe.out / "vendor_batches").exists() else True


def test_each_queued_line_is_in_exactly_one_file(tmp_path):
    pipe, store, _ = make(tmp_path)
    evs = []
    for i in range(5):
        e, _p = clean_order(f"O{i}", at=T0 + timedelta(hours=i * 7))
        evs += e
    drive(pipe, evs, days=4)
    seen = {}
    for f in (pipe.out / "vendor_batches").glob("*.csv"):
        for r in csv.DictReader(open(f)):
            if r["row_type"] == "LINE":
                seen[r["key"]] = seen.get(r["key"], 0) + 1
    assert sorted(seen) == [f"O{i}:1:r1" for i in range(5)] and set(seen.values()) == {1}


def test_batch_file_is_the_same_on_a_second_identical_run(tmp_path):
    outs = []
    for n in ("one", "two"):
        pipe, store, _ = make(tmp_path / n)
        evs, _p = clean_order("A")
        drive(pipe, evs, days=2)
        outs.append((pipe.out / "vendor_batches" / "batch_2026-09-01.csv").read_bytes())
    assert outs[0] == outs[1]


OUTAGE = plan(unreachable=[["2026-09-01T13:00:00", "2026-09-02T06:00:00"]])


@pytest.mark.parametrize("mode", ["honours_keys", "ignores_keys"])
def test_unreachable_vendor_retries_then_holding_list(tmp_path, mode):
    pipe, store, vendor = make(tmp_path, mode=mode, plan=OUTAGE)
    evs, _p = clean_order("A")
    drive(pipe, evs, days=4)
    fails = [r["at"][5:16] for r in store.q("SELECT at FROM calls WHERE ok=0 AND op IN ('submit','lookup') ORDER BY id")]
    assert fails == ["09-01T14:00", "09-01T14:30", "09-01T15:30", "09-01T17:30", "09-01T21:30", "09-02T05:30"]
    log = store.q("SELECT event FROM holding_log ORDER BY id")
    assert log[0]["event"].startswith("held") and log[1]["event"] == "redriven"
    line = store.one("SELECT * FROM lines")
    assert line["redrives"] == 1 and line["status"] in ("submitted", "in_production", "shipped")
    assert vendor.jobs_per_key() == {"A:1:r1": 1}


def test_retries_wait_the_configured_minutes(tmp_path):
    pipe, store, _ = make(tmp_path, plan=OUTAGE)
    evs, _p = clean_order("A")
    drive(pipe, evs, until=T0 + timedelta(hours=5, minutes=20))
    l = store.one("SELECT * FROM lines")
    assert l["status"] == "attempting" and l["attempts"] == 1 and l["next_at"] == "2026-09-01T14:30:00"
    assert cfg()["batching"]["retry_minutes"] == [30, 60, 120, 240, 480]


def test_a_long_outage_ends_in_an_exception_after_the_redrives(tmp_path):
    pl = plan(unreachable=[["2026-09-01T13:00:00", "2026-09-09T06:00:00"]])
    pipe, store, vendor = make(tmp_path, plan=pl)
    evs, _p = clean_order("A")
    drive(pipe, evs, days=7)
    row = store.one("SELECT * FROM exceptions WHERE code='VENDOR_SUBMIT_FAILED'")
    assert row and row["owner"] == "support" and row["blocking"] == 1 and "A:1:r1" in row["detail"] + row["suggested_fix"]
    assert store.one("SELECT state FROM orders")["state"] == "held"
    assert store.one("SELECT redrives FROM lines")["redrives"] == 3
    assert vendor.jobs_per_key() == {}


BAD = plan(unreadable_photo_refs=["ph/0001/0002.jpg"])


def test_named_rejection_holds_only_the_named_lines(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=BAD)
    a, _ = clean_order("A", qty=3)
    other = payload(qty=2)
    for i, r in enumerate(other["lines"][0]["personalisation"]):
        r["photo_ref"] = f"ph/0009/{i + 1:04d}.jpg"
    evs = a + [ev("B", "order_created", T0, other), paid("B", T0 + timedelta(minutes=5), other["total_eur"])]
    drive(pipe, evs, days=2)
    assert store.one("SELECT status FROM lines WHERE key='A:1:r1'")["status"] == "holding"
    assert store.one("SELECT status FROM lines WHERE key='B:1:r1'")["status"] in ("submitted", "in_production", "shipped")
    assert list(vendor.jobs_per_key()) == ["B:1:r1"]
    row = store.one("SELECT * FROM exceptions WHERE code='VENDOR_REJECTED_LINE'")
    assert row["order_id"] == "A" and row["owner"] == "support" and "PHOTO_UNREADABLE" in row["suggested_fix"]
    assert store.one("SELECT state FROM orders WHERE order_id='A'")["state"] == "held"


def test_a_fixed_photo_re_queues_the_line_under_a_new_key(tmp_path):
    res = {("A", "VENDOR_REJECTED_LINE"): {"order_id": "A", "code": "VENDOR_REJECTED_LINE", "action": "patch", "patch": {"lines.0.personalisation.1.photo_ref": "ph/0001/0002.png"}, "delay_hours": 4}}
    pipe, store, vendor = make(tmp_path, plan=BAD, resolutions=res)
    evs, _ = clean_order("A", qty=3)
    drive(pipe, evs, days=9)
    assert store.one("SELECT state FROM orders")["state"] == "shipped"
    assert vendor.jobs_per_key() == {"A:1:r2": 1}
    assert store.one("SELECT status FROM lines WHERE key='A:1:r1'")["status"] == "superseded"


def test_a_rejected_file_with_a_retryable_reason_goes_again(tmp_path):
    pipe, store, vendor = make(tmp_path, plan=plan(file_truncated_days=["2026-09-01"]))
    evs, _ = clean_order("A")
    drive(pipe, evs, days=2)
    assert vendor.submit_calls() == 2
    assert vendor.jobs_per_key() == {"A:1:r1": 1}
    assert store.one("SELECT COUNT(*) n FROM holding_log")["n"] == 0


# ---- the stand-in itself
def _line(c=None):
    c = c or cfg()
    d = payload(qty=2)
    return build_payload("O1", d, d["lines"][0], 1, c), c


def test_honouring_vendor_replays_a_repeated_key(tmp_path):
    p, c = _line()
    v = Vendor(tmp_path / "v.db", EMPTY_PLAN, c, "honours_keys", 1)
    r1 = v.submit("2026-09-01", [p], T0)
    r2 = v.submit("2026-09-01", [p], T0 + timedelta(hours=1))
    assert r1["lines"][0]["job_id"] == r2["lines"][0]["job_id"] and r2["lines"][0]["replay"] is True
    assert v.jobs_per_key() == {"O1:1:r1": 1}


def test_honouring_vendor_rejects_a_reused_key_with_a_different_payload(tmp_path):
    p, c = _line()
    v = Vendor(tmp_path / "v.db", EMPTY_PLAN, c, "honours_keys", 1)
    v.submit("2026-09-01", [p], T0)
    q = json.loads(json.dumps(p))
    q["badges"][0]["name_line"] = "Someone Else"
    r = v.submit("2026-09-01", [q], T0)
    assert r["lines"][0]["status"] == "rejected" and r["lines"][0]["reason"] == "KEY_REUSED_DIFFERENT_PAYLOAD"
    assert payload_hash(p) != payload_hash(q)


def test_ignoring_vendor_really_makes_a_second_job(tmp_path):
    p, c = _line()
    v = Vendor(tmp_path / "v.db", EMPTY_PLAN, c, "ignores_keys", 1)
    v.submit("2026-09-01", [p], T0)
    v.submit("2026-09-01", [p], T0)
    assert v.jobs_per_key() == {"O1:1:r1": 2}


def test_vendor_calls_fail_inside_the_window_and_work_outside(tmp_path):
    p, c = _line()
    v = Vendor(tmp_path / "v.db", plan(unreachable=[["2026-09-01T10:00:00", "2026-09-01T12:00:00"]]), c, "honours_keys", 1)
    for call in (lambda: v.submit("d", [p], datetime(2026, 9, 1, 11)), lambda: v.lookup(["x"], datetime(2026, 9, 1, 11)), lambda: v.updates(None, datetime(2026, 9, 1, 11)), lambda: v.list_jobs(datetime(2026, 9, 1, 11)), lambda: v.cancel("x", datetime(2026, 9, 1, 11))):
        with pytest.raises(VendorUnavailable):
            call()
    assert v.lookup(["x"], datetime(2026, 9, 1, 12)) == {}


def test_lost_response_creates_the_job_then_times_out(tmp_path):
    p, c = _line()
    v = Vendor(tmp_path / "v.db", plan(lost_response_days=["2026-09-01"]), c, "honours_keys", 1)
    with pytest.raises(VendorTimeout):
        v.submit("2026-09-01", [p], T0)
    assert v.jobs_per_key() == {"O1:1:r1": 1}


def test_cancel_is_refused_once_production_has_started(tmp_path):
    p, c = _line()
    v = Vendor(tmp_path / "v.db", EMPTY_PLAN, c, "honours_keys", 1)
    v.submit("2026-09-01", [p], T0)
    assert v.cancel("O1:1:r1", T0 + timedelta(hours=1))["result"] == "cancelled"
    v2 = Vendor(tmp_path / "v2.db", EMPTY_PLAN, c, "honours_keys", 1)
    v2.submit("2026-09-01", [p], T0)
    assert v2.cancel("O1:1:r1", T0 + timedelta(days=3))["result"] == "refused"


def test_vendor_is_deterministic_for_a_seed(tmp_path):
    p, c = _line()
    outs = []
    for n in ("a", "b"):
        v = Vendor(tmp_path / f"{n}.db", EMPTY_PLAN, c, "honours_keys", 7)
        v.submit("2026-09-01", [p], T0)
        outs.append(v.updates(None, T0 + timedelta(days=9)))
    assert outs[0] == outs[1]
