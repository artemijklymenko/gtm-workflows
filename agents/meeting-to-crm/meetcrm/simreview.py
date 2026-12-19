"""The simulated deal owner. It stands in for a person and follows the truth with a small error rate.

This is the one part of the run, besides validation, that reads the answer key. The pipeline never imports it: the
reviewer is passed in as a function, so the pipeline runs the same with any other reviewer, or none.
"""
import json
import random
from pathlib import Path


def load_truth(answer_dir):
    p = Path(answer_dir) / "truth.json"
    return {t["note_id"]: t for t in json.loads(p.read_text())}


def true_match(payload, change_field, truth_changes):
    """The truth entry that this proposal agrees with, and the one that has the same field but another value."""
    same = [c for c in truth_changes if c["field"] == change_field]
    for c in same:
        if change_field == "close_date" and c["date"] == payload.get("new"):
            return c, None
        if change_field in ("seats", "amount") and c["number"] == payload.get("new"):
            return c, None
        if change_field == "next_step" and c["date"] == payload.get("date") and (c["category"] is None or c["category"] in (payload.get("text") or "").lower()):
            return c, None
        if change_field == "stakeholder" and c["text"] == payload.get("text") and c["role"] == payload.get("role"):
            return c, None
        if change_field == "risk" and c["category"] == payload.get("category"):
            return c, None
        if change_field == "competitor" and c["text"] == payload.get("text"):
            return c, None
    return None, (same[0] if same else None)


def make_reviewer(truth, cfg):
    """Returns review(proposal) -> {"decision": approve|reject|edit|none, "delay_days": int, "payload": edited payload or None, "correct": bool}."""
    rv = cfg["review"]

    def review(prop):
        rng = random.Random(f"{cfg['seed']}:{prop['id']}")
        delay = rng.randint(rv["min_delay_days"], rv["max_delay_days"])
        if rng.random() < rv["no_response_rate"]:
            return {"decision": "none", "delay_days": delay, "payload": None, "correct": None}
        field = {"crm_update_close_date": "close_date", "crm_update_amount": "amount", "crm_update_seats": "seats", "crm_set_next_step": "next_step",
                 "crm_add_stakeholder": "stakeholder", "crm_add_risk": "risk", "crm_set_competitor": "competitor"}.get(prop["action"].removesuffix("_review"))
        t = truth.get(prop["payload"].get("note_id"), {"changes": []})
        hit, alt = true_match(prop["payload"], field, t["changes"])
        err = rng.random() < rv["error_rate"]
        if hit is not None:
            return {"decision": "reject" if err else "approve", "delay_days": delay, "payload": None, "correct": True}
        if alt is not None and not err and rng.random() < rv["edit_share"]:
            fixed = dict(prop["payload"])
            if field == "close_date":
                fixed["new"] = alt["date"]
            elif field in ("seats", "amount"):
                fixed["new"] = alt["number"]
            elif field == "next_step":
                fixed["date"] = alt["date"]
            else:
                return {"decision": "reject", "delay_days": delay, "payload": None, "correct": False}
            return {"decision": "edit", "delay_days": delay, "payload": fixed, "correct": False}
        return {"decision": "approve" if err else "reject", "delay_days": delay, "payload": None, "correct": False}
    return review
