"""Second, independent calculation of invoice totals, in exact fractions and by counting days one at a time.

It shares no code with d2ilib.builder. It does not use add_months, calendar_start, split_amount or cents.
"""
import calendar
from datetime import date, timedelta
from fractions import Fraction


def month_shift(d, n):
    idx = d.year * 12 + (d.month - 1) + n
    y, m = divmod(idx, 12)
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def bucket(d, months):
    return {1: (d.year, d.month), 3: (d.year, (d.month - 1) // 3), 12: (d.year,)}[months]


def exact_line_totals(lines, term, qd_pct):
    """Exact (unrounded) total over the term for each line, as Fractions."""
    keep = 1 - Fraction(str(qd_pct)) / 100
    out = []
    for ln in lines:
        v = Fraction(ln["line_value_eur"])
        out.append(v * term / 12 * keep if ln["kind"] == "recurring" else v * keep)
    return out


def exact_deal_net(lines, term, qd_pct):
    return sum(exact_line_totals(lines, term, qd_pct))


def calendar_periods(start, term, p):
    """Periods by walking every day of the service term and cutting where the calendar bucket changes."""
    end = month_shift(start, term)
    out, cur, first = [], None, start
    d = start
    while d < end:
        b = bucket(d, p)
        if cur is not None and b != cur:
            out.append((first, d - timedelta(days=1)))
            first = d
        cur = b
        d += timedelta(days=1)
    out.append((first, end - timedelta(days=1)))
    return out


def days_in_bucket(d, p):
    b = bucket(d, p)
    first = d
    while bucket(first - timedelta(days=1), p) == b:
        first -= timedelta(days=1)
    n, x = 0, first
    while bucket(x, p) == b:
        n += 1
        x += timedelta(days=1)
    return n


def first_stub_fraction(start, p):
    """Share of the first calendar period that falls after the start, counted day by day."""
    b = bucket(start, p)
    in_service, x = 0, start
    while bucket(x, p) == b:
        in_service += 1
        x += timedelta(days=1)
    return Fraction(in_service, days_in_bucket(start, p))
