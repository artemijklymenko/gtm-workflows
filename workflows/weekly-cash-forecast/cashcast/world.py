"""Customer facts from the shared data, with the time rule applied: a fact is known on a Monday only if it happened before it."""
from collections import defaultdict
from decimal import Decimal

from .util import ROOT, add_months, cents, parse_date, read_csv


class World:
    def __init__(self, data_dir=None):
        d = ROOT / "data" / "out" if data_dir is None else data_dir
        self.customers = {r["customer_id"]: r for r in read_csv(d / "customers.csv")}
        self.accounts = {r["account_id"]: r for r in read_csv(d / "accounts.csv")}
        self.reps = {r["rep_id"]: r for r in read_csv(d / "reps.csv")}
        self.health = defaultdict(list)
        for h in read_csv(d / "customer_health_inputs_monthly.csv"):
            self.health[h["customer_id"]].append(h)
        for rows in self.health.values():
            rows.sort(key=lambda h: h["month"])

    def name(self, cid):
        c = self.customers.get(cid)
        return self.accounts[c["account_id"]]["name"] if c else cid

    def segment(self, cid):
        return self.customers[cid]["segment_id"]

    def event_date(self, cid):
        raw = self.customers[cid]["churn_or_downgrade_date"]
        return parse_date(raw) if raw else None

    def churned_known(self, cid, cut):
        c = self.customers[cid]
        dt = self.event_date(cid)
        return c["status"] == "churned" and dt is not None and dt < cut

    def churn_date_known(self, cid, cut):
        return self.event_date(cid) if self.churned_known(cid, cut) else None

    def downgrade_known(self, cid, cut):
        """Returns (date, annual amount after downgrade) when the downgrade date is before cut, else None."""
        c = self.customers[cid]
        dt = self.event_date(cid)
        if c["status"] == "downgraded" and dt is not None and dt < cut:
            return dt, cents(c["arr_current_eur"])
        return None

    def latest_health(self, cid, cut):
        """Latest monthly health row known on cut. The row for a month is known from the first day of the next month."""
        best = None
        for h in self.health.get(cid, []):
            if add_months(parse_date(h["month"]), 1) <= cut:
                best = h
        return best

    def usage_share(self, row):
        if row is None or not row["seats_purchased"] or int(row["seats_purchased"]) == 0:
            return None
        return int(row["active_seats"]) / int(row["seats_purchased"])

    def days_late_90(self, row):
        return float(row["invoice_days_late_90d"] or 0) if row else None
