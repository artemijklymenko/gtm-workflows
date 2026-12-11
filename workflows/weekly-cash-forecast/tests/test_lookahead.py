"""No look-ahead: changing anything dated on or after a Monday must leave that Monday's forecast unchanged."""
import csv
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from cashcast import forecast as fc
from cashcast import ledger, util
from cashcast.world import World
from helpers import d

CFG = util.load_config()
CUTS = [d("2026-03-02"), d("2026-06-01"), d("2026-09-07")]


def fingerprint(L, W, cut, method):
    f = fc.build(L, W, CFG, cut, method)
    return [(ln.key, ln.category, ln.expected_date, ln.amount, ln.week) for ln in sorted(f.lines, key=lambda x: (x.key, x.invoice_id))]


@pytest.fixture(scope="module")
def baseline():
    L = ledger.load_ledger(util.BUILD / "inputs")
    W = World()
    return {(c, m): fingerprint(L, W, c, m) for c in CUTS for m in fc.METHODS}


def rewrite(src, dst, fn):
    rows = list(csv.DictReader(open(src)))
    head = list(rows[0].keys())
    rows = fn(rows)
    with open(dst, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def copy_inputs(tmp_path):
    dst = tmp_path / "inputs"
    shutil.copytree(util.BUILD / "inputs", dst)
    return dst


@pytest.mark.parametrize("cut", CUTS)
def test_changing_future_payments_changes_nothing(tmp_path, baseline, cut):
    dst = copy_inputs(tmp_path)

    def scramble(rows):
        out = []
        for r in rows:
            if r["payment_date"] >= cut.isoformat():
                r = dict(r, payment_date=(d(r["payment_date"]) + timedelta(days=45)).isoformat(), amount_eur="1.00")
            out.append(r)
        return out
    rewrite(util.BUILD / "inputs/payments.csv", dst / "payments.csv", scramble)
    L = ledger.load_ledger(dst)
    W = World()
    for m in fc.METHODS:
        assert fingerprint(L, W, cut, m) == baseline[(cut, m)]


@pytest.mark.parametrize("cut", CUTS)
def test_changing_future_invoices_disputes_and_writeoffs_changes_nothing(tmp_path, baseline, cut):
    dst = copy_inputs(tmp_path)
    rewrite(util.BUILD / "inputs/invoices.csv", dst / "invoices.csv",
            lambda rows: [dict(r, amount_eur="999999.00", due_date=(d(r["due_date"]) + timedelta(days=90)).isoformat()) if r["issue_date"] >= cut.isoformat() else r for r in rows])
    rewrite(util.BUILD / "inputs/disputes.csv", dst / "disputes.csv", lambda rows: [r for r in rows if r["opened_date"] < cut.isoformat()] + [dict(rows[-1], opened_date=(cut + timedelta(days=2)).isoformat())])
    rewrite(util.BUILD / "inputs/write_offs.csv", dst / "write_offs.csv", lambda rows: [dict(r, write_off_date=(cut + timedelta(days=3)).isoformat()) if r["write_off_date"] >= cut.isoformat() else r for r in rows])
    L = ledger.load_ledger(dst)
    W = World()
    for m in fc.METHODS:
        assert fingerprint(L, W, cut, m) == baseline[(cut, m)]


@pytest.mark.parametrize("cut", CUTS)
def test_changing_future_health_and_customer_events_changes_nothing(tmp_path, baseline, cut):
    data = tmp_path / "data"
    data.mkdir()
    src = util.ROOT / "data/out"
    for name in ("accounts.csv", "reps.csv"):
        shutil.copy(src / name, data / name)

    def health(rows):
        return [dict(r, active_seats="0", invoice_days_late_90d="99") if util.add_months(d(r["month"]), 1) > cut else r for r in rows]

    def cust(rows):
        out = []
        for r in rows:
            if r["churn_or_downgrade_date"] and r["churn_or_downgrade_date"] >= cut.isoformat():
                r = dict(r, status="active", churn_or_downgrade_date="", arr_current_eur=r["arr_booked_eur"])
            out.append(r)
        return out
    rewrite(src / "customer_health_inputs_monthly.csv", data / "customer_health_inputs_monthly.csv", health)
    rewrite(src / "customers.csv", data / "customers.csv", cust)
    L = ledger.load_ledger(util.BUILD / "inputs")
    W = World(data)
    for m in fc.METHODS:
        assert fingerprint(L, W, cut, m) == baseline[(cut, m)]


def test_a_payment_dated_on_the_monday_is_not_known_that_monday():
    L = ledger.load_ledger(util.BUILD / "inputs")
    some = next(p for lst in L.payments.values() for p in lst if p[0] > d("2026-02-01"))
    pay_date = some[0]
    iid = next(i for i, lst in L.payments.items() if some in lst)
    before = L.state(L.invoices[iid], pay_date)
    after = L.state(L.invoices[iid], pay_date + timedelta(days=1))
    assert before.paid < after.paid


def test_typical_lateness_uses_only_invoices_settled_before_the_cut():
    from cashcast.lateness import History
    L = ledger.load_ledger(util.BUILD / "inputs")
    W = World()
    cut = d("2026-06-01")
    h = History(L.snapshot(cut), W.segment, CFG)
    for cid, v in h.by_cust.items():
        assert all(settled < cut for _, _, settled, _ in v)


def test_the_check_is_not_vacuous_changing_past_rows_does_change_the_forecast(tmp_path, baseline):
    cut = CUTS[1]
    dst = copy_inputs(tmp_path)
    rewrite(util.BUILD / "inputs/payments.csv", dst / "payments.csv",
            lambda rows: [dict(r, payment_date=(d(r["payment_date"]) + timedelta(days=30)).isoformat()) if r["payment_date"] < cut.isoformat() else r for r in rows])
    L = ledger.load_ledger(dst)
    assert fingerprint(L, World(), cut, "B") != baseline[(cut, "B")]
