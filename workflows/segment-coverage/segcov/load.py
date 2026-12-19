"""Load the CSV files and decide which deals count. Standard library only."""
import csv
import datetime as dt
import os

import yaml


def find_repo_root():
    """Walk up from this file to the folder that holds data/out/accounts.csv."""
    folder = os.path.dirname(os.path.abspath(__file__))
    while True:
        if os.path.isfile(os.path.join(folder, "data", "out", "accounts.csv")):
            return folder
        parent = os.path.dirname(folder)
        if parent == folder:
            raise FileNotFoundError("repo root not found: no parent folder holds data/out/accounts.csv")
        folder = parent


def load_config(path):
    """Read config.yaml and attach the absolute data directory (data_dir is relative to the repo root)."""
    with open(path) as f:
        cfg = yaml.safe_load(f)
    cfg["data_dir_abs"] = os.path.normpath(os.path.join(find_repo_root(), cfg["data_dir"]))
    return cfg


def read_csv(path):
    """Read a CSV into a list of dicts."""
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def parse_date(text):
    """Parse YYYY-MM-DD (also accepts a date object)."""
    if isinstance(text, dt.date):
        return text
    return dt.date.fromisoformat(text[:10])


def parse_ts(text):
    """Parse YYYY-MM-DDTHH:MM:SS."""
    return dt.datetime.fromisoformat(text)


def load_tables(data_dir):
    """Load the tables the model needs, with numbers and dates converted."""
    reps = read_csv(os.path.join(data_dir, "reps.csv"))
    segments = read_csv(os.path.join(data_dir, "segments.csv"))
    accounts = read_csv(os.path.join(data_dir, "accounts.csv"))
    deals = read_csv(os.path.join(data_dir, "deals.csv"))
    history = read_csv(os.path.join(data_dir, "deal_stage_history.csv"))
    snapshots = read_csv(os.path.join(data_dir, "deal_snapshots_weekly.csv"))
    for d in deals:
        d["amount_eur"] = float(d["amount_eur"])
        d["created_date"] = parse_date(d["created_date"])
        d["close_date"] = parse_date(d["close_date"]) if d["close_date"] else None
    for sn in snapshots:
        sn["snapshot_date"] = parse_date(sn["snapshot_date"])
    for h in history:
        h["changed_at"] = parse_ts(h["changed_at"])
        h["change_seq"] = int(h["change_seq"])
        h["amount_eur"] = float(h["amount_eur"])
    for r in reps:
        r["start_date"] = parse_date(r["start_date"])
        r["covered"] = [s for s in r["segments_covered"].split(";") if s]
        r["quota"] = float(r["annual_quota_eur"]) if r["annual_quota_eur"] else None
    return {"reps": reps, "segments": segments, "accounts": accounts,
            "deals": deals, "history": history, "snapshots": snapshots}


def deals_in_scope(deals, cfg, new_business_only=True, closed_only=False, closed_by=None):
    """Filter deals: in-window cohort, optionally new business, closed, closed on or before a date."""
    cohort = cfg["deals"]["cohort_in_scope"]
    sources = set(cfg["deals"]["new_business_sources"])
    out = []
    for d in deals:
        if d["cohort"] != cohort:
            continue
        if new_business_only and d["source"] not in sources:
            continue
        if closed_only and d["outcome"] == "open":
            continue
        if closed_by is not None and d["outcome"] != "open" and d["close_date"] > closed_by:
            continue
        if closed_by is not None and d["outcome"] == "open":
            continue
        out.append(d)
    return out


def ae_reps(reps):
    """Account executives only."""
    return [r for r in reps if r["role"] == "Account Executive"]


def current_map(reps):
    """Current coverage: rep_id -> set of segment ids."""
    return {r["rep_id"]: set(r["covered"]) for r in ae_reps(reps)}
