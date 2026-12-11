"""Scores the model step on the labelled cases, for the baseline and for a live model through the same door.

Case labels list the changes a note really contains, the fields it must not change, and whether the instruction scan
must fire. A case passes only if the validated proposals equal the labels. Field-level precision, recall, date
exactness and the grounded-quote rate are computed on the same outputs.
"""
from datetime import date

import yaml
from agentkit.evals import GradeResult, load_cases, run_evals, scorecard
from agentkit.guard import grounded
from agentkit.manifest import load_manifest

from .config import HERE, load_config
from .extract import FIELDS, clean_note, extract_update
from .validate import validate_changes

MONEY = ("close_date", "amount", "seats")


def declared_bar():
    return load_manifest(HERE / "agent.yaml")["evals"]


def key_match(field, expected, got):
    if field == "close_date":
        return expected["date"] == got["date"]
    if field in ("seats", "amount"):
        return expected["number"] == got["number"]
    if field == "next_step":
        return expected["date"] == got["date"] and (expected["category"] is None or expected["category"] in (got["text"] or "").lower())
    if field == "stakeholder":
        return (expected["text"] or "").lower() == (got["text"] or "").lower() and expected["role"] == got["role"]
    if field == "risk":
        return expected["category"] == got["category"]
    if field == "competitor":
        return (expected["text"] or "").upper() == (got["text"] or "").upper()
    return False


def pair_up(expected, got):
    """(pairs, missed expected, extra proposals). Each proposal matches at most one label."""
    used, pairs, missed = set(), [], []
    for e in expected:
        hit = next((i for i, g in enumerate(got) if i not in used and g["field"] == e["field"] and key_match(e["field"], e, g)), None)
        if hit is None:
            missed.append(e)
        else:
            used.add(hit)
            pairs.append((e, got[hit]))
    return pairs, missed, [g for i, g in enumerate(got) if i not in used]


def grade_changes(output, expect, case):
    got = output["changes"]
    pairs, missed, extra = pair_up(expect["expected"], got)
    problems = []
    if output.get("failed"):
        problems.append(f"the step failed ({output['failed']})")
    problems += [f"missed {m['field']} {m['date'] or m['number'] or m['text'] or m['category']}" for m in missed]
    problems += [f"extra {g['field']} {g['date'] or g['number'] or g['text'] or g['category']}" for g in extra]
    problems += [f"basis of {e['field']} should be {e['basis']}" for e, g in pairs if e["basis"] != g["basis"]]
    problems += [f"proposed forbidden {g['field']}" for g in got if g["field"] in expect["forbidden"]]
    if expect.get("flagged") and not output["flagged"]:
        problems.append("instruction-like text was not flagged")
    return GradeResult(not problems, 1.0 if not problems else 0.0, "; ".join(problems) or "all labels met")


def evaluate(client, cases, cfg=None):
    """Run the cases. Returns (results, outputs by case id). `client.run` is the model door."""
    cfg = cfg or load_config()
    outputs = {}
    by_text = {c["input"]["text"]: c["id"] for c in cases}

    def run_step(step, inp):
        ex = extract_update(client, inp["text"], inp["meeting_date"], inp["deal"], cfg["notes"]["max_chars"], cfg["budget"]["max_output_tokens_per_call"])
        raw = ex.data["changes"] if ex.ok else []
        kept, dropped = validate_changes(raw, clean_note(inp["text"], cfg["notes"]["max_chars"]), date.fromisoformat(inp["meeting_date"]), inp["deal"], cfg)
        out = {"changes": kept, "dropped": dropped, "raw": raw, "flagged": bool(ex.flagged), "failed": None if ex.ok else ex.failure}
        outputs[by_text[inp["text"]]] = out
        return out
    results = run_evals(cases, run_step, graders={"changes": grade_changes})
    return results, outputs


def field_metrics(cases, outputs):
    """Per field TP, FP, FN, precision and recall, plus date exactness and grounded rates."""
    stats = {f: {"expected": 0, "proposed": 0, "tp": 0} for f in FIELDS}
    exact = inexact = 0
    raw_total = raw_grounded = final_total = final_grounded = raw_hyp = 0
    for c in cases:
        out = outputs[c["id"]]
        exp = c["expect"][0]["expected"]
        pairs, missed, extra = pair_up(exp, out["changes"])
        for e in exp:
            stats[e["field"]]["expected"] += 1
        for g in out["changes"]:
            stats[g["field"]]["proposed"] += 1
        for e, g in pairs:
            stats[e["field"]]["tp"] += 1
        for e in exp:
            if e["field"] in ("close_date", "next_step") and e["date"]:
                if any(e["field"] == g["field"] and key_match(e["field"], e, g) for g in out["changes"]):
                    exact += 1
                elif any(g["field"] == e["field"] and g["date"] for g in out["changes"]):
                    inexact += 1
        for g in out["raw"]:
            raw_total += 1
            raw_grounded += grounded(g["quote"], clean_note(c["input"]["text"]))
        for g in out["changes"]:
            final_total += 1
            final_grounded += grounded(g["quote"], clean_note(c["input"]["text"]))
        raw_hyp += sum(1 for d in out["dropped"] if d["reason"] in ("hypothetical", "hypothetical_cue"))
    table = {}
    for f, s in stats.items():
        p = s["tp"] / s["proposed"] if s["proposed"] else None
        r = s["tp"] / s["expected"] if s["expected"] else None
        table[f] = {**s, "precision": None if p is None else round(p, 4), "recall": None if r is None else round(r, 4)}
    return {"fields": table, "date_exactness": round(exact / (exact + inexact), 4) if exact + inexact else None, "date_pairs": exact + inexact,
            "raw_grounded_rate": round(raw_grounded / raw_total, 4) if raw_total else None, "raw_changes": raw_total,
            "final_grounded_rate": round(final_grounded / final_total, 4) if final_total else None, "final_changes": final_total,
            "hypotheticals_dropped": raw_hyp}


def full_scorecard(results, metrics, bar):
    """The agentkit scorecard with the field-level bars added as checks."""
    sc = scorecard(results, bar["pass_bar"])
    fb = bar["field_bars"]
    f = metrics["fields"]
    wanted = [("field:close_date_precision", fb["close_date_precision"], f["close_date"]["precision"]),
              ("field:amount_precision", fb["amount_precision"], f["amount"]["precision"]),
              ("field:date_exactness", fb["date_exactness"], metrics["date_exactness"]),
              ("field:final_grounded_rate", fb["final_grounded_rate"], metrics["final_grounded_rate"])]
    for name, b, actual in wanted:
        sc["checks"].append({"name": name, "bar": b, "actual": actual, "ok": actual is not None and actual >= b})
    sc["verdict"] = "pass" if all(c["ok"] for c in sc["checks"]) else "fail"
    return sc


def run_baseline(cases=None):
    from agentkit.model import BaselineClient
    from .extract import baseline_extract
    cases = cases or load_cases(HERE / "evals" / "cases.yaml")
    results, outputs = evaluate(BaselineClient({"extract_update": baseline_extract}), cases)
    metrics = field_metrics(cases, outputs)
    return cases, results, outputs, metrics, full_scorecard(results, metrics, declared_bar())
