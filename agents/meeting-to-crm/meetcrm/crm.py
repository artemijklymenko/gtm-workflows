"""A stand-in for the CRM: deal records, field history, and idempotent writes.

Every write goes through `write(proposal)`, the writer handed to the approval queue. A write is keyed on the
proposal id, so running it twice changes nothing. A change to close date, amount or seats carries the old value it was
approved against. If the record no longer holds that value the write is refused, because the facts moved after the
approval was given.
"""
import csv
from pathlib import Path

from agentkit.approval import ApprovalError, fingerprint

FINAL_COLS = ["deal_id", "account_id", "account_name", "owner_ae_id", "stage", "forecast_category", "amount_eur", "seats", "close_date", "next_step",
              "next_step_date", "last_meeting_date", "last_meeting_summary", "stakeholders", "competitor", "risks", "meetings_logged"]
HISTORY_COLS = ["seq", "ts", "deal_id", "field", "old", "new", "source_note", "proposal_id", "applied_by"]


class StaleWrite(Exception):
    """The record changed since the proposal was made."""


class CrmError(Exception):
    """A write that cannot be applied (unknown deal, unknown action)."""


class NotApproved(CrmError):
    """A forecast field write with no matching approved proposal behind it. The writer itself refuses, so the gate
    does not rest on the caller going through the queue."""


FORECAST_ACTIONS = ("crm_update_close_date", "crm_update_amount", "crm_update_seats")
NOT_A_PERSON = ("auto", "system", "")


def _split(s):
    return [x for x in (s or "").split(";") if x]


class CrmStandIn:
    def __init__(self, rows, clock, queue=None):
        self.clock, self.queue = clock, queue
        self.deals = {}
        for r in rows:
            d = dict(r)
            d["amount_eur"], d["seats"] = int(r["amount_eur"]), int(r["seats"])
            d["stakeholders"], d["risks"], d["competitor"] = _split(r["stakeholders"]), _split(r["risks"]), r["competitor"] or ""
            d["last_meeting_summary"], d["meetings_logged"] = r.get("last_meeting_summary", ""), int(r.get("meetings_logged") or 0)
            self.deals[d["deal_id"]] = d
        self.history = []
        self.applied = {}

    # ---- reading --------------------------------------------------------------------------------------------------

    def view(self, deal_id):
        """The record as the extract step sees it."""
        d = self.deals[deal_id]
        return {"deal_id": deal_id, "account_name": d["account_name"], "stage": d["stage"], "forecast_category": d["forecast_category"],
                "amount_eur": d["amount_eur"], "seats": d["seats"], "close_date": d["close_date"], "next_step": d["next_step"] or None,
                "next_step_date": d["next_step_date"] or None, "stakeholders": list(d["stakeholders"]), "competitor": ";".join(d["competitor"].split(";")) if d["competitor"] else None,
                "risks": list(d["risks"])}

    def open_deals(self):
        return {k: {"account_id": v["account_id"], "status": "open"} for k, v in self.deals.items()}

    def _require_approval(self, prop):
        """Close date, amount and seats (and any change that was sent to a person for review) move only for a stored proposal that a named person approved, with this exact content."""
        if self.queue is None:
            raise NotApproved("no approval queue is attached, so a forecast field cannot be written")
        try:
            stored = self.queue.get(prop.get("id"))
        except ApprovalError as e:
            raise NotApproved(f"no stored proposal behind this write: {e}")
        now = fingerprint(prop.get("action"), prop.get("target"), prop.get("payload"))
        if stored["status"] != "approved" or stored["approved_fingerprint"] != now or stored["fingerprint"] != now:
            raise NotApproved(f"proposal {stored['id']} is {stored['status']} and does not match the content being written")
        who = stored.get("decided_by") or ""
        if who in NOT_A_PERSON or who == stored.get("proposed_by") or who.startswith("agent:"):
            raise NotApproved(f"proposal {stored['id']} was not approved by a person")

    # ---- writing --------------------------------------------------------------------------------------------------

    def _set(self, d, field, new, prop):
        old = d[field]
        old_s = ";".join(old) if isinstance(old, list) else old
        d[field] = new
        new_s = ";".join(new) if isinstance(new, list) else new
        if str(old_s) == str(new_s):
            return
        self.history.append({"seq": len(self.history) + 1, "ts": self.clock.iso(), "deal_id": d["deal_id"], "field": field, "old": old_s, "new": new_s,
                             "source_note": prop["payload"].get("note_id", ""), "proposal_id": prop["id"], "applied_by": prop["decided_by"] or "auto"})

    def write(self, prop):
        """The writer for the approval queue. Returns a small result dict. Safe to call twice for one proposal."""
        if prop["id"] in self.applied:
            return {"skipped": "already applied", **self.applied[prop["id"]]}
        p = prop["payload"]
        d = self.deals.get(p.get("deal_id"))
        if d is None:
            raise CrmError(f"unknown deal {p.get('deal_id')!r}")
        base = prop["action"].removesuffix("_review")
        if base in FORECAST_ACTIONS or prop["action"].endswith("_review"):
            self._require_approval(prop)
        n0 = len(self.history)
        if base == "crm_log_meeting":
            if p["meeting_date"] > d["last_meeting_date"]:
                self._set(d, "last_meeting_date", p["meeting_date"], prop)
            self._set(d, "last_meeting_summary", p["summary"], prop)
            d["meetings_logged"] += 1
            self.history.append({"seq": len(self.history) + 1, "ts": self.clock.iso(), "deal_id": d["deal_id"], "field": "meeting_log", "old": "",
                                 "new": f"{p['note_id']} {p['meeting_date']}", "source_note": p["note_id"], "proposal_id": prop["id"], "applied_by": prop["decided_by"] or "auto"})
        elif base == "crm_set_next_step":
            self._set(d, "next_step", p["text"], prop)
            self._set(d, "next_step_date", p["date"] or "", prop)
        elif base == "crm_add_stakeholder":
            entry = f"{p['text']}:{p['role']}"
            rest = [s for s in d["stakeholders"] if s.split(":")[0].lower() != p["text"].lower()]
            self._set(d, "stakeholders", rest + [entry], prop)
        elif base == "crm_add_risk":
            if p["category"] not in d["risks"]:
                self._set(d, "risks", d["risks"] + [p["category"]], prop)
        elif base == "crm_set_competitor":
            have = _split(d["competitor"])
            if p["text"] not in have:
                self._set(d, "competitor", ";".join(have + [p["text"]]), prop)
        elif base in ("crm_update_close_date", "crm_update_amount", "crm_update_seats"):
            field = {"crm_update_close_date": "close_date", "crm_update_amount": "amount_eur", "crm_update_seats": "seats"}[base]
            if d[field] != p["old"]:
                raise StaleWrite(f"{field} is now {d[field]!r}, the approval was for {p['old']!r}")
            self._set(d, field, p["new"], prop)
        else:
            raise CrmError(f"unknown action {prop['action']!r}")
        result = {"deal_id": d["deal_id"], "fields_written": len(self.history) - n0}
        self.applied[prop["id"]] = result
        return result

    # ---- files ----------------------------------------------------------------------------------------------------

    def write_files(self, out_dir):
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        with open(out / "crm_deals_final.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FINAL_COLS, lineterminator="\n")
            w.writeheader()
            for did in sorted(self.deals):
                d = self.deals[did]
                row = {k: d.get(k, "") for k in FINAL_COLS}
                for k in ("stakeholders", "risks"):
                    row[k] = ";".join(d[k])
                w.writerow(row)
        with open(out / "field_history.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=HISTORY_COLS, lineterminator="\n")
            w.writeheader()
            w.writerows(self.history)
