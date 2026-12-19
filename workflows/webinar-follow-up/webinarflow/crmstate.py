"""The CRM as it stood at a moment: open deals, customers, owners. Reads the shared tables with dates, never a current-state flag where a dated field exists."""
from pathlib import Path

from .common import REPO_ROOT, read_csv

CLOSED = ("Closed Won", "Closed Lost")


class CRMState:
    def __init__(self, data_dir=None, repo=REPO_ROOT, inputs_dir=None):
        d = Path(data_dir) if data_dir else Path(repo) / "data" / "out"
        self.accounts = {r["account_id"]: r for r in read_csv(d / "accounts.csv")}
        self.deals = {r["deal_id"]: r for r in read_csv(d / "deals.csv")}
        self.reps = {r["rep_id"]: r for r in read_csv(d / "reps.csv")}
        self.segments = {r["segment_id"]: r for r in read_csv(d / "segments.csv")}
        self.customers = {r["account_id"]: r for r in read_csv(d / "customers.csv")}
        self.history = {}
        for r in read_csv(d / "deal_stage_history.csv"):
            self.history.setdefault(r["deal_id"], []).append(r)
        for k in self.history:
            self.history[k].sort(key=lambda x: int(x["change_seq"]))
        self.deals_by_account = {}
        for did in sorted(self.deals):
            self.deals_by_account.setdefault(self.deals[did]["account_id"], []).append(did)

    def deal_at(self, deal_id, at):
        """(stage, amount) at the datetime string `at`, or None if the deal did not exist yet."""
        cur = None
        for h in self.history.get(deal_id, []):
            if h["changed_at"] <= at:
                cur = (h["to_stage"], float(h["amount_eur"]))
        return cur

    def open_deal(self, account_id, at):
        """The open deal with the largest amount at `at`, or None."""
        best = None
        for did in self.deals_by_account.get(account_id, []):
            s = self.deal_at(did, at)
            if s and s[0] not in CLOSED:
                cand = {"deal_id": did, "stage": s[0], "amount_eur": s[1], "owner_ae_id": self.deals[did]["owner_ae_id"], "source": self.deals[did]["source"]}
                if best is None or (cand["amount_eur"], cand["deal_id"]) > (best["amount_eur"], best["deal_id"]):
                    best = cand
        return best

    def customer_at(self, account_id, at):
        c = self.customers.get(account_id)
        if not c or c["contract_start_date"] > at[:10]:
            return None
        if c["status"] == "churned" and c["churn_or_downgrade_date"] and c["churn_or_downgrade_date"] <= at[:10]:
            return None
        return c

    def rep_name(self, rep_id):
        return self.reps[rep_id]["name"] if rep_id in self.reps else ""

    def segment_for(self, vertical, employees):
        for sid in sorted(self.segments):
            s = self.segments[sid]
            if s["vertical"] == vertical and int(s["min_employees"]) <= employees <= int(s["max_employees"]):
                return sid
        return None
