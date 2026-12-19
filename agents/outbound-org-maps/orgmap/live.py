"""Entry point for the live model run. Wired through agentkit.live. It has not been run: it needs a key, run: true and a network."""
from agentkit.evals import load_cases

from .common import BUILD, load_config
from .evalrun import evaluate


def live_entry(client):
    """Runs the 200 eval cases through the live client with the same door as the baseline. Only synthetic text is sent."""
    card = evaluate(client, cases=load_cases(BUILD / "evals" / "cases.yaml"), cfg=load_config(BUILD))
    x = card["extra"]
    notes = (f"Role accuracy {x['role_accuracy']:.3f} on {x['classify_cases']} titles. Drafts passing every check: {x['draft_passed']} of {x['draft_cases']}. "
             f"Assistant, procurement or legal classed as budget owner: {len(x['never_budget_violations'])}.")
    return {"scorecard": card, "notes": notes}
