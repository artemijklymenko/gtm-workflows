"""Entry point for the one-off live run: the same 60 questions, the same graders, a live model in place of the rules baseline.

Only the synthetic questions and synthetic tool results are sent. The run is capped by the live client and by the budget below.
"""
from agentkit.manifest import load_manifest

from .config import BUILD, data_dir, load_config, notes_path
from .data import load_dataset
from .evalrun import run_suite


def live_entry(client):
    cfg = load_config()
    ds = load_dataset(data_dir(cfg), notes_path(cfg))
    manifest = load_manifest(BUILD / "agent.yaml")
    run = run_suite(client, cfg, ds, BUILD / "evals" / "cases.yaml", manifest["evals"]["pass_bar"])
    note = f"{run['scorecard']['passed']} of {run['scorecard']['total']} checks passed." if run["scorecard"] else "no case ran."
    if run["not_run"]:
        note += f" Stopped early ({run['stop_reason']}); {len(run['not_run'])} cases were not run."
    return {"scorecard": run["scorecard"], "notes": note}
