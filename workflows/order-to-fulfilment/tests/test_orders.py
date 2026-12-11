import json
from datetime import timedelta

from helpers import T0, clean_order, drive, ev, make, paid, payload


def states(store, oid="O1"):
    return [r["to_state"] for r in store.q("SELECT to_state FROM transitions WHERE order_id=? ORDER BY id", (oid,))]


def test_clean_order_goes_from_payment_to_shipped_with_no_exception(tmp_path):
    pipe, store, vendor = make(tmp_path)
    evs, p = clean_order("O1")
    drive(pipe, evs, days=9)
    assert states(store) == ["received", "awaiting_payment", "validated", "queued", "submitted", "in_production", "shipped"]
    assert store.one("SELECT COUNT(*) n FROM exceptions")["n"] == 0
    assert vendor.jobs_per_key() == {"O1:1:r1": 1}
    kinds = [r["kind"] for r in store.q("SELECT kind FROM notifications ORDER BY at")]
    assert kinds[0] == "order_confirmed" and kinds[-1] == "shipped" and "in_production" in kinds


def test_payment_not_captured_opens_an_exception(tmp_path):
    pipe, store, _ = make(tmp_path)
    drive(pipe, [ev("O1", "order_created", T0, payload())], days=3)
    row = store.one("SELECT * FROM exceptions")
    assert row["code"] == "PAYMENT_NOT_CAPTURED" and row["owner"] == "finance" and row["blocking"] == 0
    assert store.one("SELECT state FROM orders")["state"] == "awaiting_payment"
    assert row["opened_at"] >= "2026-09-03T09:00:00"


def test_no_exception_before_the_payment_wait_is_over(tmp_path):
    pipe, store, _ = make(tmp_path)
    drive(pipe, [ev("O1", "order_created", T0, payload())], days=1)
    assert store.one("SELECT COUNT(*) n FROM exceptions")["n"] == 0


def test_payment_after_the_flag_clears_it_and_the_order_proceeds(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0 + timedelta(hours=60), p["total_eur"])], days=9)
    row = store.one("SELECT * FROM exceptions")
    assert row["status"] == "resolved" and "payment arrived" in row["resolution"]
    assert store.one("SELECT state FROM orders")["state"] == "shipped"


def fix_res(patch, delay=5, action="patch", code="ADDR_POSTCODE_MISSING"):
    return {("O1", code): {"order_id": "O1", "code": code, "action": action, "patch": patch, "delay_hours": delay}}


def test_a_person_fixing_the_data_releases_the_held_order(tmp_path):
    pipe, store, _ = make(tmp_path, resolutions=fix_res({"ship_to.postcode": "20095"}))
    p = payload()
    p["ship_to"]["postcode"] = ""
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0, p["total_eur"])], days=10)
    assert store.one("SELECT state FROM orders")["state"] == "shipped"
    row = store.one("SELECT * FROM exceptions")
    assert row["status"] == "resolved" and row["resolution"].startswith("condition cleared")
    assert "held" in states(store)


def test_a_person_cancelling_ends_the_order_and_closes_its_exceptions(tmp_path):
    pipe, store, _ = make(tmp_path, resolutions=fix_res({}, action="cancel"))
    p = payload()
    p["ship_to"]["postcode"] = ""
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0, p["total_eur"])], days=2)
    assert store.one("SELECT state FROM orders")["state"] == "cancelled"
    assert store.one("SELECT status FROM exceptions")["status"] == "resolved"


def test_a_silent_customer_leaves_the_exception_open(tmp_path):
    pipe, store, _ = make(tmp_path, resolutions=fix_res({}, action="silent"))
    p = payload()
    p["ship_to"]["postcode"] = ""
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0, p["total_eur"])], days=6)
    assert store.one("SELECT status FROM exceptions")["status"] == "open"
    assert store.one("SELECT state FROM orders")["state"] == "held"


def test_a_false_alarm_has_no_resolution_and_stays_open(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    p["ship_to"]["postcode"] = ""
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0, p["total_eur"])], days=8)
    assert store.one("SELECT status FROM exceptions")["status"] == "open"


def test_cancel_before_the_cut_off_never_reaches_the_vendor(tmp_path):
    pipe, store, vendor = make(tmp_path)
    evs, p = clean_order("O1")
    evs.append(ev("O1", "order_cancelled", T0 + timedelta(hours=1), {}))
    drive(pipe, evs, days=3)
    assert store.one("SELECT state FROM orders")["state"] == "cancelled"
    assert vendor.jobs_per_key() == {}
    assert store.one("SELECT status FROM lines")["status"] == "cancelled"
    assert "cancelled" in [r["kind"] for r in store.q("SELECT kind FROM notifications")]


def test_edit_before_the_cut_off_re_keys_the_line(tmp_path):
    pipe, store, vendor = make(tmp_path)
    evs, p = clean_order("O1")
    evs.append(ev("O1", "order_edited", T0 + timedelta(hours=1), {"rev": 2, "changes": {"lines.0.personalisation.0.staff_no": "99999"}}))
    drive(pipe, evs, days=2)
    assert vendor.jobs_per_key() == {"O1:1:r2": 1}
    assert {r["key"]: r["status"] for r in store.q("SELECT key, status FROM lines") if r["key"].endswith("r1")} == {"O1:1:r1": "superseded"}


def test_edit_that_breaks_a_queued_order_holds_it(tmp_path):
    pipe, store, vendor = make(tmp_path)
    evs, p = clean_order("O1")
    evs.append(ev("O1", "order_edited", T0 + timedelta(hours=1), {"rev": 2, "changes": {"ship_to.postcode": ""}}))
    drive(pipe, evs, days=2)
    assert store.one("SELECT state FROM orders")["state"] == "held"
    assert vendor.jobs_per_key() == {}


def test_edit_after_submission_opens_an_exception_and_leaves_the_vendor_copy_alone(tmp_path):
    pipe, store, vendor = make(tmp_path)
    evs, p = clean_order("O1")
    evs.append(ev("O1", "order_edited", T0 + timedelta(days=2), {"rev": 2, "changes": {"ship_to.city": "Kiel"}}))
    drive(pipe, evs, days=4)
    row = store.one("SELECT * FROM exceptions WHERE code='EDIT_AFTER_SUBMISSION'")
    assert row and row["blocking"] == 0 and row["owner"] == "support"
    assert vendor.jobs_per_key() == {"O1:1:r1": 1}
    line = store.one("SELECT payload FROM lines")
    assert json.loads(line["payload"])["ship_to"]["city"] == "Hamburg"


def test_cancel_soon_after_submission_is_accepted_by_the_vendor(tmp_path):
    pipe, store, vendor = make(tmp_path)
    evs, p = clean_order("O1")
    evs.append(ev("O1", "order_cancelled", T0 + timedelta(hours=6), {}))
    drive(pipe, evs, days=3)
    assert store.one("SELECT state FROM orders")["state"] == "cancelled"
    assert [r["status"] for r in vendor.db.execute("SELECT status FROM jobs")] == ["cancelled"]


def test_cancel_too_late_opens_a_finance_exception_and_the_order_carries_on(tmp_path):
    pipe, store, vendor = make(tmp_path)
    evs, p = clean_order("O1")
    evs.append(ev("O1", "order_cancelled", T0 + timedelta(days=2), {}))
    drive(pipe, evs, days=9)
    row = store.one("SELECT * FROM exceptions WHERE code='CANCEL_TOO_LATE'")
    assert row and row["owner"] == "finance"
    assert store.one("SELECT state FROM orders")["state"] == "shipped"


def test_double_payment_does_not_block_the_order(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0 + timedelta(minutes=5), p["total_eur"], pid="P1"), paid("O1", T0 + timedelta(minutes=9), p["total_eur"], pid="P2")], days=9)
    row = store.one("SELECT * FROM exceptions WHERE code='DOUBLE_PAYMENT'")
    assert row and row["blocking"] == 0 and row["owner"] == "finance"
    assert store.one("SELECT state FROM orders")["state"] == "shipped"


def test_safe_fixes_are_logged_and_do_not_hold_the_order(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    p["ship_to"]["country"] = "Deutschland"
    p["ship_to"]["city"] = " Hamburg "
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0, p["total_eur"])], days=2)
    rules = sorted(r["rule"] for r in store.q("SELECT rule FROM fixes"))
    assert rules == ["normalise_country", "trim_whitespace"]
    assert store.one("SELECT autofixed FROM orders")["autofixed"] == 1
    assert store.one("SELECT COUNT(*) n FROM exceptions")["n"] == 0
    assert json.loads(store.one("SELECT payload FROM lines")["payload"])["ship_to"]["country"] == "Germany"


def test_stock_is_reserved_in_order(tmp_path):
    pipe, store, _ = make(tmp_path, stock={"TERM-W1": [("2026-01-01", 5)]})
    a, b = payload(qty=1, terminals=3), payload(qty=1, terminals=3)
    drive(pipe, [ev("A", "order_created", T0, a), paid("A", T0, a["total_eur"]), ev("B", "order_created", T0 + timedelta(minutes=30), b), paid("B", T0 + timedelta(minutes=31), b["total_eur"])], days=1)
    assert store.one("SELECT state FROM orders WHERE order_id='A'")["state"] != "held"
    assert store.one("SELECT code FROM exceptions WHERE order_id='B'")["code"] == "OUT_OF_STOCK"


def test_cancelling_an_order_returns_its_stock(tmp_path):
    pipe, store, _ = make(tmp_path, stock={"TERM-W1": [("2026-01-01", 5)]})
    a, b = payload(qty=1, terminals=3), payload(qty=1, terminals=3)
    drive(pipe, [ev("A", "order_created", T0, a), paid("A", T0, a["total_eur"]), ev("A", "order_cancelled", T0 + timedelta(minutes=20), {}), ev("B", "order_created", T0 + timedelta(minutes=30), b), paid("B", T0 + timedelta(minutes=31), b["total_eur"])], days=1)
    assert store.one("SELECT COUNT(*) n FROM exceptions")["n"] == 0


def test_a_stock_override_from_support_lets_the_order_through(tmp_path):
    res = {("A", "OUT_OF_STOCK"): {"order_id": "A", "code": "OUT_OF_STOCK", "action": "stock_override", "patch": {}, "delay_hours": 3}}
    pipe, store, _ = make(tmp_path, stock={"TERM-W1": [("2026-01-01", 0)]}, resolutions=res)
    a = payload(qty=1, terminals=3)
    drive(pipe, [ev("A", "order_created", T0, a), paid("A", T0, a["total_eur"])], days=3)
    assert store.one("SELECT state FROM orders")["state"] in ("queued", "submitted", "in_production")


def test_unknown_account_is_advisory_and_the_order_proceeds(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload(account="A9999")
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0, p["total_eur"])], days=3)
    row = store.one("SELECT * FROM exceptions")
    assert row["code"] == "ACCOUNT_NOT_FOUND" and row["blocking"] == 0
    assert store.one("SELECT state FROM orders")["state"] in ("submitted", "in_production", "queued", "part_shipped", "shipped")


def test_customer_info_needed_message_is_written_once_per_problem(tmp_path):
    pipe, store, _ = make(tmp_path)
    p = payload()
    p["ship_to"]["postcode"] = ""
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0, p["total_eur"]), ev("O1", "order_edited", T0 + timedelta(hours=1), {"rev": 2, "changes": {"ship_to.city": "Kiel"}})], days=2)
    assert store.one("SELECT COUNT(*) n FROM notifications WHERE kind='info_needed'")["n"] == 1


def test_a_person_closing_an_unfulfillable_order_sets_it_to_failed(tmp_path):
    res = {("O1", "COUNTRY_NOT_SHIPPED"): {"order_id": "O1", "code": "COUNTRY_NOT_SHIPPED", "action": "fail", "patch": {}, "delay_hours": 2}}
    pipe, store, vendor = make(tmp_path, resolutions=res)
    p = payload(country="Brazil")
    drive(pipe, [ev("O1", "order_created", T0, p), paid("O1", T0, p["total_eur"])], days=2)
    assert store.one("SELECT state FROM orders")["state"] == "failed"
    assert store.one("SELECT status FROM exceptions WHERE code='COUNTRY_NOT_SHIPPED'")["status"] == "resolved"
    assert "order_failed" in [r["kind"] for r in store.q("SELECT kind FROM notifications")]
    assert vendor.jobs_per_key() == {}
