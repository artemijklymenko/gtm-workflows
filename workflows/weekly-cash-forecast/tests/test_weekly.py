from datetime import timedelta
from decimal import Decimal

import pytest
from cashcast import forecast as fc
from cashcast import lateness, ledger, util, warning, weekly
from cashcast import worklist as wl
from cashcast.world import World
from test_forecast import FakeWorld

from helpers import d, inv_row, make_inputs

CFG = util.load_config()


class WL(FakeWorld):
    def __init__(self, health=None, churned=()):
        self.customers = {"C1": {"csm_id": "R9"}, "C2": {"csm_id": "R9"}, "C3": {"csm_id": "R9"}}
        self.h, self.ch = health or {}, set(churned)

    def churned_known(self, cid, cut):
        return cid in self.ch

    def latest_health(self, cid, cut):
        return self.h.get(cid)

    def usage_share(self, row):
        return row["u"] if row else None

    def days_late_90(self, row):
        return row["l"] if row else None


CONTRACTS = [["C1", "A1", "LOG_MM", "R9", "2024-01-01", 12, "quarterly", 30, "4000.00", "quote"],
             ["C2", "A2", "LOG_MM", "R9", "2024-01-01", 12, "quarterly", 30, "4000.00", "quote"],
             ["C3", "A3", "LOG_MM", "R9", "2024-01-01", 12, "quarterly", 30, "4000.00", "quote"]]


def settled_series(cust, start_n, lates, amount="1000.00"):
    invs, pays = [], []
    for i, late in enumerate(lates):
        n = start_n + i
        issue = d("2025-01-01") + timedelta(days=60 * i)
        due = issue + timedelta(days=30)
        invs.append(inv_row(n, cust=cust, start=issue.isoformat(), issue=issue.isoformat(), due=due.isoformat(), amount=amount))
        pays.append([f"P{n}", f"INV-{n:05d}", (due + timedelta(days=late)).isoformat(), amount])
    return invs, pays


# ageing -------------------------------------------------------------------------------------------------------

def test_ageing_buckets_sum_to_open_balance(tmp_path):
    cut = d("2025-12-01")
    dues = ["2025-12-01", "2025-11-30", "2025-11-01", "2025-10-31", "2025-10-02", "2025-10-01", "2025-09-01"]  # 0,1,30,31,60,61,91 days past due
    invs = [inv_row(i + 1, start=(d(x) - timedelta(days=30)).isoformat(), issue=(d(x) - timedelta(days=30)).isoformat(), due=x, amount="100.00") for i, x in enumerate(dues)]
    make_inputs(tmp_path, contracts=CONTRACTS[:1], invoices=invs)
    L = ledger.load_ledger(tmp_path)
    snap = L.snapshot(cut)
    rows = weekly.ageing(snap, cut, CFG["ageing_buckets"])
    assert [(lab, n) for lab, _, n in rows] == [("Current", 1), ("1-30", 2), ("31-60", 2), ("61-90", 1), ("90+", 1)]
    assert sum(a for _, a, _ in rows) == sum(s.balance for s in snap.values()) == Decimal("700.00")


def test_ageing_ignores_paid_invoices(tmp_path):
    invs = [inv_row(1, due="2025-10-01", issue="2025-09-01", start="2025-09-01", amount="100.00")]
    make_inputs(tmp_path, contracts=CONTRACTS[:1], invoices=invs, payments=[["P1", "INV-00001", "2025-10-05", "100.00"]])
    L = ledger.load_ledger(tmp_path)
    assert sum(a for _, a, _ in weekly.ageing(L.snapshot(d("2025-12-01")), d("2025-12-01"), CFG["ageing_buckets"])) == 0


# bridge -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cut", ["2026-02-02", "2026-05-18", "2026-09-07", "2026-11-30"])
@pytest.mark.parametrize("method", ["A", "B", "C"])
def test_bridge_closes_on_real_data(cut, method):
    L = ledger.load_ledger(util.BUILD / "inputs")
    W = World()
    cut = d(cut)
    cur = fc.build(L, W, CFG, cut, method)
    prev = fc.build(L, W, CFG, cut - timedelta(days=7), method)
    br = weekly.bridge(prev, cur, W)
    assert br["closes"]
    assert br["walk"][0][1] == prev.total() and br["walk"][-1][1] == cur.total()
    walk = br["walk"]
    assert sum(x for _, x in walk[:-1]) == cur.total()


def test_bridge_names_who_slipped_in_a_hand_case(tmp_path):
    invs = [inv_row(1, issue="2025-05-20", start="2025-05-20", due="2025-06-04", amount="800.00")]
    make_inputs(tmp_path, contracts=CONTRACTS[:1], invoices=invs)
    L = ledger.load_ledger(tmp_path)
    W = FakeWorld()
    prev = fc.build(L, W, CFG, d("2025-06-09"), "A")      # overdue: placed in week 1
    cur = fc.build(L, W, CFG, d("2025-06-16"), "A")        # still unpaid a week later: week 1 again
    br = weekly.bridge(prev, cur, W)
    assert br["closes"]
    assert br["week1"]["expected"] == Decimal("800.00") and br["week1"]["still_open"] == Decimal("800.00")
    assert br["who"]["slipped_in"][0][0] == "C1"


def test_bridge_calls_an_invoice_paid_since_last_monday_collected(tmp_path):
    invs = [inv_row(1, issue="2025-05-20", start="2025-05-20", due="2025-07-20", amount="800.00")]
    make_inputs(tmp_path, contracts=CONTRACTS[:1], invoices=invs, payments=[["P1", "INV-00001", "2025-06-10", "800.00"]])
    L = ledger.load_ledger(tmp_path)
    W = FakeWorld()
    prev = fc.build(L, W, CFG, d("2025-06-09"), "A")
    cur = fc.build(L, W, CFG, d("2025-06-16"), "A")
    br = weekly.bridge(prev, cur, W, L)
    assert br["closes"] and br["who"]["collected"][0][2] == Decimal("-800.00") and "gone" not in br["who"]
    assert br["received"] == Decimal("800.00")
    walk = dict(br["walk"])
    assert walk["Collected ahead of its forecast week"] == Decimal("-800.00") and walk["Written off or removed"] == Decimal("0.00")


def test_bridge_calls_a_written_off_invoice_removed_not_collected(tmp_path):
    invs = [inv_row(1, issue="2025-05-20", start="2025-05-20", due="2025-07-20", amount="800.00")]
    make_inputs(tmp_path, contracts=CONTRACTS[:1], invoices=invs, write_offs=[["INV-00001", "2025-06-10", "800.00"]])
    L = ledger.load_ledger(tmp_path)
    W = FakeWorld()
    prev = fc.build(L, W, CFG, d("2025-06-09"), "A")
    cur = fc.build(L, W, CFG, d("2025-06-16"), "A")
    br = weekly.bridge(prev, cur, W, L)
    assert br["closes"] and br["who"]["gone"][0][2] == Decimal("-800.00") and "collected" not in br["who"]
    assert br["received"] == Decimal("0.00")


# top late payers ----------------------------------------------------------------------------------------------

def test_top_late_payers_rank_by_own_lateness_and_need_history(tmp_path):
    i1, p1 = settled_series("C1", 1, [30, 30, 30, 30])
    i2, p2 = settled_series("C2", 10, [5, 5, 5, 5])
    i3, p3 = settled_series("C3", 20, [60, 60])           # too little history
    make_inputs(tmp_path, contracts=CONTRACTS, invoices=i1 + i2 + i3, payments=p1 + p2 + p3)
    L = ledger.load_ledger(tmp_path)
    cut = d("2026-01-01")
    snap = L.snapshot(cut)
    h = lateness.History(snap, lambda c: "LOG_MM", CFG)
    rows = weekly.top_late_payers(snap, h, WL(), cut, 5)
    assert [r["customer_id"] for r in rows] == ["C1", "C2"]


# worklist -----------------------------------------------------------------------------------------------------

def overdue_case(tmp_path, past=40, usual=3, disputed=False, amount="2000.00"):
    invs, pays = settled_series("C1", 1, [usual] * 4)
    cut = d("2026-01-01")
    due = cut - timedelta(days=past)
    invs.append(inv_row(9, issue=(due - timedelta(days=30)).isoformat(), start=(due - timedelta(days=30)).isoformat(), due=due.isoformat(), amount=amount))
    make_inputs(tmp_path, contracts=CONTRACTS, invoices=invs, payments=pays, disputes=[["INV-00009", (due + timedelta(days=5)).isoformat()]] if disputed else [])
    L = ledger.load_ledger(tmp_path)
    return L, cut


def build_wl(L, cut, world):
    snap = L.snapshot(cut)
    return wl.build(snap, lateness.History(snap, lambda c: "LOG_MM", CFG), world, CFG, cut)


def test_worklist_includes_later_than_pattern_and_names_the_reason(tmp_path):
    L, cut = overdue_case(tmp_path, past=20, usual=3)
    rows = build_wl(L, cut, WL())
    assert len(rows) == 1 and rows[0]["customer_id"] == "C1" and rows[0]["suggested_owner"] == "finance"
    assert "usual 3 days late" in rows[0]["reason"] and rows[0]["days_later_than_pattern"] == 17


def test_worklist_excludes_ordinary_lateness(tmp_path):
    L, cut = overdue_case(tmp_path, past=8, usual=6)
    assert build_wl(L, cut, WL()) == []


def test_worklist_excludes_just_due_invoices(tmp_path):
    L, cut = overdue_case(tmp_path, past=4, usual=-10)
    assert build_wl(L, cut, WL()) == []


def test_worklist_keeps_a_usual_late_payer_beyond_30_days(tmp_path):
    L, cut = overdue_case(tmp_path, past=34, usual=33)
    rows = build_wl(L, cut, WL())
    assert len(rows) == 1 and "in line with" in rows[0]["reason"]


def test_worklist_owner_is_csm_when_late_and_health_declines(tmp_path):
    L, cut = overdue_case(tmp_path, past=25, usual=3)
    assert build_wl(L, cut, WL({"C1": {"u": 0.6, "l": 0}}))[0]["suggested_owner"] == "csm"
    assert build_wl(L, cut, WL({"C1": {"u": 0.95, "l": 12}}))[0]["suggested_owner"] == "csm"
    assert build_wl(L, cut, WL({"C1": {"u": 0.95, "l": 0}}))[0]["suggested_owner"] == "finance"


def test_worklist_disputed_goes_to_csm_and_churned_to_finance(tmp_path):
    L, cut = overdue_case(tmp_path, past=12, usual=3, disputed=True)
    rows = build_wl(L, cut, WL())
    assert rows[0]["suggested_owner"] == "csm" and "disputed" in rows[0]["reason"]
    L2, cut2 = overdue_case(tmp_path / "b", past=12, usual=10)
    rows2 = build_wl(L2, cut2, WL(churned=["C1"]))
    assert rows2[0]["suggested_owner"] == "finance" and "churned" in rows2[0]["reason"]


def test_worklist_is_sorted_by_the_stated_score(tmp_path):
    i1, p1 = settled_series("C1", 1, [3] * 4)
    i2, p2 = settled_series("C2", 10, [3] * 4)
    cut = d("2026-01-01")
    due1, due2 = cut - timedelta(days=40), cut - timedelta(days=70)
    extra = [inv_row(30, cust="C1", issue=(due1 - timedelta(days=30)).isoformat(), start=(due1 - timedelta(days=30)).isoformat(), due=due1.isoformat(), amount="1000.00"),
             inv_row(31, cust="C2", issue=(due2 - timedelta(days=30)).isoformat(), start=(due2 - timedelta(days=30)).isoformat(), due=due2.isoformat(), amount="1000.00")]
    make_inputs(tmp_path, contracts=CONTRACTS, invoices=i1 + i2 + extra, payments=p1 + p2)
    L = ledger.load_ledger(tmp_path)
    rows = build_wl(L, cut, WL())
    assert [r["customer_id"] for r in rows] == ["C2", "C1"] and [r["rank"] for r in rows] == [1, 2]
    assert rows[0]["priority_score"] == pytest.approx(1000 * (1 + 67 / 30), abs=0.01)
    assert all(r["reason"] and r["suggested_owner"] in ("finance", "csm") for r in rows)


def test_worklist_every_qualifying_overdue_invoice_appears_on_real_data():
    L = ledger.load_ledger(util.BUILD / "inputs")
    W = World()
    cut = d("2026-11-30")
    snap = L.snapshot(cut)
    h = lateness.History(snap, W.segment, CFG)
    rows = wl.build(snap, h, W, CFG, cut)
    listed = {r["customer_id"] for r in rows}
    for cid in {s.invoice.customer_id for s in snap.values() if s.balance > 0 and (cut - s.invoice.due_date).days > 30}:
        assert cid in listed
    assert [r["priority_score"] for r in rows] == sorted((r["priority_score"] for r in rows), reverse=True)


# early warning ------------------------------------------------------------------------------------------------

def warn(tmp_path, lates, extra=None):
    invs, pays = settled_series("C1", 1, lates)
    make_inputs(tmp_path, contracts=CONTRACTS, invoices=invs + (extra or []), payments=pays)
    L = ledger.load_ledger(tmp_path)
    cut = d("2027-01-01")
    snap = L.snapshot(cut)
    return warning.flags(snap, lateness.History(snap, lambda c: "LOG_MM", CFG), CFG, cut)


def test_early_warning_flags_a_clearly_deteriorating_payer(tmp_path):
    f = warn(tmp_path, [2, 8, 15, 22, 30])
    assert f["C1"][0] == "trend" and f["C1"][1] >= 6


def test_early_warning_does_not_flag_a_steady_late_payer(tmp_path):
    assert warn(tmp_path, [30, 31, 29, 30, 32]) == {}
    assert warn(tmp_path / "b", [28, 33, 30, 29, 31, 30]) == {}


def test_early_warning_needs_four_settled_invoices(tmp_path):
    assert warn(tmp_path, [2, 12, 25]) == {}


def test_early_warning_ignores_a_payer_who_is_improving(tmp_path):
    assert warn(tmp_path, [30, 24, 18, 12, 6]) == {}


def test_early_warning_breach_flag_fires_when_overdue_far_beyond_history(tmp_path):
    cut = d("2027-01-01")
    due = cut - timedelta(days=60)
    extra = [inv_row(40, issue=(due - timedelta(days=30)).isoformat(), start=(due - timedelta(days=30)).isoformat(), due=due.isoformat(), amount="500.00")]
    f = warn(tmp_path, [4, 5, 3, 4], extra)
    assert f["C1"][0] == "breach"


def test_early_warning_skips_known_churned_customers(tmp_path):
    invs, pays = settled_series("C1", 1, [2, 8, 15, 22, 30])
    make_inputs(tmp_path, contracts=CONTRACTS, invoices=invs, payments=pays)
    L = ledger.load_ledger(tmp_path)
    cut = d("2027-01-01")
    snap = L.snapshot(cut)
    h = lateness.History(snap, lambda c: "LOG_MM", CFG)
    assert warning.flags(snap, h, CFG, cut, WL(churned=["C1"])) == {}


def test_early_warning_needs_a_late_latest_payment_not_only_a_rising_slope(tmp_path):
    # Rising by 2 days an invoice, but still paying early: nothing for customer success to act on.
    assert warn(tmp_path, [-10, -8, -6, -4, -2]) == {}
    assert "C1" in warn(tmp_path / "b", [3, 5, 7, 9, 11])
