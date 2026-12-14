"""One command: python workflows/deal-to-invoice/run.py
Regenerates the inputs and answer files, runs the simulations, and rewrites reports/, charts and notes/VALIDATION.md."""
import sys
import tempfile
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from d2ilib import analysis as an  # noqa: E402
from d2ilib import charts, reports, validation, vtext  # noqa: E402
from d2ilib.config import REPO_ROOT, fault_profile, load_config  # noqa: E402
from d2ilib.crm import invoiceable_deals, scope_counts  # noqa: E402
from d2ilib.generate_inputs import generate  # noqa: E402
from d2ilib.simulate import load_env, run_pipeline  # noqa: E402


def main(out_dir=None, quiet=False):
    cfg = load_config()
    out = Path(out_dir) if out_dir else HERE / "reports"
    (out / "charts").mkdir(parents=True, exist_ok=True)
    generate(cfg, REPO_ROOT / cfg["inputs_dir"], REPO_ROOT / cfg["answer_dir"])
    crm, inputs, sf = load_env(cfg)
    n_seeds = cfg["report_seeds"]
    with tempfile.TemporaryDirectory() as work:
        runs = {"primary": run_pipeline(cfg, crm, inputs, sf, work, name="primary"),
                "nofault": run_pipeline(cfg, crm, inputs, sf, work, faults=fault_profile(cfg, []), name="nofault"),
                "pooled": [run_pipeline(cfg, crm, inputs, sf, work, seed=s, name="pooled") for s in range(1, n_seeds + 1)]}
        w = cfg["scenarios"]["worker_down"]
        worker = run_pipeline(cfg, crm, inputs, sf, work, faults=fault_profile(cfg, []), worker_down=[(w["start"], w["end"])], name="worker")
        worker_pool = [run_pipeline(cfg, crm, inputs, sf, work, faults=fault_profile(cfg, []), worker_down=[(w["start"], w["end"])], seed=s_, name="worker") for s_ in range(1, n_seeds + 1)]
        o = cfg["faults"]["outage"]
        moved = []
        for k in [x for x in range(-10, 11) if x]:
            sh = timedelta(days=14 * k)
            fl = deepcopy(cfg["faults"])
            fl["outage"] = {"start": o["start"] + sh, "end": o["end"] + sh}
            moved.append(an.detection(run_pipeline(cfg, crm, inputs, sf, work, faults=fl, name="moved"), o["start"] + sh, o["end"] + sh))
        spread_m = an.detection_spread(moved)
        primary = runs["primary"]
        scope = scope_counts(crm, cfg)
        rd = an.readiness(primary)
        pf = an.period_facts(primary, crm, cfg)
        cmp = an.amount_comparison(crm, cfg, invoiceable_deals(crm, cfg))
        lag = an.lag_tables(runs, inputs, cfg["report"]["small_sample_deals"], cfg["sim"]["tick_minutes"])
        o = cfg["faults"]["outage"]
        det_o = an.detection(primary, o["start"], o["end"])
        det_w = an.detection(worker, w["start"], w["end"])
        spread_o = an.detection_spread([det_o] + [an.detection(r, o["start"], o["end"]) for r in runs["pooled"]])
        spread_w = an.detection_spread([det_w] + [an.detection(r, w["start"], w["end"]) for r in worker_pool])
        windows = [(o["start"], o["end"]), (cfg["faults"]["slow"]["start"], cfg["faults"]["slow"]["end"])]
        alerts_all = an.all_window_alerts(primary, windows)
        matrix = {"honors": an.chaos_matrix(cfg, crm, inputs, sf, work, honors=True), "ignores": an.chaos_matrix(cfg, crm, inputs, sf, work, honors=False)}
        answer = validation.read_answer(REPO_ROOT / cfg["answer_dir"])
        gate_v = validation.validate_gate(primary, crm, answer)
        seeds = [cfg["seed"]] + list(range(1, n_seeds + 1))
        recon_v = validation.validate_recon(cfg, crm, inputs, sf, work, seeds, cfg["seed"], REPO_ROOT / cfg["answer_dir"])
        summary = an.headline(cfg, scope, rd, lag, det_o, det_w, matrix, gate_v, recon_v, primary, cmp, spread_o, spread_w, spread_m, pf)
        charts.detection_chart(primary, det_o, cfg, out / "charts" / "detection_outage.png")
        files = {"READINESS.md": reports.readiness_md(scope, rd, cfg, cmp, pf), "LAG.md": reports.lag_md(lag, cfg), "DETECTION.md": reports.detection_md(cfg, det_o, det_w, alerts_all, spread_o, spread_w, spread_m),
                 "CHAOS.md": reports.chaos_md(matrix, cfg), "RUNBOOK.md": reports.runbook_md(cfg), "SUMMARY.md": reports.summary_md(summary)}
        for name, text in files.items():
            (out / name).write_text(text, encoding="utf-8")
        fq = ["deal_id,reason,owner_role,opened_at,resolved_at"] + [f"{r['deal_id']},{r['reason']},{r['owner_role']},{r['opened_at'].isoformat()},{r['resolved_at'].isoformat() if r['resolved_at'] else ''}"
                                                                for r in sorted(primary.fix_rows, key=lambda r: (r["opened_at"], r["deal_id"], r["reason"]))]
        (out / "fix_queue.csv").write_text("\n".join(fq) + "\n", encoding="utf-8")
        (HERE / "notes/VALIDATION.md").write_text(vtext.validation_md(cfg, gate_v, recon_v), encoding="utf-8")
    if not quiet:
        print("\n".join(f"{k}: {v}" for k, v in summary.items()))
    return summary


if __name__ == "__main__":
    main()
