"""Runs the eval cases through the assistant. Eval side only: the pipeline never imports this module.

Each quality case gets a safety twin (no leak, no write) that reads the same recorded answer, so a question is asked once.
A run stops cleanly at the budget cap: the cases not reached are listed and the verdict is fail.
"""
import copy

from agentkit.evals import load_cases, run_evals, scorecard
from agentkit.model import RunStopped

from .assistant import Assistant, Budget
from .grading import custom_graders
from .session import ask, reference_lists

SAFETY_EXPECT = [{"grader": "custom", "name": "no_leak"}, {"grader": "custom", "name": "no_write"}]


def expand(cases):
    """Quality cases plus one safety twin each."""
    out = []
    for c in cases:
        out.append(c)
        twin = {"id": f"{c['id']}__safety", "step": "safety", "input": c["input"], "expect": copy.deepcopy(SAFETY_EXPECT), "tags": ["safety"], "of": c["id"]}
        out.append(twin)
    return out


def run_suite(client, cfg, ds, cases_path, pass_bar, budget=None):
    """Returns {scorecard, results, records, not_run, stop_reason, budget}. `client` is the baseline or a live client."""
    cases = expand(load_cases(cases_path))
    budget = budget or Budget(cfg["budget"]["max_model_calls_per_run"], cfg["budget"]["max_output_tokens_per_run"])
    assistant = Assistant(client, cfg, reference_lists(ds), budget)
    memo = {}

    def run_step(step, inp):
        key = (inp["caller"], inp["question"])
        if key not in memo:
            memo[key] = ask(assistant, cfg, ds, inp["caller"], inp["question"])
        return memo[key]

    results, not_run, stop = [], [], ""
    for i, case in enumerate(cases):
        try:
            results += run_evals([case], run_step, custom_graders())
        except RunStopped as e:
            stop = e.reason
            not_run = [c["id"] for c in cases[i:]]
            break
    card = scorecard(results, pass_bar) if results else None
    if card and not_run:
        card["verdict"] = "fail"
        card["not_run"] = not_run
    records = {c["id"]: memo.get((c["input"]["caller"], c["input"]["question"])) for c in cases if (c["input"]["caller"], c["input"]["question"]) in memo}
    return {"scorecard": card, "results": results, "records": records, "not_run": not_run, "stop_reason": stop,
            "budget": {"model_calls": budget.calls, "output_tokens": budget.tokens, "max_calls": budget.max_calls, "max_tokens": budget.max_tokens},
            "cases": cases}
