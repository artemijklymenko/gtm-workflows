"""Config loading, repo root discovery and small time helpers."""
from datetime import datetime, timedelta
from pathlib import Path

import yaml

BUILD = Path(__file__).resolve().parent.parent
CONFIG_PATH = BUILD / "config.yaml"
FMT = "%Y-%m-%dT%H:%M:%S"


def find_repo_root(start=None):
    p = Path(start or __file__).resolve()
    for cand in [p] + list(p.parents):
        if (cand / "data" / "out" / "accounts.csv").exists():
            return cand
    raise FileNotFoundError("repo root not found: no folder with data/out/accounts.csv above " + str(p))


def load_config(path=None):
    with open(path or CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def dt(s):
    if isinstance(s, datetime):
        return s
    try:
        return datetime.fromisoformat(str(s))
    except ValueError:
        return datetime.strptime(str(s), FMT)


def iso(d):
    return d.strftime(FMT)


def hours(a, b):
    """Hours from a to b (both datetimes)."""
    return (b - a).total_seconds() / 3600.0


def add_minutes(d, m):
    return d + timedelta(minutes=m)
