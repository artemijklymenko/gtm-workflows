import re
import subprocess
import sys
from pathlib import Path

import pytest

import run as run_module

HERE = Path(__file__).resolve().parent.parent
TEXT_REPORTS = ["READINESS.md", "LAG.md", "DETECTION.md", "CHAOS.md", "RUNBOOK.md", "SUMMARY.md", "fix_queue.csv"]


GENERATED = ["VALIDATION.md"] + [f"inputs/{n}" for n in ("billing_details.csv", "corrections.csv", "crm_edits.csv", "crm_close_times.csv", "manual_baseline.csv")] \
    + ["answer/injected_problems.csv", "answer/finance_errors.csv"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    before = {n: (HERE / n).read_bytes() for n in GENERATED}
    out = tmp_path_factory.mktemp("reports")
    summary = run_module.main(out_dir=out, quiet=True)
    return out, summary, before


def test_text_reports_regenerate_identically_to_the_committed_ones(built):
    out, _, _ = built
    for name in TEXT_REPORTS:
        assert (out / name).read_bytes() == (HERE / "reports" / name).read_bytes(), name


def test_validation_inputs_and_answer_files_are_regenerated_identically(built):
    _, _, before = built
    for n in GENERATED:
        assert (HERE / n).read_bytes() == before[n], n
    assert b"not blind and not independent" in before["VALIDATION.md"]


def test_no_em_dashes_anywhere_in_the_folder():
    for p in HERE.rglob("*"):
        if p.suffix in (".md", ".py", ".yaml", ".csv", ".txt") and "__pycache__" not in p.parts:
            assert chr(0x2014) not in p.read_text(encoding="utf-8"), p


def test_every_chart_is_referenced_and_exists(built):
    out, _, _ = built
    text = "".join((out / n).read_text() for n in TEXT_REPORTS if n.endswith(".md"))
    charts = {p.name for p in (out / "charts").glob("*.png")}
    assert charts == {"lag_ecdf.png", "detection_outage.png"}
    for c in charts:
        assert f"charts/{c}" in text


def test_reports_say_it_is_synthetic(built):
    out, _, _ = built
    for n in ("LAG.md", "DETECTION.md", "CHAOS.md", "READINESS.md"):
        assert "synthetic" in (out / n).read_text()
    assert "assumption" in (out / "LAG.md").read_text()


def test_headline_numbers_are_pinned(built):
    _, s, _ = built
    assert s["deals in scope (accepted quote)"] == 35 and s["ready at close"] == 13 and s["in the fix queue at close"] == 22
    assert s["chaos runs"] == 42 and s["chaos runs with invariants held"] == 42
    assert s["gate: missed"] == 0 and s["gate: false alarms"] == 0
    assert s["reconciliation: missed"] == 0 and s["reconciliation: false alarms"] == 0


def test_requirements_has_only_the_allowed_packages():
    names = {re.split(r"[<>=]", l)[0].strip().lower() for l in (HERE / "requirements.txt").read_text().split()}
    assert names == {"pyyaml", "pytest", "matplotlib"}


def test_pipeline_imports_only_standard_library_and_the_allowed_packages():
    allowed = set(sys.stdlib_module_names) | {"yaml", "matplotlib", "pytest", "d2ilib", "oracle", "helpers", "run"}
    for p in list((HERE / "d2ilib").glob("*.py")) + list((HERE / "tests").glob("*.py")) + [HERE / "run.py"]:
        for m in re.findall(r"^(?:import|from)\s+([A-Za-z_][A-Za-z0-9_]*)", p.read_text(encoding="utf-8"), re.M):
            assert m in allowed, (p.name, m)
