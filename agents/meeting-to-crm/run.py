"""One command: python agents/meeting-to-crm/run.py

Rebuilds the inputs, runs the workflow on the rules baseline, scores the evals and rewrites every report."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent))

from meetcrm.build import main  # noqa: E402
from meetcrm.pipeline import PipelineInputError  # noqa: E402

if __name__ == "__main__":
    try:
        main()
    except PipelineInputError as e:
        print(f"run stopped: {e}")
        raise SystemExit(2)
