"""One command: python workflows/webinar-follow-up/run.py

Generates the inputs (fixed seed), runs the pipeline over the three webinars, writes the CRM stand-in files in out/, then the validation, outcome backtest, event reports and charts in reports/.
Text outputs are identical on every run. PNG bytes can differ between matplotlib versions.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from webinarflow import analysis, charts, outcomes, reports  # noqa: E402
from webinarflow.common import load_config, write_csv, write_text  # noqa: E402
from webinarflow.generate import generate  # noqa: E402
from webinarflow.intake import InputError  # noqa: E402
from webinarflow.pipeline import run_all  # noqa: E402
from webinarflow.writers import write_all  # noqa: E402


def main(quiet=False, root=None):
    """root: where inputs, answer, out and reports are written. The default is this folder. Tests pass a temporary folder."""
    root = Path(root) if root else HERE
    log = (lambda *a: None) if quiet else print
    cfg = load_config()
    generate(root / "inputs", root / "answer")
    try:
        result = run_all(cfg, inputs_dir=root / "inputs")
    except InputError as e:
        print(f"[error] {e}")
        return 2
    out, rep = root / "out", root / "reports"
    write_all(result, out)
    for level, msg in result["messages"]:
        log(f"[{level}] {msg}")
    if result["failed"]:
        log("stopped before the reports: a webinar input is missing or unusable")
        return 2
    R = analysis.build_all(result, root / "answer", cfg, inputs_dir=root / "inputs")
    for wid in result["webinars"]:
        write_text(rep / f"EVENT_REPORT_{wid}.md", reports.event_report(wid, R))
    write_text(rep / "OUTCOMES.md", reports.outcomes_report(R))
    write_text(rep / "VALIDATION.md", reports.validation_report(R))
    write_text(rep / "TIMING.md", reports.timing_report(R))
    write_csv(rep / "key_figures.csv", [{"key": k, "value": v} for k, v in reports.key_figures(R)], ["key", "value"])
    write_csv(rep / "outcomes_simulated.csv", R["sim_rows"], list(R["sim_rows"][0].keys()))
    ex = reports.worked_example(R, root / "inputs", out)
    write_text(rep / "WORKED_EXAMPLE.md", "\n".join(["# Worked example", "", "One attendee on an open deal, followed from the export to the task. Synthetic data.", "",
                                                      "Export row:", "", "```", ex["export_line"], "```", "", "Registrant row after matching, classification and scoring:", "", "```", ex["registrant_line"], "```", "",
                                                      "Task written to the CRM stand-in:", "", "```", ex["task_line"], "```", "", "Timing row:", "", "```", ex["timing_line"], "```", ""]))
    (rep / "charts").mkdir(parents=True, exist_ok=True)
    charts.funnel_chart(R, rep / "charts" / "funnel_by_category.png")
    charts.routing_chart(R, rep / "charts" / "where_registrants_were_routed.png")
    charts.band_chart(R, rep / "charts" / "meetings_by_engagement_band.png")
    for r in result["run_log"]:
        log(f"{r['webinar_id']:24s} {r['run']:9s} registrants {r['registrants']:4d}  created {r['records_created']:4d}  updated {r['records_updated']:3d}  unchanged {r['records_unchanged']:4d}")
    log(f"simulated meetings {R['outcomes']['base']['meetings']} of {R['outcomes']['base']['n']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
