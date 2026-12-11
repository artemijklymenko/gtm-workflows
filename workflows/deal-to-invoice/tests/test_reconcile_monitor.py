from datetime import datetime, timedelta

from d2ilib.config import load_config
from d2ilib.monitor import Monitor
from d2ilib.reconcile import expected_from_invoices, reconcile, silent
from d2ilib.sender import Sender

T0 = datetime(2026, 6, 1, 6, 0)
CFG = load_config()


def inv(deal="D1", n=1, net="100.00", gross="119.00", cust="C1", key=None, number="INV-000001", **more):
    base = {"idempotency_key": key or f"{deal}:Q1:{n}", "deal_id": deal, "period_no": n, "customer_id": cust, "net": net, "gross": gross, "invoice_number": number,
            "vat": "19.00", "vat_rate": "19", "currency": "EUR", "legal_entity": "Acme GmbH", "vat_id": "DE123456789", "payment_terms_days": 30,
            "period_start": "2026-06-01", "period_end": "2026-06-30", "invoice_date": "2026-06-01", "due_date": "2026-07-01", "status": "issued"}
    base.update(more)
    return base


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


def test_amount_mismatch_has_no_tolerance_one_cent_is_a_finding():
    e = exp(inv())
    assert reconcile(e, [inv()], T0, CFG) == []
    assert kinds(reconcile(e, [inv(net="100.01")], T0, CFG)) == ["amount_mismatch"]
    assert kinds(reconcile(e, [inv(net="99.99")], T0, CFG)) == ["amount_mismatch"]
    assert kinds(reconcile(e, [inv(gross="118.99")], T0, CFG)) == ["amount_mismatch"]


def test_each_field_reconciliation_compares_is_caught_on_its_own():
    e = exp(inv(invoice_date=None), inv("D1", 2, invoice_date="2026-07-01", period_start="2026-07-01", period_end="2026-07-31", due_date="2026-07-31", number="INV-2"))
    ok2 = inv("D1", 2, invoice_date="2026-07-01", period_start="2026-07-01", period_end="2026-07-31", due_date="2026-07-31", number="INV-2")
    assert reconcile(e, [inv(), ok2], T0, CFG) == []
    cases = [({"currency": "USD"}, "currency_mismatch"), ({"vat_rate": "20"}, "amount_mismatch"), ({"vat": "20.00"}, "amount_mismatch"),
             ({"legal_entity": "Other GmbH"}, "field_mismatch"), ({"vat_id": "DE999999999"}, "field_mismatch"), ({"period_start": "2026-06-02"}, "field_mismatch"),
             ({"period_end": "2026-07-01"}, "field_mismatch"), ({"due_date": "2026-07-02"}, "field_mismatch"), ({"payment_terms_days": 45}, "field_mismatch")]
    for change, kind in cases:
        assert kinds(reconcile(e, [inv(**change), ok2], T0, CFG)) == [kind], change
    # the invoice date counts for a later period (it is known in advance), not for invoice 1 (it is the day of creation)
    assert kinds(reconcile(e, [inv(), inv("D1", 2, invoice_date="2026-07-02", period_start="2026-07-01", period_end="2026-07-31", due_date="2026-08-01", number="INV-2")], T0, CFG)) == ["field_mismatch"]
    assert reconcile(e, [inv(invoice_date="2026-06-09", due_date="2026-07-09"), ok2], T0, CFG) == []


def test_a_void_or_cancelled_invoice_counts_as_missing():
    e = exp(inv())
    for status in ("void", "cancelled"):
        f = reconcile(e, [inv(status=status)], T0, CFG)
        assert [(x.kind, x.queue_state) for x in f] == [("missing", "no_queue")] and "void" in f[0].detail
    assert reconcile(e, [inv(status="void"), inv(number="INV-9", key="manual-1")], T0, CFG) == []        # replaced by an active invoice
    assert kinds(reconcile(e, [inv(status="void"), inv(), inv(number="INV-9", key="m")], T0, CFG)) == ["duplicate"]     # the void one is not counted


def test_overlapping_errors_are_each_reported():
    e = exp(inv(), inv("D1", 2, number="INV-2"))
    two = reconcile(e, [inv(net="110.00"), inv("D1", 2, number="INV-2", cust="C9")], T0, CFG)
    assert [(x.kind, x.key) for x in two] == [("amount_mismatch", "D1:Q1:1"), ("wrong_customer", "D1:Q1:2")]
    # plus on one invoice and minus on another: the deal total is unchanged and both are still found
    pm = reconcile(e, [inv(net="110.00"), inv("D1", 2, number="INV-2", net="90.00")], T0, CFG)
    assert [(x.kind, x.key) for x in pm] == [("amount_mismatch", "D1:Q1:1"), ("amount_mismatch", "D1:Q1:2")]


def test_wrong_customer():
    assert kinds(reconcile(exp(inv()), [inv(cust="C9")], T0, CFG)) == ["wrong_customer"]


def test_invoice_without_deal_covers_unknown_and_not_ready_deals():
    f = reconcile(exp(inv()), [inv(), inv("D404", number="INV-5")], T0, CFG)
    assert kinds(f) == ["invoice_without_deal"] and f[0].deal_id == "D404"


def test_several_problems_on_one_invoice_are_all_reported():
    f = reconcile(exp(inv()), [inv(net="5.00", cust="C9", currency="EUR", legal_entity="X")], T0, CFG)
    assert kinds(f) == ["amount_mismatch", "field_mismatch", "wrong_customer"]


def test_a_wrong_builder_passes_reconciliation_and_only_the_oracle_catches_it(tmp_path, monkeypatch):
    """Reconciliation takes its expectation from the builder. If the builder is wrong, finance and the expectation agree. The oracle does not."""
    from decimal import Decimal

    import oracle

    from d2ilib import simulate as sim
    from d2ilib.config import fault_profile
    from d2ilib.money import D
    from d2ilib.simulate import deal_state, load_env, run_pipeline
    real = sim.build_invoices

    def wrong(deal_id, crm, store, cfg, close_date):
        invs = real(deal_id, crm, store, cfg, close_date)
        for i in invs:                                     # a wrong formula: every invoice is 3 percent too high
            net = D(i["net"]) * Decimal("1.03")
            net = net.quantize(Decimal("0.01"))
            vat = (net * D(i["vat_rate"]) / 100).quantize(Decimal("0.01"))
            i.update(net=str(net), vat=str(vat), gross=str(net + vat))
        return invs

    monkeypatch.setattr(sim, "build_invoices", wrong)
    cfg = load_config()
    crm, inp, sf = load_env(cfg)
    r = run_pipeline(cfg, crm, inp, sf, tmp_path, faults=fault_profile(cfg, []))
    found = reconcile(r.expected, r.finance.snapshot(), r.t_end, cfg, r.sender.queue_states())
    assert found == []                                     # reconciliation sees nothing wrong
    caught = invoiced = 0
    for d in r.recs:
        if deal_state(r, d) != "invoiced":
            continue
        invoiced += 1
        q = r.store.quote(r.recs[d].keys[0].split(":")[1])
        exact = oracle.exact_deal_net(r.store.lines(q["quote_id"]), int(q["term_months"]), q["quote_level_discount_pct"])
        got = sum((D(i["net"]) for i in r.finance.snapshot() if i["deal_id"] == d), Decimal(0))
        caught += abs(Decimal(exact.numerator) / Decimal(exact.denominator) - got) > Decimal("0.5")
    assert caught == invoiced == 35, (caught, invoiced)    # the oracle catches it on every invoiced deal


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
