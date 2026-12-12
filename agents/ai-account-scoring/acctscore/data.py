"""Load accounts and deals from CSV and pick the training history."""
import csv
from pathlib import Path


def read_csv(path):
    """Return a CSV file as a list of dicts (all values are strings)."""
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_accounts(folder):
    """Accounts keyed by account_id, with numeric fields converted."""
    out = {}
    for row in read_csv(Path(folder) / "accounts.csv"):
        for k in ("employees", "field_workers", "number_of_sites"):
            row[k] = int(row[k]) if row[k] != "" else None
        out[row["account_id"]] = row
    return out


def load_deals(folder):
    """All deals as a list of dicts."""
    return read_csv(Path(folder) / "deals.csv")


def training_deals(deals, cfg):
    """Closed new-business deals from the cohort the data dictionary says to use.

    Excluded: open deals (no outcome yet), expansions (not new accounts),
    pre_window and legacy_customer cohorts (survivorship: early losses are missing).
    """
    d = cfg["data"]
    return [x for x in deals
            if x["cohort"] == d["training_cohort"]
            and x["source"] in d["training_sources"]
            and x["outcome"] in ("won", "lost")]
