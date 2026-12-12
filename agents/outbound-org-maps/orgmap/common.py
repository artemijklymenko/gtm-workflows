"""Paths, config and small csv helpers shared by every module."""
import csv
import json
from datetime import date
from pathlib import Path

import yaml

BUILD = Path(__file__).resolve().parent.parent


def repo_root(start=None):
    here = Path(start if start is not None else __file__).resolve()
    for folder in [here] + list(here.parents):
        if (folder / "data" / "out" / "accounts.csv").is_file():
            return folder
    raise FileNotFoundError("no folder above this file contains data/out/accounts.csv")


def load_config(build=None):
    path = Path(build or BUILD) / "config.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"config not found: {path}")
    return yaml.safe_load(path.read_text())


def as_of(cfg):
    return date.fromisoformat(str(cfg["as_of"]))


def parse_date(text):
    """A date from YYYY-MM-DD, or None when blank or unreadable."""
    try:
        return date.fromisoformat(str(text).strip())
    except (ValueError, TypeError):
        return None


def read_csv(path):
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"input file not found: {p.name}")
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, fields, rows):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n", extrasaction="raise")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})


def write_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True) + "\n")


def write_jsonl(path, rows):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, sort_keys=True, ensure_ascii=True) + "\n" for r in rows))
