"""One command: python workflows/order-to-fulfilment/run.py
Rebuilds the inputs, the answer key, the outputs, the reports and the charts. Same seed, same files (PNG charts aside)."""
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import json  # noqa: E402

from fulfil import analysis, charts, exports, reports, runbook, sim, validation  # noqa: E402
from fulfil.config import load_config  # noqa: E402
from fulfil.gen_inputs import generate  # noqa: E402
from fulfil.inputs import InputError  # noqa: E402


def main(root=None, quiet=False):
    """Writes everything under `root` (default: this build folder). Returns the summary dict."""
    cfg = load_config()
    root = Path(root) if root else HERE
    inputs, answer, out, rep = (root / cfg["paths"][k] for k in ("inputs", "answer", "out", "reports"))
    generate(cfg, inputs, answer)
    for d in (out, rep / "charts"):
        d.mkdir(parents=True, exist_ok=True)
    as_of = sim.end_time(cfg)
    with tempfile.TemporaryDirectory() as work:
        pipe, store, vendor, info = sim.run(cfg, inputs, out, work_dir=Path(work) / "honours", vendor_mode="honours_keys")
        facts = exports.write_all(cfg, store, out, as_of)
        ans = validation.read_answer(answer / "planted.csv")
        res = validation.compare(store, vendor, ans, cfg)
        # the same run against a vendor that ignores idempotency keys
        p2, s2, v2, _ = sim.run(cfg, inputs, Path(work) / "out_ignore", work_dir=Path(work) / "ignores", vendor_mode="ignores_keys", observe=False)
        per2 = v2.jobs_per_key()
        # negative control: the same run with the lookup before any resend switched off
        p3, s3, v3, _ = sim.run(cfg, inputs, Path(work) / "out_blind", work_dir=Path(work) / "blind", vendor_mode="ignores_keys", observe=False, blind_lookup=True)
        per3 = v3.jobs_per_key()
        control = {"max_jobs_per_key": max(per3.values()) if per3 else 0, "keys_with_more_than_one_job": sum(1 for v in per3.values() if v > 1), "jobs": sum(per3.values()), "keys": len(per3)}
        s3.close()
        v3.close()
        ignore_mode = {"control": control, "max_jobs_per_key": max(per2.values()) if per2 else 0, "orders_shipped": s2.one("SELECT COUNT(*) n FROM orders WHERE state='shipped'")["n"], "exceptions": s2.one("SELECT COUNT(*) n FROM exceptions")["n"]}
        flow, summary = reports.build(cfg, store, vendor, facts, res, ignore_mode, as_of)
        t = validation.totals(res)
        summary.update({"planted_problems": t["planted"], "caught": t["caught"], "missed": t["missed"], "false_alarms": t["false_alarms"]})
        summary["headline"] = f"{summary['share_no_person']}% of {summary['orders']} orders needed no person, {summary['needed_a_person']} went to the exceptions queue, and the vendor held one job per key ({summary['max_jobs_per_key']}) even with keys ignored ({summary['max_jobs_per_key_ignoring_mode']})."
        (rep / "FLOW.md").write_text(flow, encoding="utf-8", newline="\n")
        (rep / "RUNBOOK.md").write_text(runbook.markdown(), encoding="utf-8", newline="\n")
        (root / "notes").mkdir(parents=True, exist_ok=True)
        (root / "notes/VALIDATION.md").write_text(validation.markdown(res), encoding="utf-8", newline="\n")
        (rep / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        paths = {k: summary[k] for k in ("straight_through", "auto_fixed", "needed_a_person", "cancelled_by_buyer", "not_paid")}
        charts.path_chart(paths, f"{summary['share_no_person']:.0f}% of orders needed no person at all", rep / "charts" / "orders_by_path.png")
        waits = analysis.exception_waits(store, as_of)
        charts.reasons_chart([(c, v["n"]) for c, v in waits.items()], f"Three reasons make up {summary['exceptions_top3_share']:.0f}% of exceptions", rep / "charts" / "exceptions_by_reason.png")
        vals = analysis.distribution(facts, "paid_at", "first_submitted_at", lambda r: r["path"] in ("straight_through", "auto_fixed"))["values"]
        charts.hist_chart(vals, f"Clean orders wait for the daily cut-off: median {analysis.pct(vals, 50):.0f} hours to submission", rep / "charts" / "time_to_submission.png", "Hours from payment to vendor submission (simulated clock)")
        store.close()
        vendor.close()
        s2.close()
        v2.close()
    if not quiet:
        print(summary["headline"])
    return summary


def cli():
    """Returns the exit code: 0 on success, 2 when an input file is missing or unreadable."""
    try:
        main()
    except InputError as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(cli())
