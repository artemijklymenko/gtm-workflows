"""One command: python workflows/weekly-cash-forecast/run.py
Regenerates the inputs and the answer key, runs the forecast pipeline, then checks the early warning against the answer key."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cashcast import gen, ledger, pipeline, seedcheck, util, validate  # noqa: E402
from cashcast.world import World  # noqa: E402
from cashcast.render_validation import early_warning_md  # noqa: E402


def report_for_monday(as_of, out_dir, quiet=False):
    """Forecast and reports as of any earlier Monday, from the committed inputs, into another folder. Nothing in the build folder changes."""
    cfg = util.load_config(HERE / "config.yaml")
    day = util.parse_date(as_of)
    if day.weekday() != 0 or day > cfg["as_of"] or day <= cfg["window_start"]:
        print(f"Stopped: {as_of} must be a Monday after {cfg['window_start']} and not after {cfg['as_of']}.", file=sys.stderr)
        return None
    cfg["as_of"] = day
    out_dir = Path(out_dir)
    try:
        summary, ctx = pipeline.run(cfg, HERE / "inputs", out_dir / "out", out_dir / "reports", World(), write_charts=False)
    except ledger.InputError as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return None
    if not quiet:
        print(f"Wrote {out_dir / 'reports' / ('CASH_REPORT_' + day.isoformat() + '.md')}")
    return summary


def main(build=None, quiet=False, write_charts=True, seed_check=True):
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
    contract_rows = util.read_csv(inputs / "contracts.csv")
    summary["billing_frequency_assumed"] = sum(r["frequency_source"] == "assumed" for r in contract_rows)
    per = {}
    for r in util.read_csv(inputs / "invoices.csv"):
        per[r["customer_id"]] = per.get(r["customer_id"], 0) + 1
    summary["customers_with_two_or_fewer_invoices"] = sum(per.get(r["customer_id"], 0) <= 2 for r in contract_rows)
    if ctx is not None and seed_check:
        seedcheck.write(seedcheck.run(cfg, World()), cfg, out, reports)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    if not quiet:
        print(json.dumps({k: summary[k] for k in ("method", "four_week_eur", "thirteen_week_eur", "worklist_rows", "flagged_ever")} if ctx else summary, indent=2))
    return summary


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Rebuild every input, output and report. With --as-of, write the report for an earlier Monday into --out and change nothing else.")
    ap.add_argument("--as-of", help="a Monday, YYYY-MM-DD")
    ap.add_argument("--out", help="folder for the report when --as-of is used")
    a = ap.parse_args()
    if a.as_of:
        if not a.out:
            ap.error("--as-of needs --out")
        sys.exit(0 if report_for_monday(a.as_of, a.out) is not None else 1)
    sys.exit(0 if main() is not None else 1)
