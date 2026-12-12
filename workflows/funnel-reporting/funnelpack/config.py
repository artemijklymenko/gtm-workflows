"""Configuration and repo-root discovery."""
import datetime as dt
from pathlib import Path

import yaml

BUILD_DIR = Path(__file__).resolve().parent.parent


def find_root(start=None):
    """Walk up from `start` until a folder holding data/out/accounts.csv is found."""
    here = Path(start or __file__).resolve()
    for folder in [here] + list(here.parents):
        if (folder / "data" / "out" / "accounts.csv").is_file():
            return folder
    raise FileNotFoundError("Repo root not found: no parent folder holds data/out/accounts.csv.")


def load_config(path=None):
    path = Path(path) if path else BUILD_DIR / "config.yaml"
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    for key in ("as_of", "window_start", "window_end"):
        if isinstance(cfg[key], str):
            cfg[key] = dt.date.fromisoformat(cfg[key])
    return cfg


def pack_date(cfg):
    """The last Monday on or before the end of the window."""
    d = cfg["window_end"]
    return d - dt.timedelta(days=d.weekday())
