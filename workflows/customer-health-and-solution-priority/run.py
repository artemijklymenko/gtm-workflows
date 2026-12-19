"""One command: python workflows/customer-health-and-solution-priority/run.py

Rebuilds every chart and both reports from the CSV files in data/out and config.yaml.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from health_priority import charts, pipeline, reports, validation  # noqa: E402

PROJECT = Path(__file__).resolve().parent


def main():
    R = pipeline.build()
    out = PROJECT / "reports"
    chart_dir = out / "charts"
    chart_dir.mkdir(parents=True, exist_ok=True)
    rows = charts.pick_heatmap_rows(R["scores"], R["customers"], R["cfg"]["heatmap"], R["cfg"]["as_of_month"])
    cb = R["backtest"]["by_lead"][1]["composite"]["events"]
    title = (f"In this data, {cb['red']} of {cb['n_observed']} customers that left or downgraded "
             f"were red the month before")
    charts.health_heatmap(R["scores"], R["customers"], R["accounts"], rows, R["months"],
                          chart_dir / "health_heatmap.png", title, R["cfg"]["health"]["bands"])
    charts.bubble_chart(R["rollup"], chart_dir / "solution_bubbles.png", R["cfg"]["priority"]["min_built_requests"])
    charts.stage_bars(R["rollup"], chart_dir / "stage_bars.png")
    charts.grid_counts(R["requests"], chart_dir / "request_grid.png")
    (out / "HEALTH_REPORT.md").write_text(reports.health_report(R), encoding="utf-8")
    (out / "SOLUTION_PRIORITY.md").write_text(reports.solution_report(R), encoding="utf-8")
    (PROJECT / "notes/VALIDATION.md").write_text(validation.validation_md(R), encoding="utf-8")
    bt = R["backtest"]
    print(f"Customers scored: {len(R['scores'])}, months: {len(R['months'])}")
    print(f"At-risk list as of {R['cfg']['as_of_date']}: {len(R['at_risk'])} customers")
    print(f"Backtest: {len(bt['events'])} events, {len(bt['renewals'])} renewals; "
          f"red 1/2/3 months before: " + ", ".join(f"{bt['by_lead'][k]['composite']['events']['red']}/{bt['by_lead'][k]['composite']['events']['n_observed']}" for k in (1, 2, 3)))
    print(f"Solutions ranked: {len(R['rollup'])}; requests ranked: {len(R['eligible'])} of {len(R['requests'])}")
    print(f"Wrote {out / 'HEALTH_REPORT.md'}, {out / 'SOLUTION_PRIORITY.md'} and {PROJECT / 'notes/VALIDATION.md'}")


if __name__ == "__main__":
    main()
