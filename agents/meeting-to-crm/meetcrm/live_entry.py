"""Entry point for a live run: `python -m agentkit.live agents/meeting-to-crm`.

Sends only the synthetic eval notes. Scores them through the same door as the baseline and returns the scorecard.
"""
from agentkit.evals import load_cases

from .config import HERE, load_config
from .evals_run import declared_bar, evaluate, field_metrics, full_scorecard
from .reports import field_table_md


def live_entry(client):
    cfg = load_config()
    cases = load_cases(HERE / "evals" / "cases.yaml")
    results, outputs = evaluate(client, cases, cfg)
    metrics = field_metrics(cases, outputs)
    sc = full_scorecard(results, metrics, declared_bar())
    return {"scorecard": sc, "notes": field_table_md(metrics, "Live model, field by field")}
