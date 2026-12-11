"""One command: python workflows/webinar-follow-up/run.py

Generates the inputs (fixed seed), runs the pipeline over the three webinars, writes the CRM stand-in files in out/, then the validation, outcome backtest, event reports and charts in reports/.
Text outputs are identical on every run. PNG bytes can differ between matplotlib versions.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from webinarflow.common import load_config  # noqa: E402
from webinarflow.generate import generate  # noqa: E402
from webinarflow.pipeline import run_all  # noqa: E402
from webinarflow.writers import write_all  # noqa: E402


def main(quiet=False):
    log = (lambda *a: None) if quiet else print
    cfg = load_config()
    generate()
    result = run_all(cfg)
    out = HERE / "out"
    write_all(result, out)
    for level, msg in result["messages"]:
        log(f"[{level}] {msg}")
    for r in result["run_log"]:
        log(f"{r['webinar_id']:24s} {r['run']:9s} registrants {r['registrants']:4d}  created {r['records_created']:4d}  updated {r['records_updated']:3d}  unchanged {r['records_unchanged']:4d}")
    try:
        from webinarflow import analysis  # noqa: F401  (reports are added in later steps)
    except ImportError:
        pass
    return 2 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
