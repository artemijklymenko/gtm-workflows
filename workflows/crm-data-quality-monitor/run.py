"""One command: python workflows/crm-data-quality-monitor/run.py
Rebuilds the inputs and the answer key, runs three simulated worlds, writes out/, reports/ and the charts.
`--monitor-only` runs just the monitor on the files already in inputs/ (no answer key, no reports)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from dqmon import charts, pipeline, reports, validate  # noqa: E402
from dqmon.config import InputError, dirs, load_config  # noqa: E402
from dqmon.gen_inputs import generate  # noqa: E402


def monitor_only(root=None, inputs=None, quiet=False):
    cfg = load_config()
    D = dirs(cfg, root)
    worlds, q, rules, base = pipeline.run_monitor(cfg, Path(inputs) if inputs else D["inputs"])
    pipeline.write_outputs(cfg, worlds, q, D["out"])
    if not quiet:
        print(f"Monitor run finished: {len(worlds['C'].ledger.rows)} findings, {len(q)} quarantined row(s).")
    return worlds, q


def main(root=None, quiet=False, full=False):
    cfg = load_config()
    D = dirs(cfg, root)
    for p in D.values():
        p.mkdir(parents=True, exist_ok=True)
    (D["reports"] / "charts").mkdir(parents=True, exist_ok=True)
    gen = generate(cfg, D["inputs"], D["answer"])
    worlds, q, rules, base = pipeline.run_monitor(cfg, D["inputs"])
    pipeline.write_outputs(cfg, worlds, q, D["out"])
    planted, pairs = validate.read_key(D["answer"])
    B = worlds["B"]
    acc = validate.duplicate_eval(B.state, cfg, pairs, "account")
    con = validate.duplicate_eval(B.state, cfg, pairs, "contact")
    val = {"rules": validate.per_rule(planted, worlds["C"].ledger.rows, rules), "acc": acc, "con": con,
           "look": validate.lookalike_eval(B.state, cfg, pairs), "ablation": validate.ablation(B.state, cfg, pairs)}
    s = reports.summarise(cfg, worlds, rules, val)
    R = D["reports"]
    (R / "DATA_QUALITY.md").write_text(reports.data_quality_md(cfg, worlds, rules, s, val), encoding="utf-8")
    (R / "VALIDATION.md").write_text(reports.validation_md(cfg, worlds, rules, s, val), encoding="utf-8")
    (R / "PREVENTION.md").write_text(reports.prevention_md(cfg, worlds, rules), encoding="utf-8")
    slim = {k: v for k, v in s.items()}
    (R / "summary.json").write_text(json.dumps(slim, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    c = worlds["C"]
    from collections import Counter
    cnt = Counter(c.ledger.rows[f]["rule_id"] for f in c.ledger.open_ids)
    charts.score_chart(worlds, R / "charts" / "score_over_time.png")
    charts.rules_chart(sorted(cnt.items(), key=lambda x: (-x[1], x[0])), R / "charts" / "findings_by_rule.png")
    charts.dup_chart(acc["sweep"], cfg["duplicates"]["accounts"]["likely"], cfg["duplicates"]["accounts"]["possible"],
                     R / "charts" / "duplicate_precision_recall.png", acc["likely"]["recall"], acc["possible"]["recall"],
                     acc["likely"]["precision"], acc["possible"]["precision"])
    if not quiet:
        print(f"Inputs: {gen['accounts']} accounts, {gen['contacts']} contacts, {gen['deals']} deals, {gen['planted']} planted problems.")
        print("Score on the last day: " + ", ".join(f"{k} {s['score'][k]['last']:.2f}" for k in "ABC"))
        print(f"Findings: {s['findings_total']}. Auto fixes: {s['auto_fixes']}. Owner fixes: {s['owner_fixes']}. Merges applied: {s['merges_applied']}.")
    return {"summary": s, "worlds": worlds, "val": val, "rules": rules, "cfg": cfg, "dirs": D} if full else s


if __name__ == "__main__":
    try:
        if "--monitor-only" in sys.argv:
            ins = sys.argv[sys.argv.index("--inputs") + 1] if "--inputs" in sys.argv else None
            monitor_only(inputs=ins)
        else:
            main()
    except InputError as e:
        print(f"Cannot run: {e}")
        sys.exit(2)
