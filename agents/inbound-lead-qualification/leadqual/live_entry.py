"""The one function agentkit.live calls with a live client. It runs the 105 eval cases and nothing else.

Only synthetic cases go to the model. The cap on calls and tokens sits in the client, from live/live_config.yaml.
"""
from .evals_run import run_suite


def live_entry(client):
    suite = run_suite(client=client)
    sc = suite["scorecard"]
    lines = ["Field accuracy against the declared bars:", ""]
    lines += [f"- {f['field']}: {f['correct']} of {f['n']}" + (f" (bar {f['bar']:.0%})" if f["bar"] else "") + (" met" if f["ok"] else " not met") for f in suite["fields"]]
    lines += ["", "Cases that failed: " + (", ".join(sc["failed_cases"]) or "none") + "."]
    return {"scorecard": sc, "notes": "\n".join(lines)}
