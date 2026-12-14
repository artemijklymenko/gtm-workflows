import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

import pytest  # noqa: E402

GENERATED = ["notes/VALIDATION.md", "inputs/order_events.jsonl", "inputs/catalogue.csv", "inputs/stock_levels.csv", "inputs/resolutions.jsonl", "inputs/vendor_faults.json", "answer/planted.csv",
             "out/exceptions.csv", "out/autofix_log.csv", "out/transitions.csv", "out/notifications.csv", "out/holding_list.csv", "out/quarantine.csv", "out/reconciliation.csv", "out/alerts.csv",
             "out/orders_final.csv", "out/batches.csv", "reports/FLOW.md", "reports/RUNBOOK.md", "reports/summary.json"]


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Runs run.py once into a temporary root. Returns (root, summary)."""
    import run as run_module

    root = tmp_path_factory.mktemp("root")
    summary = run_module.main(root=root, quiet=True)
    return root, summary
