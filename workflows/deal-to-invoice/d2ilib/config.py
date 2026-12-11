"""Load config.yaml. Datetimes in fault windows are parsed here."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent.parent


def find_repo_root():
    """Walk up from this file to the folder that holds data/out/accounts.csv."""
    for folder in Path(__file__).resolve().parents:
        if (folder / "data" / "out" / "accounts.csv").is_file():
            return folder
    raise FileNotFoundError("repo root not found: no parent folder holds data/out/accounts.csv")


REPO_ROOT = find_repo_root()
CONFIG_PATH = HERE / "config.yaml"


def parse_dt(value):
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def _parse_windows(faults):
    for key in ("outage", "slow", "worker_down"):
        w = faults.get(key)
        if w:
            w["start"], w["end"] = parse_dt(w["start"]), parse_dt(w["end"])
    return faults


def load_config(path=None):
    with open(path or CONFIG_PATH, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    _parse_windows(cfg["faults"])
    _parse_windows(cfg["chaos"])
    _parse_windows(cfg["scenarios"])
    return cfg


def fault_profile(cfg, names):
    """Faults config with only the named faults on. `names` is a subset of FAULT_NAMES; the stress rates come from cfg['chaos']."""
    c = cfg["chaos"]
    out = {"timeout_rate": 0.0, "lost_response_rate": 0.0, "duplicate_delivery_rate": 0.0, "reject_rate": 0.0, "outage": None, "slow": None}
    for n in names:
        if n in ("timeout", "lost_response", "duplicate_delivery", "reject"):
            out[n + "_rate"] = c[n + "_rate"]
        elif n in ("outage", "slow"):
            out[n] = deepcopy(c[n])
        else:
            raise ValueError(f"unknown fault {n}")
    return out


FAULT_NAMES = ["timeout", "lost_response", "duplicate_delivery", "reject", "outage", "slow"]
