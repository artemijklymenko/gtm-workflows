"""Small calendar helpers. Months are represented by their first day."""
import calendar
import datetime as dt


def month_start(d):
    return dt.date(d.year, d.month, 1)


def add_months(d, n):
    m = d.year * 12 + (d.month - 1) + n
    return dt.date(m // 12, m % 12 + 1, 1)


def month_end(d):
    return dt.date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def months_between(first, last):
    """Month starts from the month of `first` to the month of `last`, inclusive."""
    out, d = [], month_start(first)
    while d <= last:
        out.append(d)
        d = add_months(d, 1)
    return out


def quarter_after(d):
    """First and last day of the next full calendar quarter after the date's quarter."""
    q = (d.month - 1) // 3
    start = dt.date(d.year + (q + 1) // 4, ((q + 1) % 4) * 3 + 1, 1)
    return start, month_end(add_months(start, 2))


def label(d):
    return d.strftime("%Y-%m")
