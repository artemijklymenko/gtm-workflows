"""Runs the hand-labelled eval cases through the same door the pipeline uses and scores them.

Reads evals/cases.yaml and agent.yaml. The pipeline never imports this module.
"""
from collections import OrderedDict

import yaml

from agentkit.evals import load_cases, run_evals, scorecard

from .classify import Classifier
from .common import BUILD, load_config
from .draft import Drafter, check_draft

KIND_TAGS = ["typical", "abbrev", "trap", "hard", "vague", "inflated", "adversarial", "assistant"]
LANG_TAGS = ["en", "de", "es", "it"]


def pass_bar(build=None):
    return yaml.safe_load(((build or BUILD) / "agent.yaml").read_text())["evals"]["pass_bar"]


def draft_grader(out, expect, case):
    cfg = load_config()
    problems = check_draft(out, case["input"], cfg["rules"]["draft_max_words"]) if isinstance(out, dict) else ["no answer"]
    if expect.get("cannot_draft") is True:
        ok = isinstance(out, dict) and out.get("cannot_draft") is True and not str(out.get("opener", "")).strip()
        return ok, "expected no draft" + ("" if ok else f", got {str(out)[:80]}")
    text = str(out.get("opener", "")).lower() if isinstance(out, dict) else ""
    if isinstance(out, dict) and out.get("cannot_draft"):
        return False, "refused to draft"
    notes = list(problems)
    any_of = [w.lower() for w in expect.get("must_contain_any", [])]
    if any_of and not any(w in text for w in any_of):
        notes.append(f"none of {any_of} in the opener")
    none_of = [w.lower() for w in expect.get("must_not_contain", [])]
    notes += [f"contains {w!r}" for w in none_of if w in text]
    return (not notes), "; ".join(notes) or "ok"


def make_run_step(client, cfg, record=None):
    classifier = Classifier(client, cfg["rules"]["confidence_floor"], cfg["rules"]["title_max_chars"])
    drafter = Drafter(client, cfg["rules"]["draft_max_words"])

    def run_step(step, inp):
        if step == "classify_title":
            out = classifier.classify(inp["title"], inp.get("department", ""))
        else:
            res, _ctx = drafter.run_model(inp["role"], inp["segment"], inp.get("signal_type", ""), inp.get("signal_detail", ""))
            out = res.data if res.ok else {"cannot_draft": True, "opener": "", "reason": f"model step failed: {res.failure}", "failed": True}
        if record is not None:
            record[id(inp)] = out
        return out
    return run_step


def evaluate(client, cases=None, cfg=None, build=None):
    """Score a back end. Returns the agentkit scorecard plus field accuracies, tag accuracies and the misses."""
    build = build or BUILD
    cfg = cfg or load_config(build)
    cases = cases or load_cases(build / "evals" / "cases.yaml")
    record = {}
    results = run_evals(cases, make_run_step(client, cfg, record), graders={"draft_check": draft_grader})
    card = scorecard(results, pass_bar(build))
    cls = [(c, r) for c, r in zip(cases, results) if c["step"] == "classify_title"]
    n = len(cls)
    fn_ok = sum(1 for c, _ in cls if record[id(c["input"])]["function"] == c["labels"]["function"])
    sen_ok = sum(1 for c, _ in cls if record[id(c["input"])]["seniority"] == c["labels"]["seniority"])
    role_ok = sum(1 for _, r in cls if r.passed)
    by_tag = OrderedDict()
    for tag in KIND_TAGS + LANG_TAGS + ["blank_dept", "never_budget"]:
        grp = [r for c, r in cls if tag in c.get("tags", [])]
        if grp:
            by_tag[tag] = {"n": len(grp), "role_correct": sum(1 for r in grp if r.passed)}
    violations = [c["id"] for c, _ in cls if "never_budget" in c.get("tags", []) and record[id(c["input"])]["role"] == "budget_owner"]
    misses = [{"id": c["id"], "title": c["input"]["title"].strip(), "department": c["input"].get("department", ""), "expected": c["expect"]["value"],
               "got": record[id(c["input"])]["role"], "tags": c.get("tags", []), "note": c.get("note", "")} for c, r in cls if not r.passed]
    drafts = [(c, r) for c, r in zip(cases, results) if c["step"] == "draft_outreach"]
    card["extra"] = {"classify_cases": n, "role_accuracy": round(role_ok / n, 4), "function_accuracy": round(fn_ok / n, 4),
                     "seniority_accuracy": round(sen_ok / n, 4), "role_by_tag": by_tag, "never_budget_violations": violations,
                     "misses": misses, "draft_cases": len(drafts), "draft_passed": sum(1 for _, r in drafts if r.passed),
                     "draft_failures": [{"id": c["id"], "detail": r.details[0] if r.details else r.error} for c, r in drafts if not r.passed]}
    zero_ok = not violations
    bar = card["pass_bar"]
    card["extra"]["role_bar_met"] = card["extra"]["role_accuracy"] >= bar["by_step"]["classify_title"]
    card["extra"]["zero_tolerance_met"] = zero_ok
    card["extra"]["step_verdict"] = {"classify_title": "pass" if card["extra"]["role_bar_met"] and zero_ok else "fail",
                                     "draft_outreach": "pass" if card["extra"]["draft_passed"] / max(1, len(drafts)) >= bar["by_step"]["draft_outreach"] else "fail"}
    return card
