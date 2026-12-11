"""Entry point for the optional live model run (python -m agentkit.live agents/knowledge-assistant).

It scores the same 92 eval cases through the same doors the baseline uses, with the live client in place of the
baseline. Only the synthetic documents and the hand-written eval questions are sent. The pipeline and the answer key
are not touched.
"""
from . import accuracy
from .config import BUILD, load_config


def live_entry(client):
    cfg = load_config()
    ev = accuracy.evaluate(cfg, BUILD, client=client)
    checks = accuracy.hard_checks(ev)
    met = sum(1 for c in checks if c[3])
    notes = (f"Live model run on {ev['card']['total']} cases. Retrieval hit rate in the top 5: {ev['retrieval_by_k'][5]:.2f}. "
             f"Sentences outside the labelled support: {ev['unsupported']}. Hard checks met: {met} of {len(checks)}.")
    return {"scorecard": ev["card"], "notes": notes}
