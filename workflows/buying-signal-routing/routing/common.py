"""Shared helpers: paths, dates, CSV in and out."""
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def find_repo_root():
    """Walk up from this file to the folder that holds data/out/accounts.csv."""
    for folder in Path(__file__).resolve().parents:
        if (folder / "data" / "out" / "accounts.csv").is_file():
            return folder
    raise FileNotFoundError("repo root not found: no parent folder holds data/out/accounts.csv")


REPO_ROOT = find_repo_root()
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
