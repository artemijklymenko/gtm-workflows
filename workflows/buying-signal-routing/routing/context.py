"""Reference data the pipeline reads: shared tables from data/out and the generated inputs. Never the answer file.

Every question the pipeline asks of this data takes a date, and the answer uses only rows dated on or before it.
"""
from collections import defaultdict

from .common import REPO_ROOT, parse_date, read_csv


class Context:
    def __init__(self, accounts, deals_by_account, churn, dnc, domain_to_account, reps, rep_status):
        self.accounts = accounts                    # id -> dict (created: date, owner, segment, field_workers, tooling, name)
        self.deals_by_account = deals_by_account    # id -> list of dict (deal_id, created, close, outcome, source)
        self.churn = churn                          # id -> date a customer churned
        self.dnc = dnc                              # id -> date the do-not-contact flag took effect
        self.domain_to_account = domain_to_account  # host -> id
        self.reps = reps                            # id -> dict (role, manager, segments: set)
        self.rep_status = rep_status                # id -> list of (status, from_date, to_date or None)
        self.segment_aes = defaultdict(list)
        for rid, r in sorted(reps.items()):
            if r["role"] == "Account Executive":
                for seg in r["segments"]:
                    self.segment_aes[seg].append(rid)

    def known(self, acct, day):
        return self.accounts[acct]["created"] <= day

    def rep_state(self, rep, day):
        """'' when available, else 'leave' or 'left'."""
        state = ""
        for status, start, end in self.rep_status.get(rep, []):
            if start <= day and (end is None or day <= end):
                state = status
        return state


def load_context(cfg, data_dir=None, inputs_dir=None):
    data_dir = data_dir or REPO_ROOT / cfg["data_dir"]
    inputs_dir = inputs_dir or REPO_ROOT / cfg["inputs_dir"]
    accounts = {}
    for a in read_csv(data_dir / "accounts.csv"):
        accounts[a["account_id"]] = {
            "account_id": a["account_id"], "name": a["name"], "segment": a["segment_id"], "owner": a["owner_ae_id"],
            "created": parse_date(a["created_date"]), "field_workers": int(a["field_workers"]),
            "tooling": a["current_tooling"], "employees": int(a["employees"])}
    deals = defaultdict(list)
    for d in read_csv(data_dir / "deals.csv"):
        deals[d["account_id"]].append({
            "deal_id": d["deal_id"], "created": parse_date(d["created_date"]),
            "close": parse_date(d["close_date"]) if d["close_date"] else None,
            "outcome": d["outcome"], "source": d["source"], "cohort": d["cohort"]})
    churn = {c["account_id"]: parse_date(c["churn_or_downgrade_date"]) for c in read_csv(data_dir / "customers.csv")
             if c["status"] == "churned" and c["churn_or_downgrade_date"]}
    reps = {r["rep_id"]: {"role": r["role"], "manager": r["manager_id"], "name": r["name"],
                          "segments": [s for s in r["segments_covered"].split(";") if s]}
            for r in read_csv(data_dir / "reps.csv")}
    dnc = {r["account_id"]: parse_date(r["do_not_contact_from"]) for r in read_csv(inputs_dir / "account_flags.csv")}
    domains = {r["domain"]: r["account_id"] for r in read_csv(inputs_dir / "account_domains.csv") if r["domain"]}
    status = defaultdict(list)
    for r in read_csv(inputs_dir / "rep_status.csv"):
        status[r["rep_id"]].append((r["status"], parse_date(r["from_date"]), parse_date(r["to_date"]) if r["to_date"] else None))
    return Context(accounts, dict(deals), churn, dnc, domains, reps, dict(status))


def read_signal_rows(cfg, inputs_dir=None):
    inputs_dir = inputs_dir or REPO_ROOT / cfg["inputs_dir"]
    return read_csv(inputs_dir / "signals.csv")
