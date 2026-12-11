"""Finding identity and lifecycle across months.

A finding is identified by partner, page, rule and an anchor: the fingerprint of the passage for passage rules, the
customer for the permission rule, nothing for page rules. The same finding next month has the same id, so it is
persisting. One that is gone is resolved. One that stays open and is high severity is escalated.

Does not protect against: a violating passage reworded so its fingerprint changes. That shows as one resolved finding
and one new one, which is what a reviewer would want to see anyway.
"""
import hashlib

from .textutil import fingerprint

PASSAGE_RULES = ("C01", "C02", "C04", "C06", "C08")


def finding_id(partner, page, rule, anchor):
    return "F-" + hashlib.sha1(f"{partner}|{page}|{rule}|{anchor}".encode("utf-8")).hexdigest()[:10]


def allow_key(rule, anchor, fid, quote):
    """Passage rules are dismissed by wording, wherever it appears. Other rules are dismissed per finding and per
    quoted wording, so a later change on the same page is looked at again."""
    return f"{rule}|{anchor}" if rule in PASSAGE_RULES else f"{fid}|{fingerprint(quote)}"


def make(partner, page, rule, anchor, quote, source, severity, month):
    fid = finding_id(partner, page, rule, anchor)
    return {"id": fid, "partner_id": partner, "page": page, "rule_id": rule, "severity": severity, "anchor": anchor, "quote": quote,
            "source": source, "first_month": month, "last_month": month, "months_open": 1, "status": "new", "escalated": "no",
            "review": "pending", "review_note": "", "allow_key": allow_key(rule, anchor, fid, quote)}


def advance(current, prev_open, month, escalate):
    """Set status on `current` (id -> finding) against `prev_open` (id -> finding). Return (open_list, resolved_list)."""
    open_list = []
    for fid in sorted(current):
        f = current[fid]
        if fid in prev_open:
            p = prev_open[fid]
            f.update(first_month=p["first_month"], months_open=p["months_open"] + 1, status="persisting", review=p["review"], review_note=p["review_note"])
            if escalate and f["severity"] == "high" and f["review"] == "confirmed":
                f["escalated"] = "yes"
        open_list.append(f)
    resolved = []
    for fid in sorted(prev_open):
        if fid not in current:
            p = dict(prev_open[fid])
            p.update(status="resolved", escalated="no")
            resolved.append(p)
    return open_list, resolved
