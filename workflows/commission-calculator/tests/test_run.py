"""The run command: repeatable byte for byte, closed months untouched, answer key isolated."""
import re
import shutil
import sys
from pathlib import Path

import pytest

from commcalc.common import BUILD

SKIP_DIRS = {"__pycache__", ".pytest_cache"}


def copy_build(dst):
    def ignore(d, names):
        return [n for n in names if n in SKIP_DIRS]
    shutil.copytree(BUILD, dst, ignore=ignore)


def files(root):
    return {p.relative_to(root): p for p in sorted(Path(root).rglob("*")) if p.is_file() and not (SKIP_DIRS & set(p.parts))}


@pytest.fixture(scope="module")
def rerun(tmp_path_factory):
    dst = tmp_path_factory.mktemp("copy") / "b"
    copy_build(dst)
    import importlib.util
    spec = importlib.util.spec_from_file_location("run_copy", dst / "run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_copy"] = mod
    spec.loader.exec_module(mod)
    mod.main(build=dst, quiet=True)
    return dst


def test_run_rewrites_every_generated_file_byte_for_byte(rerun):
    a, b = files(BUILD), files(rerun)
    assert set(a) == set(b)
    for rel in a:
        if rel.suffix == ".png":
            continue
        assert a[rel].read_bytes() == b[rel].read_bytes(), rel


def test_closed_month_files_keep_their_modification_time_across_a_run(rerun):
    first = {p: p.stat().st_mtime_ns for p in (rerun / "out" / "locks").glob("*.json")}
    mod = sys.modules["run_copy"]
    mod.main(build=rerun, quiet=True)
    for p, t in first.items():
        assert p.stat().st_mtime_ns == t, p.name


def test_after_a_rate_change_in_the_plan_only_the_open_month_moves(rerun, tmp_path):
    dst = tmp_path / "b"
    shutil.copytree(rerun, dst)
    plan = (dst / "plan.yaml").read_text().replace('base_rate: "0.08"', 'base_rate: "0.09"')
    (dst / "plan.yaml").write_text(plan)
    mod = sys.modules["run_copy"]
    mod.main(build=dst, quiet=True)
    for p in (rerun / "out" / "ledger").glob("*.csv"):
        assert (dst / "out" / "ledger" / p.name).read_bytes() == p.read_bytes()
    old = (rerun / "out" / "statement_lines.csv").read_text().splitlines()
    new = (dst / "out" / "statement_lines.csv").read_text().splitlines()
    changed_periods = {l.split(",")[1] for l in set(new) ^ set(old) if l and not l.startswith("line_id")}
    assert changed_periods == {"2026-11"}
    check = (dst / "out" / "lock_check.csv").read_text()
    assert "differs" in check          # the closed months that the new rate would have changed are reported, not rewritten


def test_the_pipeline_never_reads_the_answer_key():
    src = sorted((BUILD / "commcalc").glob("*.py"))
    for p in src:
        if p.name in ("validate.py", "generate_inputs.py"):
            continue
        text = p.read_text()
        assert not re.search(r"answer", text, flags=re.I), p.name
    # the generator writes it, never reads it
    gen = (BUILD / "commcalc" / "generate_inputs.py").read_text()
    assert "read_csv(answer" not in gen and "open(answer" not in gen


def test_moving_the_answer_folder_away_changes_nothing(tmp_path):
    from commcalc.pipeline import run_pipeline
    a = run_pipeline(out_dir=tmp_path / "a", rebuild=True)
    moved = BUILD / "answer"
    hidden = BUILD / "answer_hidden_for_test"
    moved.rename(hidden)
    try:
        b = run_pipeline(out_dir=tmp_path / "b", rebuild=True)
    finally:
        hidden.rename(moved)
    assert a.ledger.lines == b.ledger.lines
    for p in sorted((tmp_path / "a").rglob("*")):
        if p.is_file():
            assert p.read_bytes() == (tmp_path / "b" / p.relative_to(tmp_path / "a")).read_bytes()
