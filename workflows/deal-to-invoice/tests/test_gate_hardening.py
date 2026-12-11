"""Values that used to get through the gate and crash the builder, VAT ID normalisation, and the isolation of one deal's failure."""
import pytest

from d2ilib import simulate as sim
from d2ilib.builder import build_invoices
from d2ilib.config import fault_profile, load_config
from d2ilib.crm import invoiceable_deals
from d2ilib.gate import check_data, check_deal, normalise_vat_id, vat_id_well_formed, whole_number_within
from d2ilib.inputs import RecordStore
from d2ilib.simulate import check_invariants, deal_state, load_env, run_pipeline
from helpers import fresh


class FakeCrm:
    def __init__(self, country, quote):
        self.quote_by_deal, self._country = {"D1": quote}, country

    def customer_id(self, d):
        return "C1"

    def country(self, d):
        return self._country


class FakeStore:
    def __init__(self, billing, quote, lines):
        self.b, self.q, self.l = billing, quote, lines

    def billing(self, c):
        return self.b

    def quote(self, q):
        return self.q

    def lines(self, q):
        return self.l


def reasons(b, q, l, country="France", cfg=None):
    cfg = cfg or fresh()[0]
    return [f.reason for f in check_data("D1", country, b, q, l, cfg)]


@pytest.mark.parametrize("value", ["abc", "-5", "9999", "0", "12.5", "3 0", "1e2", "366", "+30", "30 days"])
def test_bad_payment_terms_fail_the_gate(value):
    _, b, q, l = fresh()
    q["payment_terms_days"] = value
    assert reasons(b, q, l) == ["invalid_payment_terms"]


@pytest.mark.parametrize("value", ["30", " 30 ", "1", "365", "045"])
def test_good_payment_terms_pass(value):
    _, b, q, l = fresh()
    q["payment_terms_days"] = value
    assert reasons(b, q, l) == []


def test_blank_payment_terms_keep_their_own_reason():
    _, b, q, l = fresh()
    q["payment_terms_days"] = ""
    assert reasons(b, q, l) == ["no_payment_terms"]


@pytest.mark.parametrize("value", ["abc", "0", "-3", "61", "12.5", "999"])
def test_bad_term_fails_the_gate_on_the_quote_and_on_a_line(value):
    _, b, q, l = fresh()
    q["term_months"] = value
    assert "invalid_term" in reasons(b, q, l)
    _, b, q, l = fresh()
    for ln in l:
        if ln["kind"] == "recurring":
            ln["term_months"] = value
    assert "invalid_term" in reasons(b, q, l)


def test_the_bounds_come_from_config():
    cfg = load_config()
    cfg["gate"]["payment_terms_days"] = {"min": 10, "max": 20}
    assert whole_number_within("15", cfg["gate"]["payment_terms_days"]) and not whole_number_within("30", cfg["gate"]["payment_terms_days"])
    _, b, q, l = fresh()
    assert reasons(b, q, l, cfg=cfg) == ["invalid_payment_terms"]      # the clean fixture has 30 days


def test_these_values_used_to_crash_the_builder_if_they_got_through():
    cfg, b, q, l = fresh()
    q["payment_terms_days"] = "abc"
    with pytest.raises(ValueError):
        build_invoices("D1", FakeCrm("France", q), FakeStore(b, q, l), cfg, __import__("datetime").date(2026, 3, 10))
    cfg, b, q, l = fresh()
    q["term_months"] = "0"
    for ln in l:
        ln["term_months"] = "0" if ln["kind"] == "recurring" else ""
    with pytest.raises(ArithmeticError):                 # decimal.InvalidOperation: division undefined
        build_invoices("D1", FakeCrm("France", q), FakeStore(b, q, l), cfg, __import__("datetime").date(2026, 3, 10))


# ---- VAT ID normalisation ----

@pytest.mark.parametrize("raw", ["FR123456789", "fr123456789", " FR 123 456 789 ", "fr 12345 6789", "FR 123456789", "Fr123456789\t"])
def test_vat_ids_are_normalised_before_the_format_check(raw):
    cfg, b, q, l = fresh()
    assert normalise_vat_id(raw) == "FR123456789" and vat_id_well_formed(raw, "France", cfg)
    b["vat_id"] = raw
    assert reasons(b, q, l) == []


def test_a_malformed_id_still_fails_after_normalising_and_the_detail_shows_the_normalised_value():
    cfg, b, q, l = fresh()
    b["vat_id"] = " fr 12 "
    f = check_data("D1", "France", b, q, l, cfg)
    assert [x.reason for x in f] == ["bad_vat_id_format"] and f[0].detail == "FR12"
    b["vat_id"] = "   "
    assert reasons(b, q, l) == ["no_vat_id"]
    b["vat_id"] = "DE123456789"
    assert reasons(b, q, l) == ["bad_vat_id_format"]


def test_the_invoice_carries_the_normalised_vat_id():
    cfg, b, q, l = fresh()
    b["vat_id"] = " fr 123 456 789 "
    inv = build_invoices("D1", FakeCrm("France", q), FakeStore(b, q, l), cfg, __import__("datetime").date(2026, 3, 10))
    assert {i["vat_id"] for i in inv} == {"FR123456789"} and inv[0]["tax_note"] == "reverse charge"


# ---- one deal's failure does not take down the batch ----

def test_a_deal_with_payment_terms_abc_goes_to_the_fix_queue_and_the_rest_continue(tmp_path):
    cfg = load_config()
    crm, inp, _ = load_env(cfg)
    victim = invoiceable_deals(crm, cfg)[3]
    qid = crm.quote_by_deal[victim]["quote_id"]

    def factory():
        st = RecordStore(crm, inp, cfg)
        st.quote(qid)["payment_terms_days"] = "abc"
        return st

    r = run_pipeline(cfg, crm, inp, factory, tmp_path, faults=fault_profile(cfg, []))
    assert "invalid_payment_terms" in r.recs[victim].reasons_at_close and deal_state(r, victim) == "fix_queue"
    row = next(x for x in r.fix_rows if x["deal_id"] == victim and x["reason"] == "invalid_payment_terms")
    assert row["owner_role"] == "sales_ops" and row["resolved_at"] is None and "abc" in row["detail"]
    others = [d for d in invoiceable_deals(crm, cfg) if d != victim]
    assert len(others) == 34 and all(deal_state(r, d) == "invoiced" for d in others)
    assert check_invariants(r) == []


def test_an_error_inside_the_builder_becomes_a_fix_row_and_the_batch_goes_on(tmp_path, monkeypatch):
    cfg = load_config()
    crm, inp, sf = load_env(cfg)
    st = RecordStore(crm, inp, cfg)
    victim = next(d for d in invoiceable_deals(crm, cfg) if not check_deal(d, crm, st, cfg))      # a deal that is ready at close
    real = sim.build_invoices

    def boom(deal_id, *a, **k):
        if deal_id == victim:
            raise ValueError("invalid literal for int() with base 10: 'abc'")
        return real(deal_id, *a, **k)

    monkeypatch.setattr(sim, "build_invoices", boom)
    r = run_pipeline(cfg, crm, inp, sf, tmp_path, faults=fault_profile(cfg, []))
    assert deal_state(r, victim) == "fix_queue" and not r.recs[victim].ready_at_close
    row = next(x for x in r.fix_rows if x["deal_id"] == victim and x["reason"] == "build_failed")
    assert row["owner_role"] == "sales_ops" and "ValueError" in row["detail"] and row["resolved_at"] is None
    assert r.recs[victim].keys == [] and not any(i["deal_id"] == victim for i in r.finance.snapshot())     # nothing half built
    invoiced = [d for d in r.recs if deal_state(r, d) == "invoiced"]
    assert len(invoiced) == 34 and check_invariants(r) == []


def test_an_error_inside_the_gate_becomes_a_fix_row_too(tmp_path, monkeypatch):
    cfg = load_config()
    crm, inp, sf = load_env(cfg)
    victim = invoiceable_deals(crm, cfg)[0]
    real = sim.check_deal

    def boom(deal_id, *a, **k):
        if deal_id == victim:
            raise KeyError("billing")
        return real(deal_id, *a, **k)

    monkeypatch.setattr(sim, "check_deal", boom)
    r = run_pipeline(cfg, crm, inp, sf, tmp_path, faults=fault_profile(cfg, []))
    assert [x["reason"] for x in r.fix_rows if x["deal_id"] == victim] == ["gate_error"] and deal_state(r, victim) == "fix_queue"
    assert sum(deal_state(r, d) == "invoiced" for d in r.recs) >= 30
