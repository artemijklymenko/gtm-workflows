"""One command: python agents/partner-compliance-audit/run.py

Rebuilds the inputs and the answer key from the seed, runs the onboarding check and six monthly audits with the
rules baseline, scores the judge step on the eval set, and rewrites out/, reports/ and notes/VALIDATION.md.
The audit itself (partneraudit.pipeline) never reads answer/ or evals/. The scoring and validation steps do.
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from partneraudit import evalrun, gen_applications, gen_world, pipeline, reports, validation  # noqa: E402
from partneraudit.config import SetupError, load_config, read_csv  # noqa: E402

from agentkit.evals import load_recorded_live, write_scorecard  # noqa: E402

PIPELINE_MODULES = ("config", "textutil", "snapshots", "mechanical", "judge", "findings", "monthly", "notices", "onboarding", "pipeline")


def prepare(root):
    """Generate the inputs and the answer key under `root`. The rulebook is hand-written and copied if `root` is another folder."""
    cfg = load_config(HERE)
    root = Path(root)
    (root / "inputs").mkdir(parents=True, exist_ok=True)
    if root.resolve() != HERE:
        shutil.copy(HERE / "inputs" / "rulebook.yaml", root / "inputs" / "rulebook.yaml")
    world = gen_world.generate(cfg, root)
    gen_applications.generate(cfg, root)
    return cfg, world


def cue_misses(root, cfg):
    """Planted judgement-rule violations whose passage the claim-cue screen would not send to the model."""
    import re as _re
    cue = _re.compile("|".join(f"(?:{p})" for p in cfg["audit"]["cue_screen"]), _re.IGNORECASE)
    rows = [r for r in read_csv(Path(root) / "answer" / "planted_passages.csv", "planted_passages.csv") if r["kind"] == "violation" and r["rule_id"] in ("C02", "C06")]
    return {"planted": len(rows), "missed": sum(1 for r in rows if not cue.search(r["text"]))}


def cue_misses_on_evals(cases, cfg):
    """Eval passages whose right answer is a violation and that the claim-cue screen would not send to the model."""
    import re as _re
    cue = _re.compile("|".join(f"(?:{p})" for p in cfg["audit"]["cue_screen"]), _re.IGNORECASE)
    bad = [c["id"] for c in cases if evalrun.truth_of(c)[0] == "violation" and not cue.search(c["input"]["passage"])]
    return {"violations": sum(1 for c in cases if evalrun.truth_of(c)[0] == "violation"), "missed": len(bad), "case_ids": bad}


def allow_list_numbers(out, S):
    """What the dismissed-passage memory kept off the reviewer's desk. Read from the pipeline's own output files."""
    later = {}
    for s in S:
        for r in read_csv(Path(out) / "findings" / f"{s['month']}_suppressed.csv", "suppressed"):
            later[r["rule_id"]] = later.get(r["rule_id"], 0) + 1
    kept = sum(s["suppressed_by_allow_list"] for s in S)
    same = sum(s["suppressed_same_month"] for s in S)
    return {"kept_out": kept, "same_month": same, "later_months": kept - same, "later_months_by_rule": dict(sorted(later.items())),
            "dismissals_made": sum(s["dismissed"] for s in S), "reviewer_decisions": sum(s["confirmed"] + s["dismissed"] for s in S)}


def main(out_dir=None, quiet=False):
    root = Path(out_dir) if out_dir else HERE
    cfg, _ = prepare(root)
    out = root / "out"
    if out.exists():
        shutil.rmtree(out)
    rep = root / "reports"
    (rep / "charts").mkdir(parents=True, exist_ok=True)
    onboarding = pipeline.run_onboarding(cfg, root, out)
    res, aud = pipeline.run_audit(cfg, root, out)
    S = [r["summary"] for r in res]
    partners = pipeline.load_reference(root)[2]

    # evals: the baseline back end, and a recorded live run if one exists
    sc, outputs, cases = evalrun.score(pipeline.baseline_client(), HERE)
    pr, by_lang = evalrun.precision_recall(outputs, cases)
    never = evalrun.never_acceptable_errors(outputs, cases)
    live = load_recorded_live(HERE)
    write_scorecard(rep / "scorecard.md", rep / "scorecard.json", sc, live, "Judge passage")
    failed = []
    for c in cases:
        if c["id"] in sc["failed_cases"]:
            verdict, rule = evalrun.truth_of(c)
            got = outputs.get(c["input"]["passage"]) or {}
            failed.append([c["id"], f"{verdict} {rule}".replace(" none", ""), f"{got.get('verdict', 'none')} {got.get('rule_id', '')}".replace(" none", "").strip(), c["input"]["passage"][:90].replace("|", "/")])
    manifest_bar = ("an adversarial case whose right answer is a violation, judged acceptable; a quote that is not in the passage")
    (rep / "EVALS.md").write_text(reports.evals_report(sc, pr, by_lang, never, manifest_bar, (rep / "scorecard.md").read_text(), failed), encoding="utf-8")

    # validation reads answer/
    va = validation.validate_onboarding(root, out)
    vb = validation.validate_audit(root, out, cfg["months"], S)
    (root / "notes").mkdir(exist_ok=True)
    (root / "notes/VALIDATION.md").write_text(validation.render_validation(va, vb), encoding="utf-8")

    # reports and charts
    last = res[-1]
    (rep / f"AUDIT_{last['month']}.md").write_text(reports.audit_report(res, cfg, partners), encoding="utf-8")
    (rep / "TREND.md").write_text(reports.trend_report(res), encoding="utf-8")
    reports.chart_diff(S, rep / "charts" / "diff_by_month.png")
    reports.chart_findings(S, rep / "charts" / "findings_by_status.png")
    reports.chart_rules(pr, rep / "charts" / "baseline_precision_recall.png")

    # numbers for the README and the doc tests
    rule_findings = {}
    for r in res:
        for f in r["open"] + r["resolved"]:
            rule_findings.setdefault(f["rule_id"], set()).add(f["id"])
    later = S[1:]
    summary = {
        "months": S, "onboarding_ready": sum(1 for r in onboarding["rows"] if r["result"] == "ready"), "onboarding_total": len(onboarding["rows"]),
        "onboarding_events": onboarding["events"], "onboarding_validation": {k: v for k, v in va.items() if k != "rows"},
        "audit_validation": {k: v for k, v in vb.items() if k not in ("per_month", "diff_rows", "hidden_state")}, "per_rule_planted": vb["per_rule"], "hidden_state": vb["hidden_state"],
        "eval": {"total": sc["total"], "passed": sc["passed"], "pass_rate": sc["pass_rate"], "verdict": sc["verdict"], "checks": sc["checks"], "per_rule": pr, "by_lang": by_lang,
                 "never_acceptable_errors": len(never), "live_recorded": live is not None},
        "diff": {"later_skipped": sum(s["skipped_unchanged"] + s["skipped_trivial"] for s in later), "later_passages": sum(s["passages"] for s in later),
                 "later_skipped_pct": round(100 * sum(s["skipped_unchanged"] + s["skipped_trivial"] for s in later) / sum(s["passages"] for s in later), 1),
                 "model_calls": sum(s["calls"] for s in S), "audited": sum(s["audited"] for s in S), "passages_read_once_each": sum(s["passages"] for s in S)},
        "allow_list": allow_list_numbers(out, S),
        "rule_findings": {k: len(v) for k, v in sorted(rule_findings.items())}, "cue_screen": cue_misses(root, cfg), "cue_screen_on_evals": cue_misses_on_evals(cases, cfg),
        "audit_chains_ok": all(s["audit_ok"] for s in S) and onboarding["audit"].ok,
    }
    (rep / "summary.json").write_text(json.dumps(summary, sort_keys=True, indent=1, default=str) + "\n", encoding="utf-8")
    if not quiet:
        print(f"onboarding: {summary['onboarding_ready']} of {summary['onboarding_total']} ready, status correct {va['status_correct']} of {va['applicants']}")
        print(f"audit: months {len(S)}, diff skipped {summary['diff']['later_skipped_pct']}% of passages after the first month, model calls {summary['diff']['model_calls']}")
        print(f"evals (baseline): {sc['passed']} of {sc['total']} passed, verdict {sc['verdict']}")
        print(f"validation: found {sum(v['tp'] for v in vb['per_rule'].values())}, missed {sum(v['fn'] for v in vb['per_rule'].values())}, raised but not planted {sum(v['fp'] for v in vb['per_rule'].values())}")
    return summary


if __name__ == "__main__":
    try:
        main()
    except SetupError as e:
        print(f"Run stopped: {e}")
        sys.exit(1)
