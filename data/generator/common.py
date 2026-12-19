"""Shared helpers: loading config, seeded random numbers, dates and CSV writing."""

import calendar
import csv
import math
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPANY_FILE = REPO_ROOT / "company" / "company.yaml"
CONFIG_FILE = REPO_ROOT / "data" / "generator_config.yaml"

SECONDS_PER_HOUR = 3600
MONTHS_PER_YEAR = 12
DAYS_PER_WEEK = 7
DAYS_PER_YEAR = 365
SECONDS_PER_DAY = 86400
WORKDAYS_PER_WEEK = 5
PERCENT = 100
MONTH_TO_MONTH = 1       # contract term in months that means month-to-month


@dataclass
class Context:
    """Everything a module needs: company facts, behaviour config and a seed."""

    company: dict
    cfg: dict

    def rng(self, name):
        """A random stream for one module. Same seed and name give the same numbers."""
        return random.Random(f"{self.cfg['seed']}:{name}")

    @property
    def window_start(self):
        return self.cfg["window"]["start"]

    @property
    def window_end(self):
        return self.cfg["window"]["end"]

    @property
    def asof_end(self):
        """The first moment after the last day of the window."""
        return datetime.combine(self.window_end + timedelta(days=1), datetime.min.time())


def load_context():
    with open(COMPANY_FILE) as handle:
        company = yaml.safe_load(handle)
    with open(CONFIG_FILE) as handle:
        cfg = yaml.safe_load(handle)
    return Context(company=company, cfg=cfg)


# ---------- random helpers ----------

def weighted_choice(rng, weights):
    """Pick a key from a dict of weights. Dict order is stable, so this is repeatable."""
    keys = list(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys])[0]


def lognormal_around(rng, median, sigma):
    """A positive number whose middle value is `median`."""
    return median * math.exp(rng.gauss(0.0, sigma))


def poisson(rng, mean):
    """Count of events with the given average rate (Knuth's method)."""
    limit = math.exp(-mean)
    count = 0
    product = rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def clamp(value, low, high):
    return max(low, min(high, value))


def odds_to_prob(odds):
    return odds / (1.0 + odds)


def prob_to_odds(prob):
    return prob / (1.0 - prob)


# ---------- date helpers ----------

def days(count):
    return timedelta(days=count)


def at_time(day, rng, cfg):
    """A date plus a random working-hours time."""
    start = cfg["work_day"]["start_hour"] * SECONDS_PER_HOUR
    end = cfg["work_day"]["end_hour"] * SECONDS_PER_HOUR
    return datetime.combine(day, datetime.min.time()) + timedelta(seconds=rng.randint(start, end))


def add_months(day, months):
    """Add whole months, keeping the day of month where possible."""
    index = day.year * MONTHS_PER_YEAR + (day.month - 1) + months
    year, month = divmod(index, MONTHS_PER_YEAR)
    month += 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def quarter_end(day):
    """Last day of the calendar quarter that contains `day`."""
    quarter_last_month = ((day.month - 1) // 3 + 1) * 3
    return date(day.year, quarter_last_month, calendar.monthrange(day.year, quarter_last_month)[1])


def next_quarter_start(day):
    return quarter_end(day) + timedelta(days=1)


def month_start(day):
    return date(day.year, day.month, 1)


def month_end(day):
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


def monday_dates(first_monday, count):
    return [first_monday + timedelta(days=DAYS_PER_WEEK * i) for i in range(count)]


def iso_dt(value):
    return value.isoformat(sep="T", timespec="seconds")


# ---------- output ----------

def write_csv(path, columns, rows):
    """Write rows (a list of dicts) with a fixed column order and Unix line endings."""
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([format_cell(row.get(col)) for col in columns])


def format_cell(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return iso_dt(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "true" if value else "false"
    return value
