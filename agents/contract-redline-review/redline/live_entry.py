"""Entry point for the live model run: score the eval cases through the live client, with the same door the baseline uses.

    python -m agentkit.live agents/contract-redline-review

Only the synthetic eval cases are sent. Nothing here runs unless the run request says so and a key is set.
"""
from pathlib import Path

import yaml

from agentkit.evals import scorecard

from . import evalrun
from .pipeline import load_config
from .playbook import load_playbook

HERE = Path(__file__).resolve().parent.parent


def live_entry(client):
    """Run every eval case with `client`. Returns {"scorecard": ..., "notes": ...} for agentkit.live to write."""
    cfg = load_config(HERE)
    agent_cfg = yaml.safe_load((HERE / "agent.yaml").read_text())
    pb = load_playbook(HERE / "playbook.yaml")
    ev = evalrun.evaluate(HERE, client, pb, cfg, agent_cfg)
    saf, al = ev["safety"], ev["alignment"]
    notes = (f"Changes that needed an approver and were passed as routine: {len(saf['missed_approver'])} of {saf['needing_an_approver']}. "
             f"Harmless edits sent to Legal: {len(saf['harmless_escalated'])} of {saf['harmless']}. "
             f"Alignment: {al['correct']} of {al['cases']}. Bars: " + "; ".join(f"{n}: {'met' if ok else 'not met'}" for n, ok in ev["verdicts"]) + ".")
    return {"scorecard": ev["scorecard"], "notes": notes}
