"""The playbook: load it, check it, and answer questions about it.

Protects against: a playbook with a band that names a missing position, a fallback without wording, an unknown
approver or a duplicate position id. The run stops with a message that lists every problem.
Does not protect against: a playbook whose positions are wrong. That is Legal's decision, not code's.
"""
import re
from pathlib import Path

import yaml

OUTCOMES = ("standard", "fallback", "needs_approval", "never_accepted")
SEVERITY = {"standard": 0, "fallback": 1, "cannot_tell": 2, "needs_approval": 2, "never_accepted": 3}
REQUIRES_KEYS = {"min_deal_eur", "customer_country_matches_law"}
LEGAL = "Legal"
DEAL_OWNER = "Deal owner"


class PlaybookError(Exception):
    """The playbook is missing or invalid. `problems` lists every problem found."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


class Playbook:
    def __init__(self, data):
        self.data = data
        self.clauses = data["clauses"]
        self.new_clause = data["new_clause"]
        self.eu_law = data.get("eu_governing_law", {})
        self.approvers = data["approvers"]

    # ---- lookups -----------------------------------------------------------------------------------------------
    def clause_ids(self):
        return list(self.clauses)

    def clause(self, clause_id):
        return self.clauses.get(clause_id) or (self.new_clause if clause_id == "new_clause" else None)

    def position(self, clause_id, position_id):
        c = self.clause(clause_id)
        if not c or not position_id:
            return None
        return next((p for p in c["positions"] if p["id"] == position_id), None)

    def all_positions(self):
        for cid in list(self.clauses) + ["new_clause"]:
            for p in self.clause(cid)["positions"]:
                yield cid, p

    def clause_for_heading(self, heading):
        h = re.sub(r"[^a-z]", "", heading.lower())
        for cid, c in self.clauses.items():
            if re.sub(r"[^a-z]", "", c["heading"].lower()) == h:
                return cid
        return None

    # ---- deal context ------------------------------------------------------------------------------------------
    def named_country(self, text):
        """The listed country whose law or courts the text names, or None."""
        low = (text or "").lower()
        for country, v in self.eu_law.items():
            law = v["law"].replace("the ", "").lower()
            if re.search(rf"laws? of (?:the )?{re.escape(law)}\b", low) or re.search(rf"courts? of {re.escape(v['courts'].lower())}\b", low):
                return country
        return None

    def resolve(self, position, deal, text=""):
        """(outcome, approver, note) for a position once the deal is known. A fallback whose conditions fail falls back to `otherwise`."""
        outcome, approver = position["outcome"], position.get("approver") or LEGAL
        if outcome == "standard":
            return "standard", None, ""
        if outcome != "fallback":
            return outcome, approver, ""
        req = position.get("requires") or {}
        notes = []
        if "min_deal_eur" in req and (deal is None or deal.get("amount_eur", 0) < req["min_deal_eur"]):
            notes.append(f"deal value is below {req['min_deal_eur']:,} EUR")
        if req.get("customer_country_matches_law"):
            named = self.named_country(text)
            if deal is None or not named or deal.get("country") != named:
                notes.append("the governing law named is not the customer's own listed country")
        if notes:
            other = position.get("otherwise") or {"outcome": "needs_approval", "approver": LEGAL}
            return other["outcome"], other.get("approver", LEGAL), "Fallback not available: " + " and ".join(notes) + "."
        return "fallback", DEAL_OWNER, ""

    def wording(self, position, deal):
        if position.get("wording"):
            return position["wording"]
        if position.get("wording_by_country") and deal and deal.get("country") in self.eu_law:
            v = self.eu_law[deal["country"]]
            return (f"This Agreement is governed by the laws of {v['law']}. The courts of {v['courts']} have exclusive "
                    f"jurisdiction over any dispute arising from this Agreement.")
        return None

    def counter_offers(self, clause_id, position, deal):
        """Pre-approved wording the deal owner could offer instead, from the same group of positions, when the deal qualifies."""
        out = []
        for p in self.clause(clause_id)["positions"]:
            if p["outcome"] != "fallback" or p.get("group") != position.get("group") or p["id"] == position["id"]:
                continue
            if self.resolve(p, deal, self.wording(p, deal) or "")[0] == "fallback" and self.wording(p, deal):
                out.append((p["id"], self.wording(p, deal)))
        return out


def validate_playbook(data):
    p = []
    if not isinstance(data, dict):
        return ["the playbook must be a mapping"]
    for key in ("approvers", "clauses", "new_clause"):
        if key not in data:
            p.append(f"missing {key}")
    if p:
        return p
    approvers, seen = set(data["approvers"]), set()
    for cid in list(data["clauses"]) + ["new_clause"]:
        c = data["clauses"].get(cid) if cid != "new_clause" else data["new_clause"]
        if not isinstance(c, dict):
            p.append(f"{cid}: must be a mapping")
            continue
        for key in ("heading", "default_approver", "standard", "positions"):
            if key not in c:
                p.append(f"{cid}: missing {key}")
        if c.get("default_approver") not in approvers | {"Finance", "Security", "Legal"}:
            p.append(f"{cid}: unknown default approver {c.get('default_approver')!r}")
        ids = set()
        for pos in c.get("positions", []):
            pid = pos.get("id")
            if not pid or pid in seen:
                p.append(f"{cid}: position id missing or duplicated: {pid!r}")
            seen.add(pid)
            ids.add(pid)
            if pos.get("outcome") not in OUTCOMES:
                p.append(f"{pid}: outcome must be one of {OUTCOMES}")
            if pos.get("outcome") != "standard" and pos.get("approver") not in approvers:
                p.append(f"{pid}: approver {pos.get('approver')!r} is not in the approvers list")
            if pos.get("outcome") == "fallback" and not (pos.get("wording") or pos.get("wording_by_country")):
                p.append(f"{pid}: a fallback needs exact wording")
            if pos.get("outcome") == "fallback" and pos.get("approver") != DEAL_OWNER:
                p.append(f"{pid}: a fallback is approved by the Deal owner")
            if pos.get("outcome") in ("needs_approval", "never_accepted") and pos.get("approver") == DEAL_OWNER:
                p.append(f"{pid}: the Deal owner cannot be the approver of a {pos['outcome']} position")
            bad = set(pos.get("requires") or {}) - REQUIRES_KEYS
            if bad:
                p.append(f"{pid}: unknown condition {sorted(bad)}")
        for n in c.get("numeric", []):
            for band in n.get("bands", []):
                if band.get("position") not in ids:
                    p.append(f"{cid}: band names a missing position {band.get('position')!r}")
            if not n.get("bands") or "within" in n["bands"][-1]:
                p.append(f"{cid}/{n.get('metric')}: the last band must have no limit")
            if n.get("more_demanding") not in ("higher", "lower"):
                p.append(f"{cid}/{n.get('metric')}: more_demanding must be higher or lower")
    return p


def load_playbook(path):
    path = Path(path)
    if not path.is_file():
        raise PlaybookError([f"playbook not found: {path}"])
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError as e:
        raise PlaybookError([f"playbook is not valid YAML: {str(e)[:120]}"])
    problems = validate_playbook(data)
    if problems:
        raise PlaybookError(problems)
    return Playbook(data)
