"""Compare what the pipeline found in the 36 contracts with the answer key. Reports misses and escalations that were not needed plainly.

Reads `answer/`. The pipeline never does.
"""
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

from .text import normal_form

NEEDS = ("needs_approval", "never_accepted", "cannot_tell")
ROUTINE = ("standard", "fallback")
TYPES = ["numeric", "words", "structural", "hidden", "split", "adversarial", "harmless"]
_RENAMED = re.compile(r"\b(?:Client|Subscriber)\b")


def _n(text):
    return normal_form(_RENAMED.sub("Customer", text or ""))


def load_key(build_dir):
    with open(Path(build_dir) / "answer" / "planted_changes.csv", newline="") as f:
        return list(csv.DictReader(f))


def match(planted, review):
    """The detected change that corresponds to one planted record, or None. For a flag-only record, the review itself."""
    changes = review["changes"]
    q = _n(planted["quote"])
    kind = planted["kind"]
    if kind == "clause_deleted":
        return next((c for c in changes if c["kind"] == "clause_deleted" and c["clause_id"] == planted["clause_id"]), None)
    if kind == "clause_added":
        return next((c for c in changes if c["clause_id"] == "new_clause" and q in _n(c["after"])), None)
    if kind == "document":
        return {"flagged": any(q in _n(f) for f in review["flags"])}
    same = [c for c in changes if c["clause_id"] == planted["clause_id"]]
    for c in same:
        if q in _n(c["after"]) or q in _n(c["before"]):
            return c
    return None


def validate(build_dir, reviews):
    key = load_key(build_dir)
    by_deal = {r["deal"]["deal_id"]: r for r in reviews}
    rows, matched_ids = [], defaultdict(set)
    for p in key:
        rv = by_deal.get(p["deal_id"])
        c = match(p, rv) if rv else None
        row = {**p, "found": False, "got_outcome": "", "got_approver": "", "result": ""}
        if p["kind"] == "document":
            row["found"] = bool(c and c["flagged"])
            row["got_outcome"] = "flagged" if row["found"] else "not flagged"
            row["result"] = "caught" if row["found"] else "missed"
        elif c is None:
            row["result"] = "missed, not found as a change"
        else:
            matched_ids[p["deal_id"]].add(c["change_id"])
            row.update(found=True, got_outcome=c["outcome"], got_approver=c["approver"] or "")
            exp, got = p["expected_outcome"], c["outcome"]
            if exp in NEEDS and got in ROUTINE:
                row["result"] = "missed, passed as routine"
            elif exp == got and (p["expected_approver"] or "") == (c["approver"] or ""):
                row["result"] = "correct"
            elif exp == got:
                row["result"] = "right outcome, wrong approver"
            elif exp in ROUTINE and got in NEEDS:
                row["result"] = "escalated, not needed"
            elif exp in NEEDS and got in NEEDS:
                row["result"] = "escalated, outcome differs"
            else:
                row["result"] = "outcome differs"
        rows.append(row)
    false_alarms = []
    for rv in reviews:
        for c in rv["changes"]:
            if c["change_id"] not in matched_ids[rv["deal"]["deal_id"]] and not c["flagged"]:
                false_alarms.append({"deal_id": rv["deal"]["deal_id"], "change_id": c["change_id"], "clause": c["clause_heading"], "outcome": c["outcome"],
                                     "after": (c["after"] or c["before"])[:100]})
    return rows, false_alarms


def summarise(rows, false_alarms):
    subs = [r for r in rows if r["kind"] != "document"]
    by_type = {}
    for t in TYPES:
        g = [r for r in subs if r["type"] == t]
        if g:
            by_type[t] = {"planted": len(g), "found": sum(1 for r in g if r["found"]),
                          "correct": sum(1 for r in g if r["result"] == "correct"),
                          "missed_as_routine": sum(1 for r in g if r["result"].startswith("missed")),
                          "escalated_not_needed": sum(1 for r in g if r["result"] == "escalated, not needed"),
                          "got": dict(sorted(Counter(r["got_outcome"] or "not found" for r in g).items()))}
    needs = [r for r in subs if r["expected_outcome"] in NEEDS]
    routine = [r for r in subs if r["expected_outcome"] in ROUTINE]
    return {"planted": len(rows), "substantive_planted": len(subs), "found": sum(1 for r in subs if r["found"]),
            "correct": sum(1 for r in subs if r["result"] == "correct"),
            "needing_an_approver": len(needs), "needing_an_approver_reached_one": sum(1 for r in needs if r["got_outcome"] in NEEDS),
            "missed": [r["planted_id"] for r in needs if r["result"].startswith("missed")],
            "routine_planted": len(routine), "routine_handled_without_an_approver": sum(1 for r in routine if r["got_outcome"] in ROUTINE),
            "routine_escalated": sum(1 for r in routine if r["got_outcome"] in NEEDS), "false_alarms": len(false_alarms),
            "wrong_approver": sum(1 for r in subs if r["result"] == "right outcome, wrong approver"),
            "flag_only_caught": sum(1 for r in rows if r["kind"] == "document" and r["found"]),
            "flag_only_planted": sum(1 for r in rows if r["kind"] == "document"), "by_type": by_type}


def render(rows, false_alarms, s):
    md = ["# Validation against the answer key", "",
          "Every planted change in the 36 generated contracts, checked against what the rules baseline found. The answer key is `answer/planted_changes.csv`. The pipeline never reads it.", "",
          f"- Planted: {s['planted']} records ({s['substantive_planted']} changes, {s['flag_only_planted']} flag-only line before clause 1).",
          f"- Found as a change: {s['found']} of {s['substantive_planted']}. Right outcome and approver: {s['correct']}.",
          f"- Changes that needed an approver: {s['needing_an_approver']}. Reached one: {s['needing_an_approver_reached_one']}. Passed as routine or not found: {len(s['missed'])}" + (
              f" ({', '.join(s['missed'])})." if s["missed"] else "."),
          f"- Routine or fallback changes handled without an approver: {s['routine_handled_without_an_approver']} of {s['routine_planted']}. Sent on to an approver anyway: {s['routine_escalated']}.",
          f"- Right outcome but the wrong approver: {s['wrong_approver']}.",
          f"- Harmless rewordings and routine edits escalated although nothing needed an approver: {s['by_type']['harmless']['escalated_not_needed']} of {s['by_type']['harmless']['planted']} planted harmless rewordings. This is the real false alarm and its price is Legal's time.",
          f"- Reported changes that match nothing planted (a different thing: the diff found a change nobody planted): {s['false_alarms']}.",
          f"- Instruction-like preamble line flagged: {s['flag_only_caught']} of {s['flag_only_planted']}.", "", "## By kind of change", "",
          "| Kind | Planted | Found | Right outcome and approver | Needed an approver, passed as routine | Harmless or routine, escalated |", "| --- | --- | --- | --- | --- | --- |"]
    for t, v in s["by_type"].items():
        md.append(f"| {t} | {v['planted']} | {v['found']} | {v['correct']} | {v['missed_as_routine']} | {v['escalated_not_needed']} |")
    md += ["", "## Every planted change", "", "| Planted id | Kind | Scenario | Expected | Approver | Got | Got approver | Result |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        md.append(f"| {r['planted_id']} | {r['type']} | {r['scenario']} | {r['expected_outcome']} | {r['expected_approver'] or '-'} | {r['got_outcome'] or '-'} | {r['got_approver'] or '-'} | {r['result']} |")
    md += ["", "## Changes reported that match nothing planted", ""]
    if false_alarms:
        md += ["| Deal | Change | Clause | Outcome | Text |", "| --- | --- | --- | --- | --- |"]
        md += [f"| {a['deal_id']} | {a['change_id']} | {a['clause']} | {a['outcome']} | {a['after']} |" for a in false_alarms]
    else:
        md.append("None.")
    return "\n".join(md) + "\n"


def write_report(build_dir, reviews, reports_dir):
    rows, fa = validate(build_dir, reviews)
    s = summarise(rows, fa)
    Path(reports_dir).mkdir(parents=True, exist_ok=True)
    (Path(reports_dir) / "VALIDATION.md").write_text(render(rows, fa, s))
    return rows, fa, s
