"""One command: python workflows/gtm-stack-audit/run.py
Regenerates the inputs and the answer key, runs the audit, and rewrites out/ and reports/. Same seed, same bytes (PNG charts excepted)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from stackaudit import charts, pipeline, reports, validation  # noqa: E402
from stackaudit.config import AuditError, find_repo_root, load_config  # noqa: E402
from stackaudit.generate import generate  # noqa: E402


def main(root=None, quiet=False):
    """Build everything under `root` (default: this folder). Returns the results dict."""
    root = Path(root) if root else HERE
    cfg = load_config()
    repo = find_repo_root()
    generate(cfg, root / "inputs", root / "answer", repo)
    res = pipeline.analyse(root / "inputs", cfg, repo)
    pipeline.write_outputs(res, cfg, root / "out")
    (root / "reports").mkdir(parents=True, exist_ok=True)
    charts.make_all(res, cfg, root / "reports" / "charts")
    (root / "reports" / "STACK_AUDIT.md").write_text(reports.memo(res, cfg), encoding="utf-8")
    (root / "reports" / "TOOL_REQUEST_RUBRIC.md").write_text(reports.rubric_page(res, cfg), encoding="utf-8")
    validation.write(res, cfg, root / "answer", root / "reports" / "VALIDATION.md")
    if not quiet:
        t = res["totals"]["all"]
        print(f"Audited {len(res['data'].tools)} tools. Plan: {t['items']} items, run-rate saving {t['low']} to {t['high']} EUR a year. "
              f"{len(res['data'].quarantine)} input rows set aside. Files are in out/ and reports/.")
    return res


if __name__ == "__main__":
    try:
        main()
    except AuditError as e:
        print(f"Stopped: {e}", file=sys.stderr)
        sys.exit(1)
