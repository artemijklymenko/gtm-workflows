"""One command: python workflows/commission-calculator/run.py

Rebuilds the generated inputs and the answer key, runs the pipeline (closed months are read from their locks, not recomputed),
and rewrites statements, finance files, reports and charts. Add --rebuild-locks to close every month again from scratch."""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from commcalc.common import InputError, load_config  # noqa: E402
from commcalc.generate_inputs import generate  # noqa: E402
from commcalc.pipeline import run_pipeline  # noqa: E402
from commcalc.reports import write_reports  # noqa: E402
from commcalc.validate import write_validation  # noqa: E402


def main(rebuild_locks=False, quiet=False):
    cfg = load_config(HERE)
    generate(cfg, HERE / cfg["inputs_dir"], HERE / "answer")
    res = run_pipeline(HERE, rebuild=rebuild_locks)
    summary, _, _ = write_reports(res, HERE)
    cmp, planted = write_validation(res, HERE, cfg["_root"])
    if not quiet:
        print(f"{len(res.ledger.lines)} lines, {len(res.exceptions)} exceptions, "
              f"{sum(1 for m in res.info.values() if m['locked'])} closed months")
    res.summary, res.compare, res.planted = summary, cmp, planted
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild-locks", action="store_true", help="delete the lock records and ledger files and close every month again")
    args = ap.parse_args()
    try:
        main(rebuild_locks=args.rebuild_locks)
    except InputError as e:
        print(f"Stopped: {e}", file=sys.stderr)
        sys.exit(1)
