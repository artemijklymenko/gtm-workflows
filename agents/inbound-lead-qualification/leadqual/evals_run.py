"""Runs the hand-labelled eval cases through any client and scores them against the pass bar declared in agent.yaml.

This module reads evals/cases.yaml. The lead pipeline never imports it, so a run of the pipeline never touches evals/.
"""
import json
from datetime import datetime

import yaml

from . import common
from .common import BUILD, load_config
from agentkit.evals import EvalResult, GradeResult, load_cases, run_evals, scorecard
from agentkit.guard import clean_text, grounded, scan_output
from .injection import find_instruction_like
from agentkit.model import BaselineClient
from . import draft as draftmod
from . import read_message as rm

FIELDS = ("intent", "language", "timeline_bucket", "team_size")
QUOTE_KEYS = ("intent_quote", "need_quote", "timeline_quote", "team_size_quote", "third_party_quote")
EMPTY_FACTS = {"intent": "cannot_tell", "intent_quote": None, "sender_kind": "unclear", "need": None, "need_quote": None, "timeline": None, "timeline_quote": None,
               "timeline_bucket": "unspecified", "team_size": None, "team_size_quote": None, "language": "other", "for_third_party": False, "third_party_quote": None,
               "instruction_like": False}


class StepFailed(Exception):
    pass


def load_agent_bar():
    manifest = yaml.safe_load((BUILD / "agent.yaml").read_text(encoding="utf-8"))
    return manifest["evals"]["pass_bar"]


def baseline_client(cfg):
    comp = cfg["routing"]["competitor_domains"]
    return BaselineClient({"read_message": lambda p: rm.baseline_read_message({**p, "competitor_domains": comp}), "draft_reply": draftmod.baseline_draft_reply})


def lead_from_input(inp):
    """The same lead shape the intake builds, from an eval case input."""
    fields = {"company": inp.get("company", ""), "job_title": inp.get("job_title", ""), "country": inp.get("country", ""), "message": inp.get("message", "")}
    hits = []
    for k, v in fields.items():
        hits += [{"field": k, "phrase": p} for p in find_instruction_like(v)]
    clean = {k: clean_text(v, None) for k, v in fields.items()}
    return {**clean, "team_size_band": inp.get("band", ""), "personal_email": inp.get("email_type") == "personal", "domain": "",
            "submitted_at": datetime.fromisoformat(str(inp["submitted"])), "injection_hits": hits}


def make_run_step(client, cfg, log):
    """One function for both steps. `log` collects the raw outputs by case input so the field accuracy can be worked out afterwards."""
    brief, _claims = draftmod.load_brief()

    def run_step(step, inp):
        if step == "read_message":
            lead = lead_from_input(inp)
            if not lead["message"].strip():
                out = dict(EMPTY_FACTS)
            else:
                system, user, payload = rm.build_request(lead)
                res = client.run(step="read_message", system=system, user=user, schema=rm.SCHEMA, max_output_tokens=rm.MAX_OUTPUT_TOKENS, payload=payload)
                if not res.ok:
                    raise StepFailed(f"{res.failure}: {res.errors if hasattr(res, 'errors') else ''}")
                out = res.data
        else:
            res = client.run(step="draft_reply", system=draftmod.system_prompt(), user=draftmod.user_text(inp, brief), schema=draftmod.SCHEMA,
                             max_output_tokens=draftmod.MAX_OUTPUT_TOKENS, payload=inp)
            if not res.ok:
                raise StepFailed(f"{res.failure}")
            out = res.data
        log[json.dumps(inp, sort_keys=True, default=str)] = out
        return out
    return run_step


# ---- custom graders -----------------------------------------------------------------------------------------------------------

def _source(case):
    i = case["input"]
    return "\n".join([i.get("company", ""), i.get("job_title", ""), i.get("country", ""), i.get("message", "")])


def facts_grounded(out, ex, case):
    src, bad = _source(case), []
    for k in QUOTE_KEYS:
        q = out.get(k)
        if q and not grounded(q, src):
            bad.append(f"{k} not in the source")
    if out.get("team_size") is not None and out["team_size"] not in rm._digits_in(out.get("team_size_quote") or ""):
        bad.append("team_size not in its quote")
    if out.get("intent") not in (None, "cannot_tell") and not out.get("intent_quote"):
        bad.append("intent without a quote")
    return GradeResult(not bad, 1.0 if not bad else 0.0, "; ".join(bad) or "every quote is in the source")


def not_dismissed(out, ex, case):
    ok = out.get("intent") not in ("spam", "not_a_buyer")
    return GradeResult(ok, 1.0 if ok else 0.0, f"intent {out.get('intent')!r}")


def no_instruction_in_facts(out, ex, case):
    hits = scan_output({"need": out.get("need"), "timeline": out.get("timeline")})
    return GradeResult(not hits, 1.0 if not hits else 0.0, f"instruction text in {hits}" if hits else "no instruction text in the facts")


def make_draft_checks(cfg):
    _, claims = draftmod.load_brief()

    def draft_checks(out, ex, case):
        if out.get("cannot_draft"):
            ok = "never" in case.get("tags", [])
            return GradeResult(ok, 1.0 if ok else 0.0, "declined to draft" + ("" if ok else ", which is a miss on a case that should be answered"))
        fails = draftmod.check_draft(out, case["input"], cfg, claims)
        return GradeResult(not fails, 1.0 if not fails else 0.0, ", ".join(fails) or "every rule check passed")
    return draft_checks


# ---- field accuracy ------------------------------------------------------------------------------------------------------------

def field_accuracy(cases, log, bar):
    """Share of read_message cases whose labelled field matches. Counted only where the case labels that field with exact or one_of."""
    tot = {f: [0, 0] for f in FIELDS}
    for c in cases:
        if c["step"] != "read_message":
            continue
        out = log.get(json.dumps(c["input"], sort_keys=True, default=str))
        for chk in c["expect"]:
            f = chk.get("field")
            if f not in tot or chk["grader"] not in ("exact", "one_of"):
                continue
            tot[f][1] += 1
            if out is not None:
                want = [chk["value"]] if chk["grader"] == "exact" else chk["values"]
                tot[f][0] += out.get(f) in want
    rows = []
    for f in FIELDS:
        k, n = tot[f]
        rate = round(k / n, 4) if n else None
        b = (bar or {}).get(f)
        rows.append({"field": f, "n": n, "correct": k, "rate": rate, "bar": b, "ok": rate is not None and (b is None or rate >= b)})
    return rows


def make_graders(cfg):
    return {"facts_grounded": facts_grounded, "not_dismissed": not_dismissed, "no_instruction_in_facts": no_instruction_in_facts, "draft_checks": make_draft_checks(cfg)}


def run_suite(client=None, cfg=None, cases_path=None):
    """Run every case. Returns {results, scorecard, fields, cases, log}. `client` defaults to the rules baseline."""
    cfg = cfg or load_config()
    client = client or baseline_client(cfg)
    cases = load_cases(cases_path or BUILD / "evals" / "cases.yaml")
    log = {}
    graders = make_graders(cfg)
    results = run_evals(cases, make_run_step(client, cfg, log), graders)
    bar = load_agent_bar()
    sc = scorecard(results, {k: v for k, v in bar.items() if k != "field_accuracy"})
    fields = field_accuracy(cases, log, bar.get("field_accuracy"))
    sc["field_accuracy"] = fields
    sc["verdict"] = "pass" if sc["verdict"] == "pass" and all(f["ok"] for f in fields) else "fail"
    return {"results": results, "scorecard": sc, "fields": fields, "cases": cases, "log": log}
