from datetime import date
from decimal import Decimal

import pytest

import oracle
from d2ilib.builder import add_months, build_invoices, make_periods, totals, vat_for
from d2ilib.config import load_config
from d2ilib.crm import invoiceable_deals, load_crm
from d2ilib.gate import check_deal
from d2ilib.inputs import RecordStore, load_inputs
from d2ilib.money import D
from helpers import fresh, line


class FakeCrm:
    def __init__(self, country, quote, lines):
        self.quote_by_deal = {"D1": quote}
        self._country = country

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


def build(freq="annually", term="12", country="France", qd="0", prorate=None, close=date(2026, 3, 10), lines=None, cfg=None):
    c, b, q, l = fresh()
    cfg = cfg or c
    l = lines or l
    for ln in l:
        if ln["kind"] == "recurring":
            ln["billing_frequency"], ln["term_months"] = freq, term
    q["term_months"], q["quote_level_discount_pct"] = term, qd
    if prorate is not None:
        cfg["builder"]["prorate_first_period"] = {k: prorate for k in ("monthly", "quarterly", "annually")}
    return build_invoices("D1", FakeCrm(country, q, l), FakeStore(b, q, l), cfg, close)


def test_one_annual_invoice_with_one_time_line_and_reverse_charge():
    inv = build()
    assert len(inv) == 1
    assert inv[0]["net"] == "13200.00" and inv[0]["vat"] == "0.00" and inv[0]["gross"] == "13200.00" and inv[0]["tax_note"] == "reverse charge"
    assert inv[0]["period_start"] == "2026-03-15" and inv[0]["period_end"] == "2027-03-14"
    assert inv[0]["idempotency_key"] == "D1:Q1:1" and inv[0]["invoice_date"] is None


def test_domestic_customer_gets_the_domestic_rate():
    inv = build(country="Germany")
    assert inv[0]["vat_rate"] == "19" and inv[0]["vat"] == "2508.00" and inv[0]["gross"] == "15708.00"


def test_non_eu_customer_is_outside_scope():
    assert build(country="United Kingdom")[0]["tax_note"].startswith("outside scope")


def test_quarterly_with_proration_hand_computed():
    # service starts 2026-03-15. Calendar quarters. First stub is 17 days of the 90 in Q1 2026.
    inv = build(freq="quarterly", prorate=True)
    assert [i["period_start"] for i in inv] == ["2026-03-15", "2026-04-01", "2026-07-01", "2026-10-01", "2027-01-01"]
    assert [i["period_end"] for i in inv][-1] == "2027-03-14"
    first = {x["description"].split(" 2026")[0]: x["amount"] for x in inv[0]["lines"]}
    assert first["Platform"] == "56.67" and first["Analytics"] == "283.33" and first["Onboarding"] == "6000.00"
    assert inv[0]["net"] == "6340.00"
    assert inv[1]["net"] == "1800.00" and inv[3]["net"] == "1800.00"       # 300 + 1500
    assert inv[4]["net"] == "1460.00"                                        # remainder: 243.33 + 1216.67
    assert totals(inv)[0] == Decimal("13200.00")
    assert [i["invoice_date"] for i in inv] == [None, "2026-04-01", "2026-07-01", "2026-10-01", "2027-01-01"]


def test_quarterly_without_proration_anniversary_periods():
    inv = build(freq="quarterly", prorate=False)
    assert [i["period_start"] for i in inv] == ["2026-03-15", "2026-06-15", "2026-09-15", "2026-12-15"]
    assert [i["net"] for i in inv] == ["7800.00", "1800.00", "1800.00", "1800.00"]


def test_all_proration_off_gives_the_same_total():
    cfg = load_config()
    for f in cfg["builder"]["prorate_first_period"]:
        cfg["builder"]["prorate_first_period"][f] = False
    for freq in ("monthly", "quarterly", "annually"):
        assert totals(build(freq=freq, cfg=load_config(), prorate=False))[0] == Decimal("13200.00")


def test_monthly_remainder_goes_to_the_last_period_so_the_sum_is_exact():
    l = [line(1, "Platform", "recurring", "year", "100.00", 1, "100.00")]
    inv = build(freq="monthly", prorate=False, lines=l)
    nets = [i["net"] for i in inv]
    assert len(inv) == 12 and nets[:11] == ["8.33"] * 11 and nets[11] == "8.37"
    assert totals(inv)[0] == Decimal("100.00")


def test_term_shorter_than_billing_period_is_one_invoice():
    inv = build(freq="annually", term="1")
    assert len(inv) == 1
    assert inv[0]["net"] == "6600.00"        # 1200 / 12 + 6000 / 12 + 6000 one-time


def test_two_year_term_annual_billing():
    inv = build(freq="annually", term="24", prorate=False)
    assert [i["net"] for i in inv] == ["13200.00", "7200.00"]    # one-time on the first only


def test_quote_level_discount_is_carried_through():
    inv = build(qd="10")
    assert inv[0]["net"] == "11880.00"
    assert {x["description"].split(" 2026")[0]: x["amount"] for x in inv[0]["lines"]} == {"Platform": "1080.00", "Analytics": "5400.00", "Onboarding": "5400.00"}


def test_negative_credit_line_carries_through():
    l = [line(1, "Platform", "recurring", "year", "1000.00", 1, "1000.00"), line(2, "Service credit", "recurring", "year", "-400.00", 1, "-400.00")]
    inv = build(lines=l)
    assert inv[0]["net"] == "600.00"
    assert totals(build(freq="monthly", lines=[dict(x) for x in l]))[0] == Decimal("600.00")


def test_vat_for():
    cfg = load_config()
    assert vat_for("Germany", "", cfg)[0] == D("19")
    assert vat_for("France", "FR123456789", cfg) == (D("0"), "reverse charge")


def test_make_periods_edges():
    p, n = make_periods(date(2026, 1, 1), 12, 3, True)       # starts on a boundary: no stub
    assert len(p) == 4 and p[0] == (date(2026, 1, 1), date(2026, 4, 1))
    p, n = make_periods(date(2026, 1, 31), 3, 1, False)
    assert [a for a, b in p] == [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31)]
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)


# ---- the oracle -------------------------------------------------------------------------------------------------------

CASES = [(f, t, qd, pr, close) for f in ("monthly", "quarterly", "annually") for t in ("1", "12", "24", "36")
         for qd in ("0", "7") for pr in (True, False) for close in (date(2026, 3, 10), date(2026, 11, 24), date(2026, 1, 27))]


@pytest.mark.parametrize("freq,term,qd,pr,close", CASES)
def test_builder_matches_oracle_on_synthetic_cases(freq, term, qd, pr, close):
    cfg, b, q, l = fresh()
    inv = build(freq=freq, term=term, qd=qd, prorate=pr, close=close)
    exact = oracle.exact_deal_net(l, int(term), qd)
    n_lines = len(l)
    assert abs(Fraction_to_dec(exact) - totals(inv)[0]) <= Decimal("0.005") * n_lines
    p_nominal = {"monthly": 1, "quarterly": 3, "annually": 12}[freq]
    start = date.fromordinal(close.toordinal() + 5)
    if int(term) >= p_nominal and pr:
        want = oracle.calendar_periods(start, int(term), p_nominal)
        assert [(i["period_start"], i["period_end"]) for i in inv] == [(a.isoformat(), b_.isoformat()) for a, b_ in want]
        frac = oracle.first_stub_fraction(start, p_nominal)
        if frac != 1 and len(inv) > 1:
            rec = [x for x in inv[0]["lines"] if x["description"].startswith(("Platform", "Analytics"))]
            for x, ln in zip(rec, l[:2]):
                regular = oracle.Fraction(ln["line_value_eur"]) * p_nominal / 12 * (1 - oracle.Fraction(qd) / 100)
                assert abs(Fraction_to_dec(regular * frac) - D(x["amount"])) <= Decimal("0.0051")


def Fraction_to_dec(fr):
    return Decimal(fr.numerator) / Decimal(fr.denominator)


def test_builder_matches_oracle_on_every_ready_deal_in_the_shared_data():
    cfg = load_config()
    crm, inp = load_crm(cfg), load_inputs(cfg)
    store = RecordStore(crm, inp, cfg)
    checked = 0
    for did in invoiceable_deals(crm, cfg):
        for reason in {f.reason for f in check_deal(did, crm, store, cfg)}:
            store.fix(did, reason)         # corrected records, as after the fix queue
        assert check_deal(did, crm, store, cfg) == []
        q = store.quote(crm.quote_by_deal[did]["quote_id"])
        lines = store.lines(q["quote_id"])
        inv = build_invoices(did, crm, store, cfg, date.fromisoformat(crm.deals[did]["close_date"]))
        exact = oracle.exact_deal_net(lines, int(q["term_months"]), q["quote_level_discount_pct"])
        assert abs(Fraction_to_dec(exact) - totals(inv)[0]) <= Decimal("0.005") * len(lines), did
        # and against the quote's own stated total, which is rounded differently
        assert abs(D(q["total_contract_value_eur"]) - totals(inv)[0]) <= Decimal("0.05"), did
        checked += 1
    assert checked == 35
