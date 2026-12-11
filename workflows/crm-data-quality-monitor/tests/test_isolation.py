"""The monitor never reads answer/. Source scan, then a run with the folder absent that gives identical outputs."""
import filecmp
import re
import shutil
from pathlib import Path

from dqmon import pipeline

BUILD = Path(__file__).resolve().parent.parent
ALLOWED = {"validate.py", "gen_inputs.py"}


def test_pipeline_sources_do_not_mention_the_answer_folder():
    for f in sorted((BUILD / "dqmon").glob("*.py")):
        if f.name in ALLOWED:
            continue
        text = f.read_text(encoding="utf-8").lower()
        assert not re.search(r"""["']answer["']|answer_dir|read_key|answer/""", text.replace("`answer/`", "")), f.name


def test_only_validation_reads_the_key():
    readers = [f.name for f in sorted((BUILD / "dqmon").glob("*.py")) if "planted_problems" in f.read_text() or "duplicate_pairs" in f.read_text()]
    assert readers == ["gen_inputs.py", "validate.py"]


def test_monitor_gives_identical_outputs_with_the_answer_folder_absent(built, tmp_path):
    D = built["dirs"]
    shutil.copytree(D["inputs"], tmp_path / "inputs")
    assert not (tmp_path / "answer").exists()
    worlds, q, rules, base = pipeline.run_monitor(built["cfg"], tmp_path / "inputs")
    pipeline.write_outputs(built["cfg"], worlds, q, tmp_path / "out")
    names = sorted(p.relative_to(D["out"]) for p in D["out"].rglob("*") if p.is_file())
    assert len(names) > 100
    for n in names:
        assert (tmp_path / "out" / n).exists(), n
        assert filecmp.cmp(D["out"] / n, tmp_path / "out" / n, shallow=False), n
