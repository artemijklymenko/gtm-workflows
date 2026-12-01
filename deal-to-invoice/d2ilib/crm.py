"""The CRM side: closed-won deals, accepted quotes, quote lines, customers. Read from the shared data, never written."""
import csv
from collections import defaultdict
from pathlib import Path

from .config import REPO_ROOT


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Crm:
    def __init__(self, deals, quotes, lines, customers, accounts):
        self.deals = {d["deal_id"]: d for d in deals}
        self.quotes = {q["quote_id"]: q for q in quotes}
        self.quote_by_deal = {}
        for q in quotes:
            self.quote_by_deal.setdefault(q["deal_id"], q)
        self.lines = defaultdict(list)
        for ln in lines:
            self.lines[ln["quote_id"]].append(ln)
        for v in self.lines.values():
            v.sort(key=lambda r: int(r["line_number"]))
        self.accounts = {a["account_id"]: a for a in accounts}
        self.customer_by_account = {c["account_id"]: c for c in customers}

    def customer_id(self, deal_id):
        return self.customer_by_account[self.deals[deal_id]["account_id"]]["customer_id"]

    def country(self, deal_id):
        return self.accounts[self.deals[deal_id]["account_id"]]["country"]

    def account_name(self, deal_id):
        return self.accounts[self.deals[deal_id]["account_id"]]["name"]


def load_crm(cfg, data_dir=None):
    d = Path(data_dir) if data_dir else REPO_ROOT / cfg["data_dir"]
    return Crm(read_csv(d / "deals.csv"), read_csv(d / "quotes.csv"), read_csv(d / "quote_line_items.csv"),
               read_csv(d / "customers.csv"), read_csv(d / "accounts.csv"))


def scope_deals(crm, cfg):
    """Closed-won deals that closed in the window and have an accepted quote, sorted by id."""
    s = cfg["scope"]
    lo, hi = str(s["window_start"]), str(s["window_end"])
    out = []
    for did, d in crm.deals.items():
        q = crm.quote_by_deal.get(did)
        if d["outcome"] == "won" and lo <= d["close_date"] <= hi and q and q["status"] == s["quote_status"]:
            out.append(did)
    return sorted(out)


def scope_counts(crm, cfg):
    """How many closed-won deals there are, and why some are left out."""
    s = cfg["scope"]
    lo, hi = str(s["window_start"]), str(s["window_end"])
    won = [d for d in crm.deals.values() if d["outcome"] == "won"]
    in_window = [d for d in won if lo <= d["close_date"] <= hi]
    scoped = scope_deals(crm, cfg)
    return {"won_all": len(won), "won_in_window": len(in_window), "in_scope": len(scoped),
            "left_out_no_quote": len([d for d in in_window if d["deal_id"] not in crm.quote_by_deal]),
            "left_out_before_window": len(won) - len(in_window)}
