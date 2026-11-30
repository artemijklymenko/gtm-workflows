"""One command: python forecast-and-pipeline/run.py   (writes reports/ and reports/charts/)."""
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from forecastlib import analysis as an  # noqa: E402
from forecastlib import reports  # noqa: E402
from forecastlib.config import REPO_ROOT, load_config  # noqa: E402
from forecastlib.coverage import quarterly_quota  # noqa: E402
from forecastlib.engine import Engine  # noqa: E402
from forecastlib.forecast import deals_due_in_quarter  # noqa: E402
from forecastlib.backtest import snapshots_in_quarter  # noqa: E402
from forecastlib.loader import load_data  # noqa: E402
from forecastlib.quarters import parse_quarter  # noqa: E402
from forecastlib.reviewpack import build_review, pick_headline  # noqa: E402


def rep_notes(review, track, data, cfg_max):
    """Plain sentences about reps, each backed by the track record numbers."""
    notes = []
    team = track["team"]["rate"]
    for r in review["reps"]:
        c = r["commit"]
        if not c:
            continue
        if c["fallback"]:
            notes.append(f"{r['name']}: {c['n']} Commit deals on record, below the minimum of 8, so the team rate is used.")
        elif c["factor"] <= 0.75:
            notes.append(f"{r['name']}: {c['wins']} of {c['n']} Commit deals closed in the quarter ({reports.p0(c['raw_rate'])}) against {reports.p0(team)} for the team. "
                         f"Commit is weighted at {c['factor']:.2f} times the team rate. {r['n_flagged']} of {r['n_due']} deals due this quarter are flagged.")
        elif c["factor"] >= 1.25:
            notes.append(f"{r['name']}: {c['wins']} of {c['n']} Commit deals closed in the quarter ({reports.p0(c['raw_rate'])}) against {reports.p0(team)} for the team. "
                         f"Commit is weighted at {c['factor']:.2f} times the team rate (the upper limit is {cfg_max}), so this rep's Commit has been more reliable than the team's.")
    return notes


def main(out_dir=None, quiet=False):
    cfg = load_config()
    as_of = cfg["current_state_date"]
    data = load_data(str(REPO_ROOT / cfg["data_dir"]), as_of)
    engine = Engine(data, cfg)
    quarters = [parse_quarter(q) for q in cfg["backtest_quarters"]]
    cfg["_quarters"] = quarters
    out = Path(out_dir) if out_dir else HERE / "reports"
    charts_dir = out / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)

    real_dates = [d for d in data.snapshot_dates if d != as_of]
    prev_date = real_dates[-1]
    R = {"cfg": cfg, "data": data, "as_of": as_of, "checks": an.data_checks(data, cfg), "sticky": an.category_stickiness(data),
         "push": an.push_analysis(engine), "stage": an.stage_analysis(engine, as_of),
         "track": an.track_analysis(engine, as_of), "coverage": an.coverage_analysis(engine, quarters),
         "conversion": an.conversion_analysis(engine), "backtest": an.backtest_analysis(engine, quarters),
         "sensitivity": an.sensitivity(data, cfg, quarters), "warning": an.early_warning_analysis(engine, quarters),
         "quota": quarterly_quota(data.reps, cfg["quarters_per_year"])}
    R["rep_label"] = {k: f"{k} {r['name']}" for k, r in data.reps.items()}
    first_snap = snapshots_in_quarter(data, quarters[0])[0]
    last_snap = snapshots_in_quarter(data, quarters[-1])[0]
    w1, w2 = engine.weights(first_snap), engine.weights(last_snap)
    R["cold"] = {"commit_n": w1["team"]["all"]["Commit"]["n"], "commit_wins": w1["team"]["all"]["Commit"]["wins"],
                 "pairs": len(w2["reps"]), "commit_rate": w1["team"]["all"]["Commit"]["rate"], "pairs_real_q1": sum(1 for v in w1["reps"].values() if not v["fallback"]),
                 "pairs_real_last": sum(1 for v in w2["reps"].values() if not v["fallback"])}
    main_methods = ("raw_commit", "team_cb", "rep_cal_risk")
    by_mw = {m: R["backtest"]["all"][m]["by_week"] for m in main_methods}
    head = pick_headline(by_mw, main_methods)
    R["headline_error"] = sum(by_mw[head][w]["mape"] for w in (6, 5, 4)) / 3
    R["review"] = build_review(engine, as_of, prev_date, head, ("raw_commit", "team_cb", "team_all", "rep_cal", "rep_cal_risk"))
    R["due_prev_count"] = len(deals_due_in_quarter(data, prev_date)[0])
    R["rep_notes"] = rep_notes(R["review"], R["track"], data, cfg["rep_calibration"]["factor_max"])

    (out / "PIPELINE_HEALTH.md").write_text(reports.pipeline_health(R, str(charts_dir)), encoding="utf-8")
    (out / "BACKTEST.md").write_text(reports.backtest_report(R, str(charts_dir)), encoding="utf-8")
    (out / "REVIEW_PACK.md").write_text(reports.review_pack(R, str(charts_dir)), encoding="utf-8")

    bt, ew, rv = R["backtest"]["all"], R["warning"], R["review"]
    f = rv["forecasts"][head]
    log = (lambda *a: None) if quiet else print
    log("RUN SUMMARY")
    for m in an.METHODS:
        log(f"backtest {m}: MAPE {bt[m]['mape']:.4f} bias {bt[m]['bias']:.4f} coverage {bt[m]['coverage']}")
    for r in ew["table"]:
        log(f"early warning lead>={r['lead']}: flagged {r['flagged']} failed {r['failed']} precision {r['precision']:.3f} recall {r['recall']:.3f} lift {r['lift']:.2f}")
    log(f"lead time: median {ew['lead']['median_lead']} flagged {ew['lead']['flagged']} never {ew['lead']['never_flagged']}")
    log(f"headline method: {head}")
    log(f"Q4 call as of {as_of}: expected {f['expected']:.0f} low {f['low']:.0f} high {f['high']:.0f} won {f['won_to_date']} raw_commit {rv['forecasts']['raw_commit']['expected']:.0f}")
    log(f"wrote {out}")
    return R


if __name__ == "__main__":
    main()
