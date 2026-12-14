"""One command: python workflows/forecast-and-pipeline/run.py   (writes reports/ and reports/charts/)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from forecastlib import analysis as an  # noqa: E402
from forecastlib import packs, reports  # noqa: E402
from forecastlib.backtest import snapshots_in_quarter  # noqa: E402
from forecastlib.config import REPO_ROOT, load_config  # noqa: E402
from forecastlib.coverage import quarterly_quota  # noqa: E402
from forecastlib.engine import Engine  # noqa: E402
from forecastlib.forecast import METHODS, dated_after_quarter, deals_due_in_quarter  # noqa: E402
from forecastlib.loader import load_data, previous_snapshot  # noqa: E402
from forecastlib.pullin import pull_in_deals  # noqa: E402
from forecastlib.quarters import parse_quarter  # noqa: E402
from forecastlib.reps import pull_ins_by_owner_and_quarter, push_rate_by_rep, rep_notes, wins_never_in_commit  # noqa: E402
from forecastlib.reviewpack import build_review, deal_level_example, what_happened  # noqa: E402


def main(out_dir=None, quiet=False, data_dir=None):
    """Run the whole analysis, write the reports and charts to `out_dir`, and return the results dict.

    `data_dir` replaces the data folder named in config.yaml (the tests use it to run on a changed copy)."""
    cfg = load_config()
    as_of = cfg["current_state_date"]
    data = load_data(str(data_dir or REPO_ROOT / cfg["data_dir"]), as_of)
    missing = an.missing_weeks(data)
    for key, day in cfg["examples"].items():
        if day not in data.snapshots:
            raise SystemExit(f"Stopped: the weekly snapshot for {day} is missing from the input, and config.yaml examples.{key} "
                             f"names that Monday. Restore the snapshot or point examples.{key} at a Monday that has one.")
    engine = Engine(data, cfg)
    quarters = [parse_quarter(q) for q in cfg["backtest_quarters"]]
    cfg["_quarters"] = quarters
    out = Path(out_dir) if out_dir else HERE / "reports"
    charts_dir = out / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)

    R = {"missing_weeks": missing, "cfg": cfg, "data": data, "as_of": as_of, "checks": an.data_checks(data, cfg), "sticky": an.category_stickiness(data),
         "push": an.push_analysis(engine), "stage": an.stage_analysis(engine, as_of), "track": an.track_analysis(engine, as_of),
         "backtest": an.backtest_analysis(engine, quarters), "sensitivity": an.sensitivity(data, cfg, quarters),
         "warning": an.early_warning_analysis(engine, quarters), "quota": quarterly_quota(data.reps, cfg["quarters_per_year"])}
    first_snap = snapshots_in_quarter(data, quarters[0])[0]
    w1 = engine.weights(first_snap)
    R["cold"] = {"commit_n": w1["team"]["all"]["Commit"]["n"], "commit_wins": w1["team"]["all"]["Commit"]["wins"],
                 "commit_rate": w1["team"]["all"]["Commit"]["rate"]}
    bt = R["backtest"]
    prev = lambda d: previous_snapshot(data, d)
    reviews = {k: build_review(engine, d, prev(d), bt["rows"], bt["components"])
               for k, d in (("worked", cfg["examples"]["worked"]), ("failure", cfg["examples"]["failure"]), ("current", as_of))}
    R["review"] = reviews["current"]
    R["review_worked"] = reviews["worked"]
    R["due_prev_by_date"] = {rv["prev_date"]: deals_due_in_quarter(data, rv["prev_date"])[0] for rv in reviews.values()}
    R["hindsight"] = {k: what_happened(engine, reviews[k]) for k in ("worked", "failure")}
    R["hindsight"]["worked"]["deal_level"] = deal_level_example(engine, cfg["examples"]["worked"], bt["rows"], bt["components"])

    # rep records (as of the current state)
    R["habits"] = {"push": push_rate_by_rep(data, engine.pushes, as_of), "wins": wins_never_in_commit(data, as_of, cfg["rep_habits"]["window_start"])}
    R["rep_names"] = {k: f"{k} {r['name']}" for k, r in data.reps.items() if r["annual_quota_eur"]}
    R["rep_notes"] = rep_notes(R["rep_names"], R["track"]["by_rep"], R["track"]["team"], R["habits"], cfg)
    finished = engine.weights(as_of)["pull_in"]["quarters"]
    by_owner = {}
    for d in pull_in_deals(data, finished):
        g = by_owner.setdefault(d["owner"], {"deals": 0, "eur": 0, "amounts": []})
        g["deals"] += 1
        g["eur"] += d["amount"]
        g["amounts"].append(d["amount"])
    top_owner = max(by_owner, key=lambda o: by_owner[o]["deals"])
    R["pullins"] = {"quarters": finished, "by_quarter": pull_ins_by_owner_and_quarter(data, finished), "by_owner_eur": by_owner,
                    "top2": sorted(by_owner[top_owner]["amounts"], reverse=True)[:2]}
    after = {}
    for item in dated_after_quarter(data, as_of):
        a_ = after.setdefault(item["owner"], [0, 0])
        a_[0] += 1
        a_[1] += item["amount"]
    R["open_after"] = {k: tuple(v) for k, v in after.items()}

    # the weekly packs describe their own date; warning text and quota are shared
    (out / "BACKTEST.md").write_text(reports.backtest_report(R, str(charts_dir)), encoding="utf-8")
    (out / "REP_RECORDS.md").write_text(reports.rep_records(R, str(charts_dir)), encoding="utf-8")
    (out / "REVIEW_PACK.md").write_text(packs.example_pack(R, reviews["worked"], R["hindsight"]["worked"], str(charts_dir)), encoding="utf-8")
    (out / "EXAMPLE_FAILURE.md").write_text(packs.failure_example(R, reviews["failure"], R["hindsight"]["failure"]), encoding="utf-8")
    (out / "CURRENT_QUARTER_CALL.md").write_text(packs.current_call(R, reviews["current"]), encoding="utf-8")

    log = (lambda *a: None) if quiet else print
    if missing:
        log("WARNING: no weekly snapshot for " + ", ".join(d.isoformat() for d in missing) + ". Those weeks are skipped; the reports say so.")
    log("RUN SUMMARY")
    for m in METHODS:
        log(f"backtest {m}: MAPE {bt['all'][m]['mape']:.4f} bias {bt['all'][m]['bias']:.4f}")
    ew = R["warning"]
    for key in (("all", "deal", "missed"), ("commit", "deal", "missed"), ("all", "deal", "slipped"), ("all", "deal", "lost_in_quarter")):
        r = ew["table"][key]
        log(f"early warning {key}: flagged {r['flagged']} hits {r['hits']} precision {r['precision']:.3f} base {r['base_rate']:.3f} lift {r['lift']:.2f}")
    log(f"weeks of warning: {ew['warning']['caught']} of {ew['warning']['moved']} moved-out deals carried a deal-level flag")
    for k, rv in reviews.items():
        log(f"{k} pack as of {rv['as_of']}: call {rv['forecasts']['raw_commit']['expected']:.0f}, challenge {rv['forecasts']['team_all']['expected']:.0f}, won {rv['forecasts']['raw_commit']['won_to_date']}")
    log(f"wrote {out}")
    return R


if __name__ == "__main__":
    main()
