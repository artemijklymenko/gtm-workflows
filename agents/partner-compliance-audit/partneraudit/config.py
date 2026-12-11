"""Paths, config and shared reference data. The repo root is found by walking up to data/out/accounts.csv."""
import csv
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))


def repo_root(start=None):
    here = Path(start if start is not None else __file__).resolve()
    for folder in [here] + list(here.parents):
        if (folder / "data" / "out" / "accounts.csv").is_file():
            return folder
    raise FileNotFoundError("no folder above this file contains data/out/accounts.csv")


ROOT = repo_root()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class SetupError(Exception):
    """An input the whole run needs is missing or unreadable."""


def load_yaml(path, what):
    p = Path(path)
    if not p.is_file():
        raise SetupError(f"{what} not found: {p.name}")
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise SetupError(f"{what} is not valid YAML: {str(e)[:100]}")
    if not isinstance(data, dict):
        raise SetupError(f"{what} must be a mapping")
    return data


def load_config(build=HERE):
    return load_yaml(Path(build) / "config.yaml", "config.yaml")


def read_csv(path, what="file"):
    p = Path(path)
    if not p.is_file():
        raise SetupError(f"{what} not found: {p.name}")
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def load_products():
    """Published names and list prices, from the shared data."""
    rows = read_csv(ROOT / "data" / "out" / "products.csv", "products.csv")
    return [{"name": r["name"], "tier": r["tier"], "kind": r["kind"], "unit": r["unit"], "price": float(r["list_price"])} for r in rows]


def customer_accounts():
    """(account_id, name) of accounts that are customers, from the shared data."""
    cust = {r["account_id"] for r in read_csv(ROOT / "data" / "out" / "customers.csv", "customers.csv")}
    return [(r["account_id"], r["name"]) for r in read_csv(ROOT / "data" / "out" / "accounts.csv", "accounts.csv") if r["account_id"] in cust]
