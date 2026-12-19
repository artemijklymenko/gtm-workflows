"""Shared helpers: repo root, config, CSV in and out, dates. Standard library plus pyyaml."""
import csv
import datetime as dt
from pathlib import Path

import yaml

BUILD_DIR = Path(__file__).resolve().parent.parent


def find_repo_root(start=None):
    p = Path(start or __file__).resolve()
    for cand in [p, *p.parents]:
        if (cand / "data" / "out" / "accounts.csv").exists():
            return cand
    raise FileNotFoundError("repo root not found: no folder above this file holds data/out/accounts.csv")


REPO_ROOT = find_repo_root()


def load_config(path=None):
    with open(path or BUILD_DIR / "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["as_of"] = str(cfg["as_of"])
    cfg["window"] = {k: str(v) for k, v in cfg["window"].items()}
    return cfg


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})


def write_text(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def parse_dt(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")


def fmt_dt(d):
    return d.strftime("%Y-%m-%dT%H:%M:%S")


def fmt_num(x, nd=1):
    return f"{x:,.{nd}f}"


def pct(a, b, nd=1):
    return "n/a" if not b else f"{100 * a / b:.{nd}f}%"
