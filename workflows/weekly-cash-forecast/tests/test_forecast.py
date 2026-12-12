from datetime import timedelta
from decimal import Decimal

import pytest
from cashcast import forecast as fc
from cashcast import lateness, ledger, util
from cashcast.contracts import Contract, periods
from cashcast.world import World

from helpers import d, inv_row, make_inputs

CFG = util.load_config()
M = d("2025-06-02")


class FakeWorld:
    """No churn, no downgrade, no health: isolates the lateness rules."""
    def segment(self, cid):
        return "LOG_MM"

    def churned_known(self, cid, cut):
        return False

    def churn_date_known(self, cid, cut):
        return None

    def downgrade_known(self, cid, cut):
        return None

    def latest_health(self, cid, cut):
        return None

    def usage_share(self, row):
        return None

    def days_late_90(self, row):
        return None

    def name(self, cid):
        return cid


def history_ledger(tmp_path, lateness_days, amount="1000.00", open_due="2025-05-20", freq="monthly"):
    """One customer, monthly invoices, settled with the given lateness, plus one open invoice."""
    invs, pays = [], []
    for i, late in enumerate(lateness_days, start=1):
        issue = d("2025-01-01") + timedelta(days=31 * (i - 1))
        due = issue + timedelta(days=30)
        invs.append(inv_row(i, start=issue.isoformat(), issue=issue.isoformat(), due=due.isoformat(), amount=amount))
        pays.append([f"P{i}", f"INV-{i:05d}", (due + timedelta(days=late)).isoformat(), amount])
    n = len(lateness_days) + 1
    open_issue = (d(open_due) - timedelta(days=30)).isoformat()
    invs.append(inv_row(n, start=open_issue, issue=open_issue, due=open_due, amount=amount))
    contracts = [["C1", "A1", "LOG_MM", "R1", "2024-12-01", 1, freq, 30, "12000.00", "quote"]]
    make_inputs(tmp_path, contracts=contracts, invoices=invs, payments=pays)
    return ledger.load_ledger(tmp_path)


def open_line(f, inv):
    return next(ln for ln in f.lines if ln.invoice_id == inv)


def test_weighted_median_basic_and_recency():
    assert lateness.weighted_median([1, 2, 3], [1, 1, 1]) == 2
    assert lateness.weighted_median([1, 2], [1, 1]) == 1.5
    assert lateness.weighted_median([10, 0, 0], [0.4, 0.7, 1.0]) == 0
    assert lateness.weighted_median([0, 10, 10], [0.4, 0.7, 1.0]) == 10


def test_theil_sen_ignores_one_outlier():
    assert lateness.theil_sen([0, 4, 8, 12]) == 4
    assert lateness.theil_sen([0, 4, 8, 100, 16]) == 4


def test_method_a_is_due_date_and_overdue_goes_to_week_one(tmp_path):
    L = history_ledger(tmp_path, [5, 5, 5, 5], open_due="2025-05-20")  # 13 days past due on M
    f = fc.build(L, FakeWorld(), CFG, M, "A")
    ln = open_line(f, "INV-00005")
    assert ln.expected_date == M and ln.week == 1
    L2 = history_ledger(tmp_path / "x", [5, 5, 5, 5], open_due="2025-06-10")
    ln2 = open_line(fc.build(L2, FakeWorld(), CFG, M, "A"), "INV-00005")
    assert ln2.expected_date == d("2025-06-10") and ln2.week == 2


def test_method_b_is_due_date_plus_own_typical_lateness(tmp_path):
    L = history_ledger(tmp_path, [8, 8, 8, 8], open_due="2025-06-10")
    ln = open_line(fc.build(L, FakeWorld(), CFG, M, "B"), "INV-00005")
    assert ln.basis == "customer" and ln.expected_date == d("2025-06-10") + timedelta(days=8)


def test_method_b_ignores_one_disputed_outlier(tmp_path):
    L = history_ledger(tmp_path, [4, 5, 90, 4, 5], open_due="2025-07-01")
    ln = open_line(fc.build(L, FakeWorld(), CFG, d("2025-07-01") - timedelta(days=3), "B"), "INV-00006")
    assert ln.expected_date - d("2025-07-01") <= timedelta(days=6)


def test_method_b_overdue_beyond_pattern_is_placed_after_the_floor(tmp_path):
    L = history_ledger(tmp_path, [2, 2, 2, 2], open_due="2025-05-20")
    ln = open_line(fc.build(L, FakeWorld(), CFG, M, "B"), "INV-00005")
    assert ln.expected_date == M + timedelta(days=CFG["lateness"]["overdue_floor_days"])


def test_few_invoices_fall_back_to_segment_then_company(tmp_path):
    # Customer C1 has 4 invoices settled 10 days late, C2 has none. C2 takes the segment figure from C1's history.
    contracts = [["C1", "A1", "LOG_MM", "R1", "2024-12-01", 1, "monthly", 30, "12000.00", "quote"],
                 ["C2", "A2", "LOG_MM", "R1", "2025-04-01", 1, "monthly", 30, "12000.00", "quote"]]
    invs, pays = [], []
    for i in range(1, 11):
        issue = d("2025-01-01") + timedelta(days=10 * (i - 1))
        invs.append(inv_row(i, start=issue.isoformat(), issue=issue.isoformat(), amount="500.00"))
        pays.append([f"P{i}", f"INV-{i:05d}", (issue + timedelta(days=40)).isoformat(), "500.00"])
    invs.append(inv_row(11, cust="C2", start="2025-05-20", issue="2025-05-20", due="2025-06-19", amount="700.00"))
    make_inputs(tmp_path, contracts=contracts, invoices=invs, payments=pays)
    L = ledger.load_ledger(tmp_path)
    f = fc.build(L, FakeWorld(), CFG, M, "B")
    ln = open_line(f, "INV-00011")
    assert ln.basis == "segment" and ln.expected_date == d("2025-06-19") + timedelta(days=10)
    # with fewer segment invoices than the minimum the company figure applies
    cfg2 = {**CFG, "lateness": {**CFG["lateness"], "segment_min": 50}}
    assert open_line(fc.build(L, FakeWorld(), cfg2, M, "B"), "INV-00011").basis == "company"


def test_no_history_anywhere_means_zero_lateness(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1, issue="2025-05-20", start="2025-05-20")])
    L = ledger.load_ledger(tmp_path)
    ln = open_line(fc.build(L, FakeWorld(), CFG, M, "B"), "INV-00001")
    assert ln.basis == "none" and ln.expected_date == ln.due_date


def test_method_c_equals_b_without_a_trend(tmp_path):
    L = history_ledger(tmp_path, [6, 6, 6, 6, 6], open_due="2025-07-01")
    cut = d("2025-06-28")
    b, c = fc.build(L, FakeWorld(), CFG, cut, "B"), fc.build(L, FakeWorld(), CFG, cut, "C")
    assert open_line(b, "INV-00006").expected_date == open_line(c, "INV-00006").expected_date


def test_method_c_equals_b_with_too_few_invoices(tmp_path):
    L = history_ledger(tmp_path, [2, 8, 14], open_due="2025-07-01")
    cut = d("2025-06-28")
    assert open_line(fc.build(L, FakeWorld(), CFG, cut, "B"), "INV-00004").expected_date == open_line(fc.build(L, FakeWorld(), CFG, cut, "C"), "INV-00004").expected_date


def test_method_c_is_later_for_a_customer_getting_later(tmp_path):
    L = history_ledger(tmp_path, [2, 7, 12, 17, 22], open_due="2025-07-01")
    cut = d("2025-06-28")
    b, c = open_line(fc.build(L, FakeWorld(), CFG, cut, "B"), "INV-00006"), open_line(fc.build(L, FakeWorld(), CFG, cut, "C"), "INV-00006")
    assert c.expected_date - b.expected_date == timedelta(days=15)  # slope 5 days per invoice times 3 steps


def test_trend_is_capped(tmp_path):
    L = history_ledger(tmp_path, [0, 20, 40, 60, 80], open_due="2025-07-01")
    h = lateness.History(L.snapshot(d("2025-07-30")), lambda c: "LOG_MM", CFG)
    assert h.trend("C1") == CFG["trend"]["cap_days"]


def test_unknown_method_is_refused(tmp_path):
    L = history_ledger(tmp_path, [5, 5, 5, 5])
    with pytest.raises(ValueError):
        fc.build(L, FakeWorld(), CFG, M, "Z")


def test_every_open_balance_lands_in_exactly_one_category_and_week(tmp_path):
    L = history_ledger(tmp_path, [5, 5, 5, 5], open_due="2025-06-10")
    f = fc.build(L, FakeWorld(), CFG, M, "B")
    keys = [ln.key for ln in f.lines]
    assert len(keys) == len(set(keys))
    snap = L.snapshot(M)
    open_ids = {i for i, s in snap.items() if s.balance > 0}
    assert {ln.invoice_id for ln in f.lines if ln.invoice_id} == open_ids
    assert all(ln.category in fc.CATEGORIES and (ln.week is None or 1 <= ln.week <= 13) for ln in f.lines)


def test_weekly_totals_add_up_to_the_lines_in_decimal(tmp_path):
    L = history_ledger(tmp_path, [5, 5, 5, 5], amount="333.33", open_due="2025-06-10")
    f = fc.build(L, FakeWorld(), CFG, M, "B")
    by = f.by_week()
    assert sum(sum(v, Decimal("0")) for v in by.values()) == sum((ln.amount for ln in f.lines if ln.week), Decimal("0")) == f.total()
    assert f.cumulative()[-1] == f.total()


def test_at_risk_rules_weight_and_placement(tmp_path):
    L = history_ledger(tmp_path, [5, 5, 5, 5], open_due="2025-03-01")  # 93 days past due
    for m in "ABC":
        ln = open_line(fc.build(L, FakeWorld(), CFG, M, m), "INV-00005")
        assert ln.category == "invoiced_at_risk" and ln.amount == Decimal("500.00") and ln.expected_date == M + timedelta(days=28)


def test_disputed_invoice_is_at_risk_only_after_the_dispute_opens(tmp_path):
    invs = [inv_row(1, issue="2025-05-20", start="2025-05-20", due="2025-06-19")]
    make_inputs(tmp_path, invoices=invs, disputes=[["INV-00001", "2025-06-10"]])
    L = ledger.load_ledger(tmp_path)
    assert open_line(fc.build(L, FakeWorld(), CFG, d("2025-06-09"), "B"), "INV-00001").category == "invoiced_expected"
    assert open_line(fc.build(L, FakeWorld(), CFG, d("2025-06-16"), "B"), "INV-00001").category == "invoiced_at_risk"


def test_partial_payment_forecasts_the_balance_only(tmp_path):
    invs = [inv_row(1, issue="2025-05-20", start="2025-05-20", due="2025-06-19")]
    make_inputs(tmp_path, invoices=invs, payments=[["P1", "INV-00001", "2025-06-01", "600.00"]])
    L = ledger.load_ledger(tmp_path)
    assert open_line(fc.build(L, FakeWorld(), CFG, M, "A"), "INV-00001").amount == Decimal("400.00")


def test_scheduled_instalments_and_renewal_weighting(tmp_path):
    contracts = [["C1", "A1", "LOG_MM", "R1", "2024-09-15", 12, "quarterly", 30, "12000.00", "quote"]]
    make_inputs(tmp_path, contracts=contracts)
    L = ledger.load_ledger(tmp_path)
    f = fc.build(L, FakeWorld(), CFG, M, "A")
    sched = [ln for ln in f.lines if ln.category == "scheduled"]
    ren = [ln for ln in f.lines if ln.category == "renewal"]
    assert sched
    assert all(ln.amount == Decimal("3000.00") for ln in sched + ren)
    flat = fc.build(L, FakeWorld(), CFG, d("2025-08-18"), "A", renewal_weighting=False)
    assert all(ln.weight == 1 for ln in flat.lines if ln.category == "renewal")


def test_renewal_is_weighted_by_the_stated_rule(tmp_path):
    contracts = [["C1", "A1", "LOG_MM", "R1", "2024-09-15", 12, "annually", 30, "12000.00", "quote"]]
    make_inputs(tmp_path, contracts=contracts)
    L = ledger.load_ledger(tmp_path)
    f = fc.build(L, FakeWorld(), CFG, d("2025-08-18"), "A")
    ren = [ln for ln in f.lines if ln.category == "renewal"]
    assert len(ren) == 1 and ren[0].weight == Decimal("0.92") and ren[0].amount == Decimal("11040.00")


class HealthWorld(FakeWorld):
    def __init__(self, usage, late, churned=False, downgraded=False):
        self.u, self.l, self.c, self.dg = usage, late, churned, downgraded

    def churned_known(self, cid, cut):
        return self.c

    def downgrade_known(self, cid, cut):
        return (d("2025-01-01"), Decimal("1000")) if self.dg else None

    def latest_health(self, cid, cut):
        return {"x": 1}

    def usage_share(self, row):
        return self.u

    def days_late_90(self, row):
        return self.l


@pytest.mark.parametrize("usage,late,expected", [(0.9, 0, "0.92"), (0.7, 0, "0.82"), (0.5, 0, "0.67"), (0.9, 6, "0.82"), (0.9, 20, "0.67"), (0.5, 20, "0.42")])
def test_renewal_likelihood_rule(usage, late, expected):
    p, _ = fc.renewal_likelihood(HealthWorld(usage, late), "C1", M, CFG)
    assert p == Decimal(expected)


def test_renewal_likelihood_floor_churn_and_downgrade():
    low = {**CFG, "renewal": {**CFG["renewal"], "base": 0.4}}
    assert fc.renewal_likelihood(HealthWorld(0.1, 90), "C1", M, low)[0] == Decimal("0.10")
    assert fc.renewal_likelihood(HealthWorld(0.9, 0, churned=True), "C1", M, CFG)[0] == 0
    assert fc.renewal_likelihood(HealthWorld(0.9, 0, downgraded=True), "C1", M, CFG)[0] == Decimal("0.75")


def test_known_churn_stops_future_invoices_and_makes_open_ones_at_risk(tmp_path):
    contracts = [["C1", "A1", "LOG_MM", "R1", "2024-09-15", 12, "quarterly", 30, "12000.00", "quote"]]
    invs = [inv_row(1, start="2025-05-15", issue="2025-05-15", due="2025-06-14", amount="3000.00")]
    make_inputs(tmp_path, contracts=contracts, invoices=invs)
    L = ledger.load_ledger(tmp_path)
    w = HealthWorld(0.9, 0, churned=True)
    w.churn_date_known = lambda cid, cut: d("2025-05-15")
    f = fc.build(L, w, CFG, M, "B")
    assert [ln.category for ln in f.lines] == ["invoiced_at_risk"]


def test_contract_periods_kinds_and_month_end_clamp():
    c = Contract("C1", "A1", "LOG_MM", "R1", d("2024-01-31"), 24, "quarterly", 30, Decimal("4000.00"))
    ps = periods(c, d("2026-02-01"))
    assert [p.kind for p in ps][:2] == ["initial", "instalment"] and ps[1].period_start == d("2024-04-30")
    assert [p.kind for p in ps if p.kind == "renewal"] and ps[8].kind == "renewal" and ps[8].period_start == d("2026-01-31")
    assert all(p.amount == Decimal("1000.00") for p in ps)


def test_real_data_forecast_runs_for_all_methods():
    L = ledger.load_ledger(util.BUILD / "inputs")
    W = World()
    cuts = [d("2026-03-02"), d("2026-11-30")]
    for cut in cuts:
        totals = {m: fc.build(L, W, CFG, cut, m).total() for m in fc.METHODS}
        assert all(t > 0 for t in totals.values())


def typical_for(tmp_path, lates, **lateness_cfg):
    L = history_ledger(tmp_path, lates)
    cfg = {**CFG, "lateness": {**CFG["lateness"], **lateness_cfg}}
    cut = d("2026-01-01")
    return lateness.History(L.snapshot(cut), FakeWorld().segment, cfg).typical("C1")


def test_typical_lateness_weights_recent_invoices_more(tmp_path):
    assert typical_for(tmp_path / "a", [50, 50, 50, 0, 0], decay=0.5, history_invoices=5, min_history=3) == (0.0, "customer")
    assert typical_for(tmp_path / "b", [0, 0, 0, 50, 50], decay=0.5, history_invoices=5, min_history=3) == (50.0, "customer")


def test_typical_lateness_uses_only_the_configured_number_of_recent_invoices(tmp_path):
    lates = [0, 0, 0, 0, 50, 50, 50]
    assert typical_for(tmp_path / "a", lates, decay=1.0, history_invoices=3)[0] == 50.0
    assert typical_for(tmp_path / "b", lates, decay=1.0, history_invoices=7)[0] == 0.0
