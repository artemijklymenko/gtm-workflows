"""The CRM stand-in the pipeline reads: shared accounts, deals, customers, reps, plus the build's own roster changes, absences, domains and contacts."""
from datetime import date, timedelta
from pathlib import Path

from .common import ROOT, as_date, read_csv


class Rep:
    def __init__(self, row):
        self.rep_id = row["rep_id"]
        self.name = row["name"]
        self.role = row["role"]
        self.segments = [s for s in (row.get("segments_covered") or "").split(";") if s]
        self.manager_id = row.get("manager_id") or ""
        self.start = as_date(row["start_date"])
        self.end = None                       # first day the rep is no longer employed

    def employed(self, d):
        return self.start <= d and (self.end is None or d < self.end)


class Crm:
    def __init__(self, data_dir=None, inputs_dir=None):
        data_dir = Path(data_dir) if data_dir else ROOT / "data" / "out"
        inputs_dir = Path(inputs_dir)
        self.accounts = {r["account_id"]: r for r in read_csv(data_dir / "accounts.csv")}
        self.customers = {r["account_id"]: r for r in read_csv(data_dir / "customers.csv")}
        self.segments = {r["segment_id"]: r for r in read_csv(data_dir / "segments.csv")}
        deals = read_csv(data_dir / "deals.csv")
        self.open_deals = {}
        for d in sorted(deals, key=lambda r: (r["created_date"], r["deal_id"])):
            if d["outcome"] == "open":
                self.open_deals[d["account_id"]] = d          # the newest open deal wins
        self.reps = {}
        for r in read_csv(data_dir / "reps.csv"):
            self.reps[r["rep_id"]] = Rep(r)
        for ch in self._rows(inputs_dir / "roster_changes.csv"):
            if ch["event"] == "joined":
                self.reps[ch["rep_id"]] = Rep({"rep_id": ch["rep_id"], "name": ch["name"], "role": ch["role"], "segments_covered": ch["segments_covered"],
                                               "manager_id": "R03" if ch["role"] == "Account Executive" else "R01", "start_date": ch["date"]})
            elif ch["event"] == "left" and ch["rep_id"] in self.reps:
                self.reps[ch["rep_id"]].end = as_date(ch["date"])
        self.absences = {}
        for a in self._rows(inputs_dir / "rep_absences.csv"):
            self.absences.setdefault(a["rep_id"], []).append((as_date(a["start_date"]), as_date(a["end_date"])))
        self.domain_account = {r["domain"]: r["account_id"] for r in self._rows(inputs_dir / "account_domains.csv")}
        self.contact_account = {r["email"].lower(): r["account_id"] for r in self._rows(inputs_dir / "contacts.csv")}
        self.vertical_of_segment = {k: v["vertical"] for k, v in self.segments.items()}

    @staticmethod
    def _rows(path):
        return read_csv(path) if Path(path).is_file() else []

    def absent(self, rep_id, d):
        return any(a <= d <= b for a, b in self.absences.get(rep_id, []))

    def employed(self, rep_id, d):
        rep = self.reps.get(rep_id)
        return bool(rep and rep.employed(d))

    def by_role(self, role):
        return sorted((r for r in self.reps.values() if r.role == role), key=lambda r: r.rep_id)
