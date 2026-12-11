"""Small builders for hand-made ledgers used by several test files."""
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

CONTRACT_H = ["customer_id", "account_id", "segment_id", "csm_id", "start_date", "term_months", "billing_frequency", "payment_terms_days", "annual_amount_eur", "frequency_source"]
INV_H = ["invoice_id", "customer_id", "period_start", "kind", "issue_date", "due_date", "amount_eur"]
PAY_H = ["payment_id", "invoice_id", "payment_date", "amount_eur"]


def write(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def make_inputs(folder, contracts=None, invoices=(), payments=(), disputes=(), write_offs=()):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    contracts = contracts if contracts is not None else [["C1", "A1", "LOG_MM", "R1", "2025-01-01", 12, "quarterly", 30, "4000.00", "quote"]]
    write(folder / "contracts.csv", CONTRACT_H, contracts)
    write(folder / "invoices.csv", INV_H, invoices)
    write(folder / "payments.csv", PAY_H, payments)
    write(folder / "disputes.csv", ["invoice_id", "opened_date"], disputes)
    write(folder / "write_offs.csv", ["invoice_id", "write_off_date", "amount_eur"], write_offs)
    return folder


def d(text):
    return date.fromisoformat(text)


def inv_row(n, cust="C1", start="2025-01-01", kind="instalment", issue=None, due=None, amount="1000.00"):
    issue = issue or start
    if due is None:
        from datetime import timedelta
        due = (d(issue) + timedelta(days=30)).isoformat()
    return [f"INV-{n:05d}", cust, start, kind, issue, due, amount]
