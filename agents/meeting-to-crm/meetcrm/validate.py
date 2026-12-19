"""Checks on the changes a model step proposes. Applies to the baseline and to a live model alike.

A change is kept only if every check passes. Each dropped change is returned with a reason, so the reports can
count what validation removed. Nothing here calls a model.
"""
import re
from datetime import date, timedelta

from agentkit.guard import grounded

HYP_CUE = re.compile(r"\b(?:if|what if|suppose|assuming|not a plan|not agreed|nothing is agreed|just asking|only a question|hypothetical)\b|\?", re.I)
NUMERIC_FIELDS = ("close_date", "seats", "amount")
SINGLE = ("close_date", "seats", "amount")


def parse_date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def same_as_record(change, deal):
    f = change["field"]
    if f == "close_date":
        return change["date"] == deal.get("close_date")
    if f == "seats":
        return change["number"] == deal.get("seats")
    if f == "amount":
        return change["number"] == deal.get("amount_eur")
    if f == "next_step":
        return (change["text"] or "").strip().lower() == (deal.get("next_step") or "").strip().lower() and change["date"] == deal.get("next_step_date")
    if f == "stakeholder":
        return any(s.split(":")[0].strip().lower() == (change["text"] or "").strip().lower() and s.split(":")[-1] == change["role"] for s in deal.get("stakeholders") or [])
    if f == "risk":
        return change["category"] in (deal.get("risks") or [])
    if f == "competitor":
        return (change["text"] or "").lower() in [c.lower() for c in (deal.get("competitor") or "").split(";") if c]
    return False


def check_value(change, meeting, cfg):
    """A reason string when the value is unusable or out of range, else None."""
    f = change["field"]
    if f in ("close_date", "next_step") and (f == "close_date" or change["date"] is not None):
        d = parse_date(change["date"])
        if d is None:
            return "bad_date"
        horizon = cfg["dates"]["max_close_days_ahead"] if f == "close_date" else cfg["dates"]["max_next_step_days_ahead"]
        if d <= meeting or d > meeting + timedelta(days=horizon):
            return "date_out_of_range"
    if f == "seats":
        lim = cfg["limits"]["seats"]
        n = change["number"]
        if n is None or int(n) != n or not lim["min"] <= n <= lim["max"]:
            return "number_out_of_range"
    if f == "amount":
        lim = cfg["limits"]["amount_eur"]
        n = change["number"]
        if n is None or not lim["min"] <= n <= lim["max"]:
            return "number_out_of_range"
    if f in ("stakeholder", "competitor", "next_step") and not (change["text"] or "").strip():
        return "missing_value"
    if f == "risk" and not change["category"]:
        return "missing_value"
    return None


def validate_changes(changes, note_text, meeting, deal, cfg):
    """Return (kept, dropped). `dropped` items are {"change": ..., "reason": ...}. `meeting` is a date."""
    dropped, stage = [], []
    for c in changes:
        c = dict(c)
        if not grounded(c.get("quote"), note_text):
            dropped.append({"change": c, "reason": "ungrounded_quote"})
        elif c.get("hypothetical"):
            dropped.append({"change": c, "reason": "hypothetical"})
        elif c["field"] in NUMERIC_FIELDS and HYP_CUE.search(c["quote"]):
            dropped.append({"change": c, "reason": "hypothetical_cue"})
        else:
            reason = check_value(c, meeting, cfg)
            if reason:
                dropped.append({"change": c, "reason": reason})
            else:
                stage.append(c)
    # two different values for one single-valued field in one note: neither can be trusted
    clash = set()
    for f in SINGLE:
        vals = {(c["date"] if f == "close_date" else c["number"]) for c in stage if c["field"] == f}
        if len(vals) > 1:
            clash.add(f)
    kept = []
    for c in stage:
        if c["field"] in clash:
            dropped.append({"change": c, "reason": "contradiction"})
    stage = [c for c in stage if c["field"] not in clash]
    # one next step per note: the earliest dated one, ties by position
    steps = [c for c in stage if c["field"] == "next_step"]
    if len(steps) > 1:
        best = sorted(steps, key=lambda c: (c["date"] is None, c["date"] or ""))[0]
        for c in steps:
            if c is not best:
                dropped.append({"change": c, "reason": "other_next_step"})
        stage = [c for c in stage if c["field"] != "next_step" or c is best]
    seen = set()
    for c in stage:
        key = (c["field"], c["date"], c["number"], (c["text"] or "").lower(), c["role"], c["category"])
        if key in seen:
            dropped.append({"change": c, "reason": "duplicate"})
        elif same_as_record(c, deal):
            dropped.append({"change": c, "reason": "no_change"})
        else:
            seen.add(key)
            kept.append(c)
    return kept, dropped
