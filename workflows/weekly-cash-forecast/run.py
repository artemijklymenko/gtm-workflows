"""One command: python workflows/weekly-cash-forecast/run.py
Regenerates the inputs and the answer key, runs the forecast pipeline, then checks the early warning against the answer key."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cashcast import gen, ledger, pipeline, util, validate  # noqa: E402
from cashcast.world import World  # noqa: E402
from cashcast.render_validation import early_warning_md  # noqa: E402


def main(build=None, quiet=False, write_charts=True):
    build = Path(build) if build else HERE
    cfg = util.load_config(build / "config.yaml")
    inputs, answer, out, reports = build / "inputs", build / "answer", build / "out", build / "reports"
    gen.generate(cfg, inputs, answer)
    try:
        summary, ctx = pipeline.run(cfg, inputs, out, reports, World(), write_charts=write_charts)
    except ledger.InputError as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return None
    if ctx is not None:
        res = validate.evaluate(ctx["flag_rows"], answer, cfg)
        (reports / "EARLY_WARNING.md").write_text(early_warning_md(cfg, ctx, res), encoding="utf-8")
        summary["early_warning"] = {k: v for k, v in res.items() if not isinstance(v, (dict, list))}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    if not quiet:
        print(json.dumps({k: summary[k] for k in ("method", "four_week_eur", "thirteen_week_eur", "worklist_rows", "flagged_ever")} if ctx else summary, indent=2))
    return summary


if __name__ == "__main__":
    sys.exit(0 if main() is not None else 1)
