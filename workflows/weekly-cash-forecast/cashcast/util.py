"""Config, repo root, money and date helpers shared by every module."""
import calendar
import csv
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

BUILD = Path(__file__).resolve().parent.parent
CENT = Decimal("0.01")


def find_root(start=None):
    """Walk up from this file until a folder holding data/out/accounts.csv is found."""
    p = Path(start or __file__).resolve()
    for q in [p] + list(p.parents):
        if (q / "data" / "out" / "accounts.csv").exists():
            return q
    raise FileNotFoundError("repo root not found: no parent folder holds data/out/accounts.csv")


ROOT = find_root()


def load_config(path=None):
    with open(path or BUILD / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def cents(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def money(value):
    """Decimal from text. Floats are refused so that no float enters money."""
    if isinstance(value, float):
        raise TypeError("floats are not allowed in money")
    return cents(value)


def fmt_eur(value, places=0):
    q = Decimal(1).scaleb(-places)
    return f"{Decimal(value).quantize(q, rounding=ROUND_HALF_UP):,.{places}f}"


def parse_date(text):
    return date.fromisoformat(str(text).strip())


def add_months(d, months):
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def mondays(first, last):
    d = first
    while d <= last:
        yield d
        d += timedelta(days=7)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, header, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow(r)


def build_paths(cfg=None):
    return {"inputs": BUILD / "inputs", "answer": BUILD / "answer", "out": BUILD / "out", "reports": BUILD / "reports"}
