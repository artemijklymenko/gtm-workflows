"""Run the HubSpot build steps listed in run_request.yaml, in order.

Usage (from the repository root):
    python workflows/quote-approval-routing/hubspot/run.py

run_request.yaml holds a short list of step names. Each push runs only what is
listed there. Every step is create-or-update and only touches nb_ / NB-TEST objects.
"""

import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))     # so the compare step can import the routing engine

from client import EXIT_API_ERROR, Abort, HubSpotError, connect  # noqa: E402


def step_ping(client):
    """Prove the token works and points at the sandbox. The account check in connect() did the work."""
    print("ping ok: token present, portal check passed")


def load_step(name):
    """Return the function for a step name. Steps live in their own modules, imported on demand."""
    if name == "ping":
        return step_ping
    module = __import__(f"step_{name}")
    return module.run


def main():
    request = yaml.safe_load((HERE / "run_request.yaml").read_text(encoding="utf-8"))
    steps = request.get("steps") or []
    print(f"Steps requested: {steps}")
    if not steps:
        print("No steps requested, so HubSpot is not contacted.")
        return
    try:
        client = connect()
        for name in steps:
            print(f"--- step: {name}")
            load_step(name)(client)
    except Abort as stop:
        print(f"STOP: {stop}")
        sys.exit(stop.code)
    except HubSpotError as error:
        print(f"HubSpot error: {error}")
        sys.exit(EXIT_API_ERROR)
    print("All requested steps finished.")


if __name__ == "__main__":
    main()
