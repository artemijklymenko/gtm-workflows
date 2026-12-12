"""Load the Nethbrook CSV files and the config. Standard library plus PyYAML only."""
import csv
from collections import defaultdict
from pathlib import Path

import yaml

PROJECT_DIR = Path(__file__).resolve().parent.parent


def find_repo_root():
    """Walk up from this file to the folder that holds data/out/accounts.csv."""
    for folder in Path(__file__).resolve().parents:
        if (folder / "data" / "out" / "accounts.csv").is_file():
            return folder
    raise FileNotFoundError("repo root not found: no parent folder holds data/out/accounts.csv")


REPO_ROOT = find_repo_root()
DATA_DIR = REPO_ROOT / "data" / "out"


def load_config(path=None):
    """Read config.yaml into a dict."""
    with open(path or PROJECT_DIR / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_csv(name, data_dir=None):
    """Read one CSV from the data folder into a list of dicts (all values stay strings)."""
    with open(Path(data_dir or DATA_DIR) / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _num(value):
    """Turn a CSV string into a float, or None when the cell is blank."""
    return None if value in ("", None) else float(value)


def load_customers(data_dir=None):
    """Customers keyed by id, with money as floats and the CSM name added."""
    reps = {r["rep_id"]: r["name"] for r in read_csv("reps", data_dir)}
    out = {}
    for r in read_csv("customers", data_dir):
        r["arr_booked_eur"] = float(r["arr_booked_eur"])
        r["arr_current_eur"] = float(r["arr_current_eur"])
        r["csm_name"] = reps.get(r["csm_id"], r["csm_id"])
        out[r["customer_id"]] = r
    return out


def load_accounts(data_dir=None):
    """Account names keyed by account id."""
    return {r["account_id"]: r for r in read_csv("accounts", data_dir)}


def load_health_inputs(data_dir=None):
    """Monthly health inputs per customer, oldest month first, numbers converted."""
    by_customer = defaultdict(list)
    for r in read_csv("customer_health_inputs_monthly", data_dir):
        by_customer[r["customer_id"]].append({
            "customer_id": r["customer_id"],
            "month": r["month"],
            "seats_purchased": float(r["seats_purchased"]),
            "active_seats": float(r["active_seats"]),
            "weekly_usage_trend_pct": float(r["weekly_usage_trend_pct"]),
            "tickets_opened": float(r["tickets_opened"]),
            "invoice_days_late_90d": float(r["invoice_days_late_90d"]),
            "last_exec_touch_date": r["last_exec_touch_date"],
            "survey_score": _num(r["survey_score"]),
        })
    for rows in by_customer.values():
        rows.sort(key=lambda x: x["month"])
    return dict(by_customer)


def load_solutions(data_dir=None):
    """Solutions keyed by id; effort is an int."""
    out = {}
    for r in read_csv("solutions", data_dir):
        r["effort"] = int(r["effort"])
        out[r["solution_id"]] = r
    return out


def load_requests(data_dir=None):
    """Solution requests as a list of dicts with the three scores as ints."""
    rows = read_csv("solution_requests", data_dir)
    for r in rows:
        for k in ("value_to_customer", "value_to_us", "effort"):
            r[k] = int(r[k])
    return rows
