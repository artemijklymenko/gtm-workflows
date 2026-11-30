"""The contract between the pipeline and any brief writer, and the offline stand-in.

Contract: write_brief(facts, retry_note="") -> dict with the BRIEF_SCHEMA fields plus "_meta".
Only the OFFLINE STAND-IN exists. There is no live model client: none has been run, and
an untested one would be worse than none. A real writer must return the same shape.
"""
import json
from pathlib import Path
from .config import ROOT

BRIEF_SCHEMA = {
    "headline": "string",
    "summary": "string",
    "why_this_tier": "list of 1-3 strings",
    "questions_for_first_call": "list of 2-3 strings",
    "signal_to_consider": "string or null",
    "missing_facts": "list of strings",
}


def build_facts(acct, scored, segment_names, facts_as_of):
    """The one facts dict a brief may use. Missing values become 'not provided'."""
    def v(x):
        return "not provided" if x is None or x == "" else x
    return {
        "account_id": acct["account_id"],
        "company_name": v(acct.get("name")),
        "segment": segment_names.get(acct.get("segment_id"), "not provided"),
        "industry": v(acct.get("industry")),
        "country": v(acct.get("country")),
        "employees": v(acct.get("employees")),
        "field_workers": v(acct.get("field_workers")),
        "number_of_sites": v(acct.get("number_of_sites")),
        "current_tooling": str(v(acct.get("current_tooling"))).replace("_", " "),
        "hiring_field_staff": v(acct.get("hiring_field_staff")),
        "fit_tier": scored["tier"],
        "fit_score": scored["score"],
        "score_reasons": scored["reasons"],
        "score_flags": scored["flags"],
        "facts_as_of": facts_as_of,
    }


def facts_block(facts):
    """Plain 'key: value' lines. This exact text is shown to the model and used by the checker."""
    lines = []
    for k, val in facts.items():
        lines.append(f"{k}: " + ("; ".join(map(str, val)) if isinstance(val, list) else str(val)))
    return "\n".join(lines)


def render_prompts(facts, cfg, retry_note=""):
    """Fill the prompt files. Returns (system_text, user_text). Needs no network."""
    d = ROOT / "prompts"
    system = (d / "system.txt").read_text()
    user = (d / "brief.txt").read_text().format(
        facts_block=facts_block(facts), schema=json.dumps(BRIEF_SCHEMA, indent=2),
        min_words=cfg["brief_limits"]["min_words"], max_words=cfg["brief_limits"]["max_words"],
        retry_note=retry_note)
    return system, user


def standin_writer(facts, cfg=None, retry_note=""):
    """OFFLINE STAND-IN: fixed templates, no model. Same input always gives the same output.

    It cannot read unstructured signals, so signal_to_consider is always null.
    Its text says nothing about quality: it only exercises the pipeline.
    """
    f = facts
    missing = [k for k in ("employees", "field_workers", "number_of_sites", "current_tooling", "hiring_field_staff")
               if f[k] == "not provided"]
    parts = [f"{f['company_name']} is a {f['segment']} company in {f['country']}, working in {f['industry']}."]
    if f["employees"] != "not provided" and f["field_workers"] != "not provided":
        parts.append(f"It has {f['employees']} employees and {f['field_workers']} field workers.")
    elif f["employees"] != "not provided":
        parts.append(f"It has {f['employees']} employees. The number of field workers is not provided.")
    if f["number_of_sites"] != "not provided":
        parts.append(f"It runs {f['number_of_sites']} sites.")
    if f["current_tooling"] != "not provided":
        parts.append(f"Current tooling: {f['current_tooling']}.")
    tool = f["current_tooling"]
    q1 = {"spreadsheets": "How are shifts planned in spreadsheets today, and who maintains them?",
          "legacy scheduling software": "What does the current scheduling software not do that you need?",
          "competitor tool": "What is the current tool used for, and what is the renewal timing?",
          "in house tool": "Who maintains the in-house tool, and what does it cost to keep going?",
          "none": "How is field work scheduled today?"}.get(tool, "How is field work scheduled today?")
    questions = [q1, "Who decides on scheduling software, and what is the timeline?"]
    return {
        "headline": f"{f['company_name']}: tier {f['fit_tier']} fit",
        "summary": " ".join(parts),
        "why_this_tier": list(f["score_reasons"][:3]),
        "questions_for_first_call": questions,
        "signal_to_consider": None,
        "missing_facts": missing,
        "_meta": {"writer": "offline_standin_template", "is_standin": True,
                  "model": None, "prompt_version": (cfg or {}).get("review", {}).get("prompt_version")},
    }


def get_writer(name="standin"):
    """Return a brief writer by name. Only the stand-in exists."""
    if name == "standin":
        return standin_writer
    raise NotImplementedError("No live model writer exists yet. See README: 'What remains to do with a live model'.")
