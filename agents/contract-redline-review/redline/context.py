"""Deal context from the shared data: size, country, owner. Read-only."""
import csv
from pathlib import Path


def load_deal_table(root):
    data = Path(root) / "data" / "out"
    accounts = {r["account_id"]: r for r in csv.DictReader(open(data / "accounts.csv", newline=""))}
    reps = {r["rep_id"]: r["name"] for r in csv.DictReader(open(data / "reps.csv", newline=""))}
    deals = {}
    for r in csv.DictReader(open(data / "deals.csv", newline="")):
        acc = accounts.get(r["account_id"], {})
        deals[r["deal_id"]] = {"deal_id": r["deal_id"], "amount_eur": int(float(r["amount_eur"])), "term_months": int(r["contract_term_months"] or 0),
                               "country": acc.get("country", ""), "account": acc.get("name", ""), "owner": reps.get(r["owner_ae_id"], r["owner_ae_id"]),
                               "stage": r["current_stage"], "outcome": r["outcome"]}
    return deals
