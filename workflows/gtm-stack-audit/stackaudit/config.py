"""Config, repo root, dates and money helpers."""
import calendar
import csv
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent.parent


class AuditError(Exception):
    """A clear, one-line failure for a person to read."""


def find_repo_root(start=None):
    p = Path(start or __file__).resolve()
    for cand in [p] + list(p.parents):
        if (cand / "data" / "out" / "accounts.csv").exists():
            return cand
    raise AuditError("Repo root not found: no parent folder holds data/out/accounts.csv")


def load_config(path=None):
    path = Path(path) if path else HERE / "config.yaml"
    try:
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
    except FileNotFoundError:
        raise AuditError(f"Config file not found: {path}")
    cfg["as_of"] = to_date(cfg["as_of"])
    cfg["window_start"] = to_date(cfg["window_start"])
    cfg["window_end"] = to_date(cfg["window_end"])
    return cfg


def to_date(v):
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v).strip())


def add_months(d, n):
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def month_start(d):
    return date(d.year, d.month, 1)


def months_of_window(cfg):
    out, d = [], month_start(cfg["window_start"])
    while d <= cfg["window_end"]:
        out.append(d)
        d = add_months(d, 1)
    return out


def dec(v):
    return Decimal(str(v))


def eur(v):
    """Round to cents, half up."""
    return dec(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fmt_eur(v):
    """Plain number with two decimals, for CSV files."""
    return f"{eur(v):.2f}"


def money_short(v):
    """EUR 12,345 for memos. Rounded to whole euros, half up."""
    return "€" + f"{int(dec(v).quantize(Decimal('1'), rounding=ROUND_HALF_UP)):,}"


def write_csv(path, header, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])


def read_csv_rows(path, required, label=None):
    """Read a CSV into a list of dicts. A missing file, an empty file or a missing column raises AuditError."""
    path = Path(path)
    name = label or path.name
    if not path.exists():
        raise AuditError(f"Input file missing: {name}")
    with open(path, encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        if r.fieldnames is None:
            raise AuditError(f"Input file empty: {name}")
        missing = [c for c in required if c not in r.fieldnames]
        if missing:
            raise AuditError(f"Input file {name} lacks column(s): {', '.join(missing)}")
        rows = [dict(x, _line=i + 2) for i, x in enumerate(r)]
    if not rows:
        raise AuditError(f"Input file has no data rows: {name}")
    return rows


def days_between(a, b):
    return (b - a).days


def plus_days(d, n):
    return d + timedelta(days=n)
