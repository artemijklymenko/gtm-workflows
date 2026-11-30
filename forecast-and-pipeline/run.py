"""One command: python forecast-and-pipeline/run.py   (writes reports/ and reports/charts/)."""
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from forecastlib import analysis as an  # noqa: E402
from forecastlib import reports  # noqa: E402
from forecastlib.config import REPO_ROOT, load_config  # noqa: E402
from forecastlib.behaviour import push_rate_by_rep, wins_never_in_commit  # noqa: E402
from forecastlib.coverage import quarterly_quota  # noqa: E402
from forecastlib.engine import Engine  # noqa: E402
from forecastlib.forecast import deals_due_in_quarter  # noqa: E402
from forecastlib.backtest import snapshots_in_quarter  # noqa: E402
from forecastlib.loader import load_data  # noqa: E402
from forecastlib.quarters import parse_quarter  # noqa: E402
from forecastlib.forecast import METHODS  # noqa: E402
from forecastlib.reviewpack import build_review  # noqa: E402


def rep_notes(review, track, R_habits, cfg_habits):
    """Plain sentences about reps, each backed by counts."""
    review_names = {r["rep"]: r["name"] for r in review["reps"]}
    notes = []
    habits, h = R_habits, cfg_habits
    push = habits["push"]
    med = sorted(v["per_100"] for v in push.values())[len(push) // 2]
    team_never = sum(v["never"] for v in habits["wins"].values()) / sum(v["wins"] for v in habits["wins"].values())
    for rep, v in push.items():
        if rep in review_names and v["per_100"] >= h["push_rate_multiple"] * med:
            notes.append(f"{review_names[rep]}: {v['pushes']} pushes in {v['deal_weeks']} deal-weeks, {v['per_100']:.1f} per 100 against a median of {med:.1f} across reps.")
    for rep, v in habits["wins"].items():
        if rep in review_names and v["wins"] >= h["never_commit_min_wins"] and v["share"] >= h["never_commit_min_share"]:
            notes.append(f"{review_names[rep]}: {v['never']} of {v['wins']} wins since {h['window_start']} were never in Commit at any snapshot (team {reports.p0(team_never)}).")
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
                 "commit_rate": w1["team"]["all"]["Commit"]["rate"]}
    R["review"] = build_review(engine, as_of, prev_date, METHODS, R["backtest"]["rows"], R["backtest"]["components"])
    R["due_prev_count"] = len(deals_due_in_quarter(data, prev_date)[0])
    R["habits"] = {"push": push_rate_by_rep(data, engine.pushes, as_of),
                   "wins": wins_never_in_commit(data, as_of, cfg["rep_habits"]["window_start"])}
    R["rep_notes"] = rep_notes(R["review"], R["track"], R["habits"], cfg["rep_habits"])

    (out / "PIPELINE_HEALTH.md").write_text(reports.pipeline_health(R, str(charts_dir)), encoding="utf-8")
    (out / "BACKTEST.md").write_text(reports.backtest_report(R, str(charts_dir)), encoding="utf-8")
    (out / "REVIEW_PACK.md").write_text(reports.review_pack(R, str(charts_dir)), encoding="utf-8")

    bt, ew, rv = R["backtest"]["all"], R["warning"], R["review"]
    f = rv["forecasts"]["team_all"]
    log = (lambda *a: None) if quiet else print
    log("RUN SUMMARY")
    for m in METHODS:
        log(f"backtest {m}: MAPE {bt[m]['mape']:.4f} bias {bt[m]['bias']:.4f}")
    for key in (("all", "deal", "missed"), ("commit", "deal", "missed"), ("all", "deal", "slipped"), ("all", "deal", "lost_in_quarter")):
        r = ew["table"][key]
        log(f"early warning {key}: flagged {r['flagged']} hits {r['hits']} precision {r['precision']:.3f} base {r['base_rate']:.3f} lift {r['lift']:.2f}")
    log(f"weeks of warning: {ew['warning']['caught']} of {ew['warning']['moved']} moved-out deals carried a deal-level flag")
    log(f"Q4 as of {as_of}: call (raw Commit) {rv['forecasts']['raw_commit']['expected']:.0f}, challenge figure {f['expected']:.0f}, won {f['won_to_date']}")
    log(f"wrote {out}")
    return R


if __name__ == "__main__":
    main()
