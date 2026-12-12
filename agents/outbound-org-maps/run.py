"""One command that rebuilds inputs, outputs and reports.

    python agents/outbound-org-maps/run.py                    everything
    python agents/outbound-org-maps/run.py --pipeline-only    the pipeline alone, from the files already in inputs/

The pipeline (orgmap.agent) never reads answer/ or evals/. The reports step does, to score accuracy.
"""
import sys
from pathlib import Path

BUILD = Path(__file__).resolve().parent
sys.path.insert(0, str(BUILD))
for parent in BUILD.parents:
    if (parent / "data" / "out" / "accounts.csv").is_file():
        sys.path.insert(0, str(parent))
        break


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    from orgmap.agent import default_client, run_pipeline
    from orgmap.load import InputError

    pipeline_only = "--pipeline-only" in args
    if not pipeline_only:
        from orgmap.generate import generate
        print("inputs:", generate())
    try:
        result = run_pipeline()
    except InputError as e:
        print(f"stopped: {e}")
        return 1
    s = result["summary"]
    print(f"pipeline: {s['accounts']} accounts, {s['contacts_mapped']} contacts mapped, {s['model_calls']} step calls, {s['proposals']}, audit chain {'ok' if s['audit_ok'] else 'BROKEN'}")
    if pipeline_only:
        return 0
    from orgmap.common import load_config
    from orgmap.cut import cut_analysis
    from orgmap.evalrun import evaluate
    from orgmap.reports import write_all
    from orgmap.validate import load_truth, validate

    from agentkit.evals import load_recorded_live
    cfg = load_config()
    card = evaluate(default_client())
    truth = load_truth()
    validation = validate(result, truth)
    cut = cut_analysis(BUILD, result, truth)
    write_all(BUILD, cfg, result, card, validation, cut, live=load_recorded_live(BUILD))
    x = card["extra"]
    print(f"evals: role accuracy {x['role_accuracy']:.3f}, drafts {x['draft_passed']}/{x['draft_cases']}, verdict {x['step_verdict']}")
    print("reports written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
