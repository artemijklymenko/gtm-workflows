"""Paths and configuration. The repo root is found by walking up to the folder that holds data/out/accounts.csv."""
from datetime import date, timedelta
from pathlib import Path

import yaml

BUILD = Path(__file__).resolve().parent.parent


class InputError(Exception):
    """A clear, user-facing problem with an input file. Caught in run.py, never shown as a traceback."""


def repo_root(start=None):
    p = Path(start or __file__).resolve()
    for q in [p, *p.parents]:
        if (q / "data" / "out" / "accounts.csv").exists():
            return q
    raise InputError("Cannot find the repo root: no parent folder holds data/out/accounts.csv.")


def iso(d):
    return d.isoformat()


def load_config(path=None):
    path = Path(path) if path else BUILD / "config.yaml"
    if not path.exists():
        raise InputError(f"Config file not found: {path}")
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    cfg["as_of_date"] = date.fromisoformat(str(cfg["as_of"]))
    n = int(cfg["days"])
    cfg["start_date"] = cfg["as_of_date"] - timedelta(days=n - 1)
    cfg["dates"] = [cfg["start_date"] + timedelta(days=i) for i in range(n)]
    cfg["_path"] = path
    return cfg


def dirs(cfg, root=None):
    """Return the working folders. `root` lets tests point the build at a temporary copy."""
    b = Path(root) if root else BUILD
    return {k: b / v for k, v in cfg["paths"].items()}
