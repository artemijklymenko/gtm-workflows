from decimal import Decimal

import pytest
from cashcast import ledger

from helpers import d, inv_row, make_inputs


def test_missing_file_names_the_file(tmp_path):
    make_inputs(tmp_path)
    (tmp_path / "payments.csv").unlink()
    with pytest.raises(ledger.InputError, match="payments.csv"):
        ledger.load_ledger(tmp_path)


def test_empty_files_load(tmp_path):
    make_inputs(tmp_path)
    L = ledger.load_ledger(tmp_path)
    assert len(L.invoices) == 0 and L.quarantine == []
    assert ledger.reconcile(L.snapshot(d("2026-01-05")))["issued"] == 0


def test_missing_column_is_a_clear_error(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1)])
    (tmp_path / "invoices.csv").write_text("invoice_id,customer_id\nINV-1,C1\n")
    with pytest.raises(ledger.InputError, match="missing column"):
        ledger.load_ledger(tmp_path)


@pytest.mark.parametrize("row,reason", [
    (inv_row(2, amount="abc"), "bad invoice row"),
    (inv_row(2, amount="-5"), "must be positive"),
    (inv_row(2, cust="C9"), "unknown customer"),
    (inv_row(2, issue="2025-13-40", due="2025-12-01"), "bad invoice row"),
    (inv_row(2, issue="2025-03-01", due="2025-02-01"), "due date before issue"),
])
def test_bad_invoice_rows_are_quarantined(tmp_path, row, reason):
    make_inputs(tmp_path, invoices=[inv_row(1), row])
    L = ledger.load_ledger(tmp_path)
    assert list(L.invoices) == ["INV-00001"]
    assert len(L.quarantine) == 1 and reason in L.quarantine[0][2]


def test_duplicate_invoice_keeps_first(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1, amount="1000.00"), inv_row(1, amount="2000.00")])
    L = ledger.load_ledger(tmp_path)
    assert L.invoices["INV-00001"].amount == Decimal("1000.00")
    assert "duplicate invoice" in L.quarantine[0][2]


def test_duplicate_payment_is_not_counted_twice(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1)], payments=[["P1", "INV-00001", "2025-02-01", "400.00"], ["P1", "INV-00001", "2025-02-01", "400.00"]])
    L = ledger.load_ledger(tmp_path)
    s = L.state(L.invoices["INV-00001"], d("2025-03-01"))
    assert s.paid == Decimal("400.00") and "duplicate payment" in L.quarantine[0][2]


def test_overpayment_and_orphan_payment_quarantined(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1)], payments=[["P1", "INV-00001", "2025-02-01", "1500.00"], ["P2", "INV-99999", "2025-02-01", "10"],
                                                         ["P3", "INV-00001", "2024-12-01", "10"]])
    L = ledger.load_ledger(tmp_path)
    reasons = sorted(q[2].split(":")[0] for q in L.quarantine)
    assert len(reasons) == 3
    assert L.state(L.invoices["INV-00001"], d("2025-03-01")).paid == 0


def test_payment_dated_on_the_cut_is_not_seen(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1)], payments=[["P1", "INV-00001", "2025-02-03", "1000.00"]])
    L = ledger.load_ledger(tmp_path)
    inv = L.invoices["INV-00001"]
    assert L.state(inv, d("2025-02-03")).balance == Decimal("1000.00")
    assert L.state(inv, d("2025-02-04")).balance == 0 and L.state(inv, d("2025-02-04")).settled_on == d("2025-02-03")


def test_invoice_issued_on_the_cut_is_not_in_the_snapshot(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1, issue="2025-02-03", start="2025-02-03")])
    L = ledger.load_ledger(tmp_path)
    assert L.snapshot(d("2025-02-03")) == {}
    assert len(L.snapshot(d("2025-02-04"))) == 1


def test_partial_payment_leaves_balance_and_is_not_settled(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1)], payments=[["P1", "INV-00001", "2025-02-01", "600.00"], ["P2", "INV-00001", "2025-03-01", "400.00"]])
    L = ledger.load_ledger(tmp_path)
    inv = L.invoices["INV-00001"]
    s = L.state(inv, d("2025-02-10"))
    assert s.balance == Decimal("400.00") and s.settled_on is None
    s = L.state(inv, d("2025-03-10"))
    assert s.balance == 0 and s.lateness == (d("2025-03-01") - d("2025-01-31")).days


def test_write_off_and_dispute_are_known_only_after_their_date(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1)], disputes=[["INV-00001", "2025-02-10"]], write_offs=[["INV-00001", "2025-06-01", "1000.00"]])
    L = ledger.load_ledger(tmp_path)
    inv = L.invoices["INV-00001"]
    assert not L.state(inv, d("2025-02-10")).disputed and L.state(inv, d("2025-02-11")).disputed
    assert L.state(inv, d("2025-06-01")).balance == Decimal("1000.00")
    s = L.state(inv, d("2025-06-02"))
    assert s.balance == 0 and s.written_off == Decimal("1000.00") and s.closed


def test_reconciliation_holds_at_every_cut(tmp_path):
    make_inputs(tmp_path, invoices=[inv_row(1), inv_row(2, start="2025-04-01", amount="500.00")],
                payments=[["P1", "INV-00001", "2025-02-01", "300.00"], ["P2", "INV-00002", "2025-05-01", "500.00"]],
                write_offs=[["INV-00001", "2025-06-01", "700.00"]])
    L = ledger.load_ledger(tmp_path)
    for cut in ("2025-01-15", "2025-03-01", "2025-05-02", "2025-07-01"):
        r = ledger.reconcile(L.snapshot(d(cut)))
        assert r["collected"] + r["open"] + r["written_off"] == r["issued"]


def test_invoice_larger_than_the_whole_contract_is_quarantined(tmp_path):
    # Default contract: 4000.00 a year for 12 months.
    make_inputs(tmp_path, invoices=[inv_row(1, amount="4000.00"), inv_row(2, start="2025-04-01", amount="99999999.00")])
    L = ledger.load_ledger(tmp_path)
    assert list(L.invoices) == ["INV-00001"]
    assert len(L.quarantine) == 1 and "larger than the whole contract" in L.quarantine[0][2]
