from datetime import datetime, timedelta

from d2ilib.config import load_config
from d2ilib.monitor import Monitor
from d2ilib.reconcile import expected_from_invoices, reconcile, silent
from d2ilib.sender import Sender

T0 = datetime(2026, 6, 1, 6, 0)
CFG = load_config()


def inv(deal="D1", n=1, net="100.00", gross="119.00", cust="C1", key=None, number="INV-000001"):
    return {"idempotency_key": key or f"{deal}:Q1:{n}", "deal_id": deal, "period_no": n, "customer_id": cust, "net": net, "gross": gross, "invoice_number": number}


def exp(*invs, ready=T0 - timedelta(hours=20)):
    return expected_from_invoices(list(invs), ready)


def kinds(fs):
    return [f.kind for f in fs]


def test_clean_state_has_no_findings():
    e = exp(inv(), inv("D1", 2), inv("D2"))
    assert reconcile(e, [inv(), inv("D1", 2, number="INV-2"), inv("D2", number="INV-3")], T0, CFG) == []


def test_missing_after_grace_and_tagged_with_its_queue():
    e = exp(inv(), inv("D2"))
    f = reconcile(e, [inv()], T0, CFG, {"D2:Q1:1": "pending"})
    assert [(x.kind, x.key, x.queue_state) for x in f] == [("missing", "D2:Q1:1", "pending")]
    assert silent(f) == []
    f = reconcile(e, [inv()], T0, CFG)
    assert [x.queue_state for x in f] == ["no_queue"] and len(silent(f)) == 1


def test_missing_waits_for_the_grace_period():
    e = expected_from_invoices([inv()], T0 - timedelta(hours=11, minutes=59))
    assert reconcile(e, [], T0, CFG) == []
    e = expected_from_invoices([inv()], T0 - timedelta(hours=12))
    assert kinds(reconcile(e, [], T0, CFG)) == ["missing"]


def test_duplicate_even_when_the_second_has_a_different_key():
    f = reconcile(exp(inv()), [inv(), inv(key="manual-77", number="INV-9")], T0, CFG)
    assert kinds(f) == ["duplicate"]


def test_amount_mismatch_boundary_is_one_cent():
    e = exp(inv())
    assert reconcile(e, [inv(net="100.01")], T0, CFG) == []
    assert kinds(reconcile(e, [inv(net="100.02")], T0, CFG)) == ["amount_mismatch"]
    assert kinds(reconcile(e, [inv(gross="118.98")], T0, CFG)) == ["amount_mismatch"]


def test_wrong_customer():
    assert kinds(reconcile(exp(inv()), [inv(cust="C9")], T0, CFG)) == ["wrong_customer"]


def test_invoice_without_deal_covers_unknown_and_not_ready_deals():
    f = reconcile(exp(inv()), [inv(), inv("D404", number="INV-5")], T0, CFG)
    assert kinds(f) == ["invoice_without_deal"] and f[0].deal_id == "D404"


def test_several_problems_on_one_invoice_are_all_reported():
    f = reconcile(exp(inv()), [inv(net="5.00", cust="C9")], T0, CFG)
    assert kinds(f) == ["amount_mismatch", "wrong_customer"]


# ---- monitor ----

class FakeSender(Sender):
    def __init__(self, age=0.0, rate=0.0, calls=0):
        self._a, self._r, self._c = age, rate, calls

    def queue_age_minutes(self, now):
        return self._a

    def error_rate(self, now, w):
        return self._r, self._c


def gap(n, queue="no_queue"):
    from d2ilib.reconcile import Finding
    return [Finding("missing", f"k{i}", "D", "", queue) for i in range(n)]


def test_each_signal_fires_at_its_threshold_and_not_below():
    c = CFG["monitor"]
    m = Monitor(CFG)
    assert m.evaluate(T0, FakeSender(c["queue_age_minutes"] - 1), []) == {}
    assert m.evaluate(T0, FakeSender(c["queue_age_minutes"]), []) == {"queue_age": True}
    assert m.evaluate(T0, FakeSender(0, c["error_rate"], c["error_min_calls"] - 1), []) == {}
    assert m.evaluate(T0, FakeSender(0, c["error_rate"], c["error_min_calls"]), []) == {"error_rate": True}
    assert m.evaluate(T0, FakeSender(), gap(c["recon_gap_count"] - 1)) == {}
    assert m.evaluate(T0, FakeSender(), gap(c["recon_gap_count"])) == {"recon_gap": True}


def test_rejected_items_do_not_count_as_a_reconciliation_gap():
    assert Monitor(CFG).evaluate(T0, FakeSender(), gap(3, "dead_rejected")) == {}


def test_first_alert_is_remembered_and_first_after_finds_the_next():
    m = Monitor(CFG)
    m.evaluate(T0, FakeSender(500), [])
    m.evaluate(T0 + timedelta(hours=5), FakeSender(500), [])
    assert m.first_alert["queue_age"] == T0
    assert m.first_after("queue_age", T0 + timedelta(hours=1)) == T0 + timedelta(hours=5)
    assert m.first_after("error_rate", T0) is None


def test_thresholds_come_from_config():
    cfg = load_config()
    cfg["monitor"]["queue_age_minutes"] = 10
    assert Monitor(cfg).evaluate(T0, FakeSender(10), []) == {"queue_age": True}
