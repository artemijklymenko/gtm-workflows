"""Small helpers shared by the tests. Plain csv and plain Python, no data libraries."""

import csv
import functools
import os
import statistics
from datetime import date, datetime
from pathlib import Path

import yaml

DATA_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = Path(os.environ.get("NETHBROOK_OUT", DATA_DIR / "out"))   # override is for seed checks only
REPO_ROOT = DATA_DIR.parent


@functools.lru_cache(maxsize=None)
def company():
    with open(REPO_ROOT / "company" / "company.yaml") as handle:
        return yaml.safe_load(handle)


@functools.lru_cache(maxsize=None)
def config():
    with open(DATA_DIR / "generator_config.yaml") as handle:
        return yaml.safe_load(handle)


@functools.lru_cache(maxsize=None)
def table(name):
    """Rows of a CSV file as a list of dicts of strings. Treat the result as read-only."""
    with open(OUT_DIR / f"{name}.csv", newline="") as handle:
        return list(csv.DictReader(handle))


def by_key(rows, key):
    return {row[key]: row for row in rows}


def d(text):
    return date.fromisoformat(text) if text else None


def dt(text):
    return datetime.fromisoformat(text) if text else None


def window():
    cfg = config()["window"]
    return cfg["start"], cfg["end"]


def monday_midnight(text):
    return datetime.combine(date.fromisoformat(text), datetime.min.time())


def rate(rows, test=lambda r: r["outcome"] == "won"):
    return sum(1 for r in rows if test(r)) / len(rows) if rows else float("nan")


def median(values):
    return statistics.median(values)


def is_new_business(deal):
    return deal["source"] != "expansion"


def closed_in_window_deals():
    """New-business deals created inside the window that have closed. Used for rate comparisons."""
    start, _ = window()
    return [x for x in table("deals")
            if is_new_business(x) and x["cohort"] == "in_window" and x["outcome"] != "open"
            and d(x["created_date"]) >= start]


@functools.lru_cache(maxsize=None)
def history_by_deal():
    grouped = {}
    for row in table("deal_stage_history"):
        grouped.setdefault(row["deal_id"], []).append(row)
    for rows in grouped.values():
        rows.sort(key=lambda r: int(r["change_seq"]))
    return grouped


