"""Contract terms and the billing schedule. Used by the generator (full knowledge) and by the forecast (knowledge at a Monday)."""
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Optional

from .util import add_months, cents

FREQ_MONTHS = {"annually": 12, "quarterly": 3, "monthly": 1}


@dataclass(frozen=True)
class Contract:
    customer_id: str
    account_id: str
    segment_id: str
    csm_id: str
    start: object
    term_months: int
    frequency: str
    terms_days: int
    annual: Decimal


@dataclass(frozen=True)
class Period:
    customer_id: str
    period_start: object
    months: int
    amount: Decimal
    kind: str            # initial | instalment | renewal
    issue_date: object
    due_date: object

    @property
    def key(self):
        return (self.customer_id, self.period_start.isoformat())


def periods(contract, until, end_date=None, downgrade_date=None, downgraded_annual=None, first_issue=None):
    """Billing periods with issue_date < until. end_date: last issue date allowed (inclusive).
    downgrade_date: periods starting on or after it use downgraded_annual. first_issue: skip periods issued before it."""
    step = FREQ_MONTHS[contract.frequency]
    out = []
    n = 0
    while True:
        offset = n * step
        start = add_months(contract.start, offset)
        if start >= until:
            break
        n += 1
        if end_date is not None and start > end_date:
            break
        if first_issue is not None and start < first_issue:
            continue
        annual = contract.annual
        if downgrade_date is not None and downgraded_annual is not None and start >= downgrade_date:
            annual = downgraded_annual
        months = step
        if offset == 0:
            kind = "initial"
        elif contract.term_months >= 12 and offset % contract.term_months == 0:
            kind = "renewal"
        else:
            kind = "instalment"
        out.append(Period(contract.customer_id, start, months, cents(annual * months / 12), kind, start,
                          start + timedelta(days=contract.terms_days)))
    return out
