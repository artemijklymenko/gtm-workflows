"""Paths, config, dates, money. Shared by every module."""
import csv
import hashlib
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

import yaml

BUILD = Path(__file__).resolve().parent.parent
CENT = Decimal("0.01")


class InputError(Exception):
    """A problem with an input that stops the run, with a message a person can act on."""


def repo_root(start=None):
    """Walk up from this file until the folder holding data/out/accounts.csv is found."""
    p = Path(start or __file__).resolve()
    for folder in [p] + list(p.parents):
        if (folder / "data" / "out" / "accounts.csv").exists():
            return folder
    raise InputError("Cannot find the repo root: no folder above this file holds data/out/accounts.csv.")


def dec(value):
    """Exact decimal from a string or number. Raises InvalidOperation on junk."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value).strip())


def cents(x):
    """The one rounding rule: half up to the cent, applied once per statement line."""
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(x):
    """Money with thousands separators and two decimals."""
    return f"{Decimal(x):,.2f}"


def pct1(x):
    """Percentage with one decimal, half up, from a ratio."""
    return (Decimal(x) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def parse_date(text):
    if isinstance(text, date) and not isinstance(text, datetime):
        return text
    s = str(text).strip()
    if len(s) != 10:
        raise ValueError(f"not a date: {text!r}")
    return datetime.strptime(s, "%Y-%m-%d").date()


def month_of(d):
    return f"{d.year:04d}-{d.month:02d}"


def quarter_of(d):
    return f"{d.year:04d}Q{(d.month - 1) // 3 + 1}"


def month_start(m):
    return date(int(m[:4]), int(m[5:7]), 1)


def next_month(m):
    y, mo = int(m[:4]), int(m[5:7])
    return f"{y + (mo // 12):04d}-{(mo % 12) + 1:02d}"


def months_between(first, last):
    """Month strings from first to last inclusive."""
    out, m = [], first
    while m <= last:
        out.append(m)
        m = next_month(m)
    return out


def add_months(d, n):
    y, mo = divmod(d.year * 12 + d.month - 1 + n, 12)
    mo += 1
    day = d.day
    while True:
        try:
            return date(y, mo, day)
        except ValueError:
            day -= 1


def quarter_months(q):
    y, qq = int(q[:4]), int(q[5])
    return [f"{y:04d}-{m:02d}" for m in range(3 * qq - 2, 3 * qq + 1)]


def convert(value):
    """Plan values: strings that look like numbers become Decimal."""
    if isinstance(value, dict):
        return {k: convert(v) for k, v in value.items()}
    if isinstance(value, list):
        return [convert(v) for v in value]
    if isinstance(value, str):
        try:
            return Decimal(value)
        except InvalidOperation:
            return value
    return value


def load_yaml(path):
    path = Path(path)
    if not path.exists():
        raise InputError(f"Missing file: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise InputError(f"Cannot read {path.name}: {e}") from e
    if not isinstance(data, dict):
        raise InputError(f"{path.name} is empty or not a mapping.")
    return data


def load_config(build=None):
    build = Path(build) if build else BUILD
    cfg = load_yaml(build / "config.yaml")
    cfg["_build"] = build
    try:
        cfg["_root"] = repo_root(build)
    except InputError:          # a copy of the build outside the repo, as the tests make
        cfg["_root"] = repo_root()
    cfg["as_of"] = parse_date(cfg["as_of"])
    cfg["window_start"] = parse_date(cfg["window_start"])
    cfg["first_statement_month"] = month_of(cfg["window_start"])
    cfg["last_month"] = month_of(cfg["as_of"])
    return cfg


def read_csv(path, required=(), optional=False):
    """Rows as dicts. A missing or empty required file stops the run with a message.
    An optional file returns None when it is missing."""
    path = Path(path)
    if not path.exists():
        if optional:
            return None
        raise InputError(f"Missing file: {path.name}. Expected at {path}.")
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        rows = list(reader)
    if not cols:
        raise InputError(f"{path.name} is empty (no header row).")
    missing = [c for c in required if c not in cols]
    if missing:
        raise InputError(f"{path.name} is missing column(s): {', '.join(missing)}.")
    if not rows and not optional:
        raise InputError(f"{path.name} has a header but no rows.")
    return rows


def write_csv(path, fields, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()
