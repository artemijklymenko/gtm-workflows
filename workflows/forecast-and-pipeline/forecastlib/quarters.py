"""Quarter helpers. Calendar quarters, start and end both inclusive."""
from datetime import date, timedelta
from math import ceil


def quarter_of(d):
    """Return (year, quarter) for a date."""
    return (d.year, (d.month - 1) // 3 + 1)


def quarter_bounds(year, quarter):
    """Return (first day, last day) of a quarter."""
    start = date(year, 3 * (quarter - 1) + 1, 1)
    next_start = date(year + 1, 1, 1) if quarter == 4 else date(year, 3 * quarter + 1, 1)
    return start, next_start - timedelta(days=1)


def parse_quarter(label):
    """'2026-Q3' -> (2026, 3)."""
    year, q = label.split("-Q")
    return int(year), int(q)


def quarter_label(year_quarter):
    """(2026, 3) -> '2026-Q3'."""
    return f"{year_quarter[0]}-Q{year_quarter[1]}"


def weeks_to_quarter_end(d):
    """Whole weeks from date d to the last day of its quarter, rounded up (13 to 1)."""
    _, end = quarter_bounds(*quarter_of(d))
    return ceil(((end - d).days + 1) / 7)


def bucket_for(weeks, buckets):
    """Index of the [high, low] bucket holding `weeks`, or None."""
    for i, (high, low) in enumerate(buckets):
        if low <= weeks <= high:
            return i
    return None


def bucket_name(bucket):
    """[13, 9] -> '13-9'; [4, 4] -> '4'."""
    if bucket[0] == bucket[1]:
        return str(bucket[0])
    return f"{bucket[0]}-{bucket[1]}"
