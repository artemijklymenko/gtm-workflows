"""One command: python workflows/buying-signal-routing/run.py

Generates the signals (fixed seed), runs the pipeline, writes the CRM-shaped files in out/, the reports (and the experiments page) and charts in
reports/, and notes/VALIDATION.md. Text outputs are identical on every run. PNG bytes can differ between matplotlib versions.
"""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from routing import backtest, charts, crm, experiments, monitor, reports, validation, volume, whatif  # noqa: E402
from routing.config import load_config  # noqa: E402
from routing.context import load_context, read_signal_rows  # noqa: E402
from routing.generate import generate, load_generator_config  # noqa: E402
from routing.pipeline import run_pipeline  # noqa: E402

WHATIF_PATH, WHATIF_VALUE = ["scoring", "type_points", "web_visit"], 25


def pick_examples(alerts):
    stacked = next((a for a in alerts if a["delivery"] == "instant" and a["score"]["stacked"]), alerts[0])
    cover = next((a for a in alerts if a["reason"] and "owner_" in a["reason"]), alerts[0])
    digest = next((a for a in alerts if a["delivery"] == "digest"), alerts[-1])
    return [("An alert that stacks two signal types", stacked), ("An alert routed to cover because the owner is away", cover), ("A digest item (the rep was at the daily cap)", digest)]


def main(quiet=False):
    t0 = time.time()
    log = (lambda *a: None) if quiet else print
    cfg = load_config()
    gcfg = load_generator_config()
    generate()
    ctx = load_context(cfg)
    raw = read_signal_rows(cfg)
    result = run_pipeline(ctx, raw, cfg)
    crm.write_outputs(result, ctx, cfg, HERE / "out")
    bt = backtest.run_backtest(result, ctx, cfg)
    vol = volume.stage_table(result, ctx, cfg)
    vol["extras"] = volume.extras(result, ctx, cfg)
    caps = volume.cap_sensitivity(ctx, raw, cfg)
    new, cmp = whatif.run_change(ctx, raw, cfg, result, WHATIF_PATH, WHATIF_VALUE)
    w = {"type": WHATIF_PATH[-1], "description": f"web_visit type points {cfg['scoring']['type_points']['web_visit']} to {WHATIF_VALUE} (`scoring.type_points.web_visit`)", "cmp": cmp,
         "mean_before": len(result["alerts"]) / vol["rep_days"], "mean_after": len(new["alerts"]) / vol["rep_days"]}
    R = {"cfg": cfg, "ctx": ctx, "raw": raw, "result": result, "backtest": bt, "volume": vol, "cap_rows": caps, "whatif": w,
         "monitor": monitor.run_monitor(result, cfg), "examples": pick_examples(result["alerts"]),
         "experiments": experiments.run_experiments(ctx, raw, cfg, result)}
    reports_dir = HERE / "reports"
    (reports_dir / "charts").mkdir(parents=True, exist_ok=True)
    (reports_dir / "PIPELINE_REPORT.md").write_text(reports.pipeline_report(R), encoding="utf-8")
    (reports_dir / "BACKTEST.md").write_text(reports.backtest_report(R), encoding="utf-8")
    (reports_dir / "VOLUME.md").write_text(reports.volume_report(R), encoding="utf-8")
    charts.volume_chart(vol, reports_dir / "charts" / "volume_by_stage.png")
    charts.distribution_chart(vol, reports_dir / "charts" / "rep_day_distribution.png")
    charts.backtest_chart(bt["alerts"], reports_dir / "charts" / "backtest_by_type.png", ["all"] + cfg["signal_types"])
    charts.cap_chart(caps, reports_dir / "charts" / "cap_sensitivity.png")
    (reports_dir / "EXPERIMENTS.md").write_text(validation.experiments_md(R, HERE / "answer", gcfg), encoding="utf-8")
    (HERE / "notes/VALIDATION.md").write_text(validation.build(R, HERE / "answer", gcfg), encoding="utf-8")
    st = result["stages"]
    log("RUN SUMMARY")
    for r in st["rows"]:
        log(f"{r['stage']}: in {r['in']} out {r['out']} removed {r['removed']}")
    log(f"alerts {st['alerts']} (instant {st['instant']}, digest {st['digest']}), queue {len(result['queue'])}, unmatched {len(result['unmatched'])}")
    for g in ["all"] + cfg["signal_types"]:
        a = bt["alerts"][g]
        log(f"alerts {g}: {a['hits']}/{a['units']} rate {a['rate']:.3f} matched {a['matched_rate']:.3f} lift {a['lift']:.2f} p {a['p_value']:.4f}")
    log(f"run time {time.time() - t0:.1f} s")
    return R


if __name__ == "__main__":
    main()
