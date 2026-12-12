"""Entry point for a live run: score the judge_passage step with the live client on the same 120 cases.

`python -m agentkit.live agents/partner-compliance-audit` calls `live_entry(client)` and records the scorecard under
live/results/. Only the synthetic eval passages are sent. Nothing from the audit pipeline or the answer key is.

Does not protect against: a run started with real partner text. Review this module before changing what it sends.
"""
from . import evalrun


def live_entry(client):
    sc, outputs, cases = evalrun.score(client)
    pr, _ = evalrun.precision_recall(outputs, cases)
    notes = "\n".join(f"Rule {r}: precision {v['precision']}, recall {v['recall']}." for r, v in pr.items())
    return {"scorecard": sc, "notes": notes}
