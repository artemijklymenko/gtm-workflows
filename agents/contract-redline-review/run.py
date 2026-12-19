"""Rebuild every input, output and report for the contract redline review.

    python agents/contract-redline-review/run.py

Order: inputs and answer key, eval cases, review pages and escalation rows, proposals and audit log, then reports.
The rules baseline is the back end. A live model is never called here (see live/).
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = next((p for p in [HERE] + list(HERE.parents) if (p / "data" / "out" / "accounts.csv").is_file()), None)
for p in (str(ROOT), str(HERE)):
    if p and p not in sys.path:
        sys.path.insert(0, p)


def main(target=None, quiet=False):
    """Run every stage. `target` is a folder to write into (a copy of the build's playbook and config go in). Default is this folder."""
    from redline import approvals, gen_contracts, pipeline
    from redline.context import load_deal_table
    from redline.playbook import PlaybookError

    target = Path(target) if target else HERE
    if target != HERE:
        target.mkdir(parents=True, exist_ok=True)
        for name in ("playbook.yaml", "config.yaml"):
            shutil.copy(HERE / name, target / name)
    cfg = pipeline.load_config(target)
    say = (lambda *a: None) if quiet else print
    gen_contracts.generate_inputs(target, ROOT, cfg)
    from redline import evalgen
    evalgen.write_cases(target, ROOT, cfg)
    try:
        result = pipeline.run_pipeline(target, ROOT, cfg=cfg)
    except (PlaybookError, pipeline.InputError) as e:
        print(f"stopped: {e}")
        raise SystemExit(2)
    deals = load_deal_table(ROOT)
    demo = approvals.run_approvals(result["out_dir"], result["reviews"], result["playbook"], deals, cfg, result["template"])
    summary = pipeline.summarise(result)
    summary["approval_demo"] = [d["case"] + ": " + d["status"] for d in demo]
    (result["out_dir"] / "run_summary.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    from redline import reports
    summary.update(reports.write_all(target, ROOT, cfg, result))
    say(f"reviewed {summary['contracts_reviewed']} contracts, {summary['changes']} changes, {summary['cosmetic_edits_set_aside']} cosmetic edits set aside")
    return summary


if __name__ == "__main__":
    main()
