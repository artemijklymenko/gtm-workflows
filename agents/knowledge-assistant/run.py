"""One command: python agents/knowledge-assistant/run.py

Rebuilds the inputs, runs the pipeline (which never reads evals/ or answer/), then writes the accuracy reports
(the only code that reads evals/ and answer/). `--pipeline-only` stops after the pipeline.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))

from knowassist import charts, reports  # noqa: E402
from knowassist.config import load_config  # noqa: E402
from knowassist.corpus import DocError  # noqa: E402
from knowassist.gen_inputs import generate  # noqa: E402
from knowassist.pipeline import run_pipeline  # noqa: E402


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    cfg = load_config()
    generate(cfg, HERE)
    try:
        summary = run_pipeline(cfg, HERE, HERE / "out")
    except DocError as e:
        print(f"stopped: {e}")
        return 2
    reports.write_doc_gaps(summary, HERE / "reports" / "DOC_GAPS.md")
    charts.gaps_chart(summary["gaps"], HERE / "reports" / "charts" / "doc_gaps.png")
    print(f"{summary['documents']} documents, {summary['passages']} passages, {summary['questions']} questions: "
          f"{summary['answered']} answered, {summary['not_in_documents']} declined, {summary['withheld']} withheld")
    if "--pipeline-only" not in args:
        from knowassist import accuracy
        accuracy.build(cfg, HERE, summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
