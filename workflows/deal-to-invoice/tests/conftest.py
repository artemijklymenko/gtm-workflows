import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))


import pytest  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
GENERATED = ["notes/VALIDATION.md"] + [f"inputs/{n}" for n in ("billing_details.csv", "corrections.csv", "crm_edits.csv", "crm_close_times.csv", "manual_baseline.csv")] \
    + ["answer/injected_problems.csv", "answer/finance_errors.csv"]


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Runs run.py once into a temporary folder. Returns (folder, headline numbers, bytes of the generated files before the run)."""
    import run as run_module

    before = {n: (HERE / n).read_bytes() for n in GENERATED}
    out = tmp_path_factory.mktemp("reports")
    summary = run_module.main(out_dir=out, quiet=True)
    return out, summary, before
