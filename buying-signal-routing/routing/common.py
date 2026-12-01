"""Shared helpers: paths, dates, CSV in and out."""
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO_ROOT = HERE.parent
TS_FORMAT = "%Y-%m-%dT%H:%M:%S"


def parse_ts(text):
    """Parse YYYY-MM-DDTHH:MM:SS. Raises ValueError on anything else."""
    return datetime.strptime(text, TS_FORMAT)


def parse_date(text):
    return date.fromisoformat(text)


def fmt_ts(ts):
    return ts.strftime(TS_FORMAT)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, fields, rows):
    """Write rows (dicts) with a fixed column order and Unix line ends, so two runs give identical bytes."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def days_between(a, b):
    return (b - a).days


def daterange(start, end):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)
