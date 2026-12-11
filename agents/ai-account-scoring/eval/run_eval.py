"""Run the evaluation set through the pipeline with the offline stand-in.

Reports the shadow tier agreement (a regression check on the hidden rubric) and the output-check results. It cannot judge brief QUALITY: the stand-in is a
template. The brief_must and brief_must_not notes are for a human or model grader once a live
model has produced real briefs.
Usage: python eval/run_eval.py
"""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from acctscore.config import ROOT, load_config, REPO_ROOT          # noqa: E402
from acctscore.data import load_accounts, read_csv       # noqa: E402
from acctscore.model_interface import standin_writer     # noqa: E402
from acctscore.pipeline import make_proposal             # noqa: E402
from acctscore.rubric import load_rubric                 # noqa: E402


def brief_text(brief):
    """All visible brief text as one string."""
    parts = [brief["headline"], brief["summary"], *brief["questions_for_first_call"]]
    return " ".join(parts + ([brief["signal_to_consider"]] if brief["signal_to_consider"] else []))


def run(cfg=None, eval_path=None):
    """Return a list of per-account results and a summary dict."""
    cfg = cfg or load_config()
    folder = (REPO_ROOT / cfg["data"]["folder"]).resolve()
    accounts = load_accounts(folder)
    segments = {r["segment_id"]: r["name"] for r in read_csv(folder / "segments.csv")}
    rubric = load_rubric(ROOT / "rubric" / "rubric.yaml")
    spec = yaml.safe_load(open(eval_path or ROOT / "eval" / "accounts.yaml"))["accounts"]
    rows = []
    for item in spec:
        acct = dict(accounts[item["account_id"]])
        acct.update(item.get("overrides") or {})
        prop = make_proposal(acct, rubric, cfg, segments, "2026-11-30", standin_writer)
        text = brief_text(prop["brief"]).lower()
        rows.append({
            "account_id": item["account_id"], "category": item["category"],
            "shadow_tier_expected": item["shadow_tier"], "shadow_tier": prop["shadow"]["tier"],
            "shadow_tier_ok": prop["shadow"]["tier"] == item["shadow_tier"],
            "checks_passed": prop["checks"]["passed"], "failures": prop["checks"]["failures"],
            "checks_expected": item.get("checks_expected_to_pass", True),
            "checks_as_expected": prop["checks"]["passed"] == item.get("checks_expected_to_pass", True),
            "must_include_ok": all(s.lower() in text for s in item["must_include_text"]),
            "must_not_ok": not any(s.lower() in text for s in item["must_not_include_text"]),
        })
    n = len(rows)
    summary = {"n": n, "shadow_tier_agreement": sum(r["shadow_tier_ok"] for r in rows), "checks_passed": sum(r["checks_passed"] for r in rows), "checks_as_expected": sum(r["checks_as_expected"] for r in rows),
               "must_include_ok": sum(r["must_include_ok"] for r in rows), "must_not_ok": sum(r["must_not_ok"] for r in rows)}
    return rows, summary


def main():
    rows, s = run()
    for r in rows:
        mark = "ok " if r["shadow_tier_ok"] and r["checks_as_expected"] else "BAD"
        print(f"{mark} {r['account_id']} {r['category']:<15} shadow tier expected {r['shadow_tier_expected']} got {r['shadow_tier']}  checks {'pass' if r['checks_passed'] else 'FAIL'}{'' if r['checks_expected'] else ' (expected: hostile field)'}")
    print(f"shadow check, tier agreement (rubric reproduced; the tier is not shown to anyone): {s['shadow_tier_agreement']}/{s['n']}")
    print(f"output checks passed: {s['checks_passed']}/{s['n']}; as expected (hostile-field accounts must FAIL): {s['checks_as_expected']}/{s['n']}")
    print(f"mechanical must-include / must-not text checks: {s['must_include_ok']}/{s['n']} and {s['must_not_ok']}/{s['n']}")
    print("NOTE: briefs come from the OFFLINE STAND-IN template. Brief quality cannot be judged until a live model runs.")


if __name__ == "__main__":
    main()
