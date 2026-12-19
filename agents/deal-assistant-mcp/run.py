"""Rebuilds every generated file. Usage: python agents/deal-assistant-mcp/run.py [--pipeline-only]

The pipeline stage writes the notes, the tool catalogue, the demo transcript and out/pipeline_results.json.
The evaluate stage runs the 60 eval cases with the rules baseline and writes the reports, charts and the generated docs.
--pipeline-only stops after the first stage. That stage never reads the eval cases or the answer key.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parents[1])):
    if p not in sys.path:
        sys.path.insert(0, p)

from dealassist.config import data_dir, load_config  # noqa: E402
from dealassist.data import load_dataset  # noqa: E402
from dealassist.pipeline import run_pipeline  # noqa: E402


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cfg = load_config()
    notes_file = HERE / cfg["data"]["notes_file"]
    facts = run_pipeline(cfg, HERE / "out", notes_file, HERE / "answer" / "planted_notes.json")
    print(f"pipeline: {facts['data']['deals']} deals, {facts['tools']['count']} tools, demo audit chain ok: {facts['demo']['audit_chain_ok']}")
    if "--pipeline-only" in argv:
        return 0
    from dealassist.evaluate import run_evaluate
    ds = load_dataset(data_dir(cfg), notes_file)
    res = run_evaluate(cfg, ds, HERE, facts)
    print(f"evals: {res['passed']} of {res['checks']} checks passed ({res['pass_rate']:.1%}), verdict {res['verdict']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
