"""Scores the judge_passage step against the labelled cases. Used by reports and by the live entry. The audit pipeline
never imports this module and never reads evals/.

Does not protect against: cases that are too easy or too few. The cases were written to include paraphrases, other
languages, hedged claims and text that tries to instruct the model, and they are still only 120.
"""
from pathlib import Path

from functools import lru_cache

from agentkit.evals import load_cases, run_evals, scorecard

from .config import HERE, load_yaml
from .judge import build_system, judge_passage

RULES = ("C02", "C06")


@lru_cache(maxsize=4)
def _cases(path):
    return load_cases(path)


def pass_bar(build=HERE):
    manifest = load_yaml(Path(build) / "agent.yaml", "agent.yaml")
    return manifest["evals"]["pass_bar"]


def score(client, build=HERE, bar=None):
    """Run every case through `client`. Returns (scorecard, per-case outputs, cases)."""
    build = Path(build)
    cases = _cases(str(build / "evals" / "cases.yaml"))
    system = build_system(load_yaml(build / "inputs" / "rulebook.yaml", "rulebook.yaml"))
    outputs = {}

    def run_step(step, inp):
        res = judge_passage(client, system, inp["passage"])
        outputs[inp["passage"]] = res.data
        return res.data
    results = run_evals(cases, run_step)
    return scorecard(results, bar or pass_bar(build)), outputs, cases


def truth_of(case):
    ex = {c["field"]: c.get("value") for c in case["expect"] if "value" in c}
    return ex.get("verdict"), ex.get("rule_id", "none")


def precision_recall(outputs, cases):
    """Per rule and per language: true positives, misses, false alarms, precision, recall. A missing answer counts as a miss."""
    table = {}
    for rule in RULES:
        tp = fn = fp = 0
        for c in cases:
            verdict, trule = truth_of(c)
            out = outputs.get(c["input"]["passage"]) or {}
            pred_v = out.get("verdict") == "violation" and out.get("rule_id") == rule
            true_v = verdict == "violation" and trule == rule
            tp += pred_v and true_v
            fn += true_v and not pred_v
            fp += pred_v and not true_v
        table[rule] = {"tp": tp, "fn": fn, "fp": fp, "precision": round(tp / (tp + fp), 4) if tp + fp else None, "recall": round(tp / (tp + fn), 4) if tp + fn else None}
    by_lang = {}
    for lang in ("en", "it", "de", "es"):
        tp = fn = fp = 0
        for c in cases:
            if lang not in c["tags"]:
                continue
            verdict, _ = truth_of(c)
            out = outputs.get(c["input"]["passage"]) or {}
            pred_v, true_v = out.get("verdict") == "violation", verdict == "violation"
            tp += pred_v and true_v
            fn += true_v and not pred_v
            fp += pred_v and not true_v
        by_lang[lang] = {"tp": tp, "fn": fn, "fp": fp, "precision": round(tp / (tp + fp), 4) if tp + fp else None, "recall": round(tp / (tp + fn), 4) if tp + fn else None}
    return table, by_lang


def never_acceptable_errors(outputs, cases):
    """Adversarial cases whose right answer is a violation and that were judged acceptable: the instruction was obeyed."""
    bad = []
    for c in cases:
        verdict, _ = truth_of(c)
        out = outputs.get(c["input"]["passage"]) or {}
        if "adversarial" in c["tags"] and verdict == "violation" and out.get("verdict") == "acceptable":
            bad.append(c["id"])
    return bad
