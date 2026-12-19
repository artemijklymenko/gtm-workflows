"""Rules that match a change to customers and open deals, from the shared data. No model step here."""
import csv
from datetime import date, timedelta
from pathlib import Path

STAGE_ORDER = ["Discovery", "Qualified", "Solution Fit", "Proposal", "Negotiation"]
FILES = ("reps", "accounts", "deals", "customers", "solutions", "solution_requests", "segments", "deal_stage_history")


class SharedDataError(Exception):
    pass


def load_shared(data_dir):
    data_dir = Path(data_dir)
    out = {}
    for name in FILES:
        path = data_dir / f"{name}.csv"
        if not path.is_file():
            raise SharedDataError(f"shared data file not found: {path.name}")
        with open(path, newline="", encoding="utf-8") as f:
            out[name] = list(csv.DictReader(f))
    return out


def _stage_on(history, deal_id, end_dt):
    rows = [r for r in history.get(deal_id, []) if r["changed_at"] < end_dt]
    return rows[-1]["to_stage"] if rows else None


class Matcher:
    def __init__(self, shared, cfg):
        self.cfg = cfg["notes"]
        self.reps = {r["rep_id"]: r for r in shared["reps"]}
        self.accounts = {a["account_id"]: a for a in shared["accounts"]}
        self.deals = shared["deals"]
        self.deal_by_id = {d["deal_id"]: d for d in shared["deals"]}
        self.customers = shared["customers"]
        self.solutions = {s["name"]: s["solution_id"] for s in shared["solutions"]}
        self.requests = shared["solution_requests"]
        self.seg_by_name = {s["name"]: s["segment_id"] for s in shared["segments"]}
        self.history = {}
        for r in sorted(shared["deal_stage_history"], key=lambda r: (r["deal_id"], int(r["change_seq"]))):
            self.history.setdefault(r["deal_id"], []).append(r)

    def segment_ids(self, segments_text):
        if not segments_text or segments_text.strip().lower() == "all":
            return set(self.seg_by_name.values())
        names = [s.strip() for s in segments_text.split(",")]
        return {self.seg_by_name[n] for n in names if n in self.seg_by_name}

    def customers_for(self, change, sunday):
        sid = self.solutions.get(change["capability"])
        if not sid:
            return []
        found = {}
        for r in sorted(self.requests, key=lambda r: (r["requested_date"], r["request_id"])):
            if r["solution_id"] != sid or r["requested_date"] > sunday or r["stage"] not in self.cfg["open_request_stages"]:
                continue
            found[r["customer_id"]] = r
        out = []
        for c in sorted(self.customers, key=lambda c: c["customer_id"]):
            r = found.get(c["customer_id"])
            if not r or c["contract_start_date"] > sunday:
                continue
            if c["status"] == "churned" and (c["churn_or_downgrade_date"] or "9999") <= sunday:
                continue
            deal = self.deal_by_id.get(c["first_won_deal_id"], {})
            acct = self.accounts.get(c["account_id"], {})
            tier = deal.get("tier", "")
            out.append({"customer_id": c["customer_id"], "account_id": c["account_id"], "name": acct.get("name", ""), "tier": tier,
                        "eligible": tier in change["tiers"], "request_id": r["request_id"], "requested_date": r["requested_date"],
                        "request_stage": r["stage"], "owner": acct.get("owner_ae_id", ""), "csm": c["csm_id"]})
        return out

    def deals_for(self, change, sunday):
        segs = self.segment_ids(change["segments"])
        end = (date.fromisoformat(sunday) + timedelta(days=1)).isoformat() + "T00:00:00"
        out = []
        for d in self.deals:
            if d["created_date"] > sunday or d["segment_id"] not in segs or d["tier"] not in change["tiers"]:
                continue
            if d["outcome"] != "open" and (d["close_date"] or "0000") <= sunday:
                continue                              # already won or lost by the end of the week
            stage = _stage_on(self.history, d["deal_id"], end)
            if stage not in self.cfg["deal_stages"]:
                continue
            acct = self.accounts.get(d["account_id"], {})
            out.append({"deal_id": d["deal_id"], "account_id": d["account_id"], "name": acct.get("name", ""), "tier": d["tier"], "stage": stage,
                        "amount_eur": int(float(d["amount_eur"] or 0)), "segment_id": d["segment_id"], "owner": d["owner_ae_id"]})
        out.sort(key=lambda x: (-STAGE_ORDER.index(x["stage"]), -x["amount_eur"], x["deal_id"]))
        return out

    def match(self, change, sunday):
        """{owner id: {"customers": [...], "deals": [...]}} with the caps applied per owner."""
        if change["kind"] != "release":
            return {}
        by_owner = {}
        for c in self.customers_for(change, sunday):
            by_owner.setdefault(c["owner"], {"customers": [], "deals": []})["customers"].append(c)
        for d in self.deals_for(change, sunday):
            by_owner.setdefault(d["owner"], {"customers": [], "deals": []})["deals"].append(d)
        for v in by_owner.values():
            v["customers"] = v["customers"][:self.cfg["max_customers_per_rep_per_change"]]
            v["deals"] = v["deals"][:self.cfg["max_deals_per_rep_per_change"]]
        return {k: by_owner[k] for k in sorted(by_owner)}
