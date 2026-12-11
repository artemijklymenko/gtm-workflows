"""Loads and validates the ledger, then cuts it at a Monday so that only what was known that day is visible."""
import bisect
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .contracts import FREQ_MONTHS, Contract
from .util import cents, parse_date, read_csv

ZERO = Decimal("0.00")


class InputError(Exception):
    """A clear, user-facing message about an input file. Never shown as a traceback by run.py."""


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    customer_id: str
    period_start: object
    kind: str
    issue_date: object
    due_date: object
    amount: Decimal

    @property
    def key(self):
        return (self.customer_id, self.period_start.isoformat())


@dataclass(frozen=True)
class State:
    """One invoice as known on a Monday."""
    invoice: Invoice
    paid: Decimal
    last_payment: object
    balance: Decimal
    written_off: Decimal
    settled_on: object          # date the invoice reached zero by payment, else None
    disputed: bool
    closed: bool                # settled or written off

    @property
    def lateness(self):
        return (self.settled_on - self.invoice.due_date).days if self.settled_on else None


def _read(path, required):
    p = Path(path)
    if not p.exists():
        raise InputError(f"input file not found: {p.name} (expected at {p})")
    rows = read_csv(p)
    return rows


def _check_columns(path, rows, cols):
    if rows and not set(cols) <= set(rows[0]):
        raise InputError(f"{Path(path).name}: missing column(s) {sorted(set(cols) - set(rows[0]))}")


class Ledger:
    def __init__(self, contracts, invoices, payments, disputes, write_offs, quarantine):
        self.contracts = contracts                # customer_id -> Contract
        self.invoices = invoices                  # invoice_id -> Invoice, in file order
        self.by_customer = defaultdict(list)
        for inv in invoices.values():
            self.by_customer[inv.customer_id].append(inv)
        for lst in self.by_customer.values():
            lst.sort(key=lambda i: (i.due_date, i.issue_date, i.invoice_id))
        self.payments = defaultdict(list)         # invoice_id -> [(date, amount, payment_id)] sorted
        for pid, inv_id, d, a in payments:
            self.payments[inv_id].append((d, a, pid))
        for lst in self.payments.values():
            lst.sort()
        self.disputes = disputes                  # invoice_id -> opened date
        self.write_offs = write_offs              # invoice_id -> date
        self.quarantine = quarantine              # list of (file, row text, reason)

    def state(self, inv, cut):
        """State of one invoice using only rows dated before cut."""
        paid, last, settled = ZERO, None, None
        wo_date = self.write_offs.get(inv.invoice_id)
        wo_known = wo_date is not None and wo_date < cut
        for d, a, _ in self.payments.get(inv.invoice_id, []):
            if d >= cut:
                break
            if wo_date is not None and d > wo_date:
                continue
            paid += a
            last = d
            if paid >= inv.amount and settled is None:
                settled = d
        remaining = inv.amount - paid
        written = remaining if (wo_known and settled is None) else ZERO
        balance = ZERO if written else remaining
        disputed = inv.invoice_id in self.disputes and self.disputes[inv.invoice_id] < cut
        return State(inv, paid, last, balance, written, settled, disputed, settled is not None or written > 0)

    def snapshot(self, cut):
        """All invoices issued before cut, as known on cut."""
        return {i.invoice_id: self.state(i, cut) for i in self.invoices.values() if i.issue_date < cut}

    def first_dated(self):
        return min((i.issue_date for i in self.invoices.values()), default=None)


def load_ledger(inputs_dir):
    d = Path(inputs_dir)
    quarantine = []
    crows = _read(d / "contracts.csv", True)
    _check_columns(d / "contracts.csv", crows, ["customer_id", "start_date", "term_months", "billing_frequency", "payment_terms_days", "annual_amount_eur"])
    contracts = {}
    for r in crows:
        try:
            if r["billing_frequency"] not in FREQ_MONTHS:
                raise ValueError("unknown billing frequency")
            amt = cents(r["annual_amount_eur"])
            if amt <= 0:
                raise ValueError("annual amount must be positive")
            contracts[r["customer_id"]] = Contract(r["customer_id"], r["account_id"], r["segment_id"], r["csm_id"], parse_date(r["start_date"]),
                                                   int(r["term_months"]), r["billing_frequency"], int(r["payment_terms_days"]), amt)
        except (ValueError, InvalidOperation, KeyError) as e:
            quarantine.append(("contracts.csv", ",".join(str(v) for v in r.values()), f"bad contract row: {e}"))
    irows = _read(d / "invoices.csv", True)
    _check_columns(d / "invoices.csv", irows, ["invoice_id", "customer_id", "period_start", "kind", "issue_date", "due_date", "amount_eur"])
    invoices = {}
    for r in irows:
        text = ",".join(str(v) for v in r.values())
        try:
            if not r["invoice_id"]:
                raise ValueError("blank invoice id")
            if r["invoice_id"] in invoices:
                quarantine.append(("invoices.csv", text, "duplicate invoice id, first row kept"))
                continue
            amt = cents(r["amount_eur"])
            if amt <= 0:
                raise ValueError("amount must be positive")
            if r["customer_id"] not in contracts:
                raise ValueError("unknown customer")
            c = contracts[r["customer_id"]]
            if amt > c.annual * max(c.term_months, 12) / 12:
                raise ValueError("amount is larger than the whole contract value")
            issue, due = parse_date(r["issue_date"]), parse_date(r["due_date"])
            if due < issue:
                raise ValueError("due date before issue date")
            invoices[r["invoice_id"]] = Invoice(r["invoice_id"], r["customer_id"], parse_date(r["period_start"]), r["kind"], issue, due, amt)
        except (ValueError, InvalidOperation) as e:
            quarantine.append(("invoices.csv", text, f"bad invoice row: {e}"))
    prows = _read(d / "payments.csv", True)
    _check_columns(d / "payments.csv", prows, ["payment_id", "invoice_id", "payment_date", "amount_eur"])
    parsed, seen = [], set()
    for r in prows:
        text = ",".join(str(v) for v in r.values())
        try:
            if r["payment_id"] in seen:
                quarantine.append(("payments.csv", text, "duplicate payment id, first row kept"))
                continue
            amt = cents(r["amount_eur"])
            if amt <= 0:
                raise ValueError("amount must be positive")
            if r["invoice_id"] not in invoices:
                raise ValueError("unknown invoice")
            pd = parse_date(r["payment_date"])
            if pd < invoices[r["invoice_id"]].issue_date:
                raise ValueError("payment dated before the invoice was issued")
            seen.add(r["payment_id"])
            parsed.append((r["payment_id"], r["invoice_id"], pd, amt))
        except (ValueError, InvalidOperation) as e:
            quarantine.append(("payments.csv", text, f"bad payment row: {e}"))
    parsed.sort(key=lambda p: (p[2], p[0]))
    running = defaultdict(lambda: ZERO)
    payments = []
    for pid, inv_id, pd, amt in parsed:
        if running[inv_id] + amt > invoices[inv_id].amount:
            quarantine.append(("payments.csv", f"{pid},{inv_id},{pd},{amt}", "overpayment: more than the invoice amount"))
            continue
        running[inv_id] += amt
        payments.append((pid, inv_id, pd, amt))
    disputes, write_offs = {}, {}
    for name, store, col in (("disputes.csv", disputes, "opened_date"), ("write_offs.csv", write_offs, "write_off_date")):
        rows = _read(d / name, False)
        _check_columns(d / name, rows, ["invoice_id", col])
        for r in rows:
            try:
                if r["invoice_id"] not in invoices:
                    raise ValueError("unknown invoice")
                store.setdefault(r["invoice_id"], parse_date(r[col]))
            except ValueError as e:
                quarantine.append((name, ",".join(str(v) for v in r.values()), f"bad row: {e}"))
    return Ledger(contracts, invoices, payments, disputes, write_offs, quarantine)


def reconcile(snapshot):
    """Issued, collected, open and written off for a snapshot. Collected plus open plus written off equals issued."""
    issued = sum((s.invoice.amount for s in snapshot.values()), ZERO)
    collected = sum((s.paid for s in snapshot.values()), ZERO)
    open_ = sum((s.balance for s in snapshot.values()), ZERO)
    written = sum((s.written_off for s in snapshot.values()), ZERO)
    return {"issued": issued, "collected": collected, "open": open_, "written_off": written}
