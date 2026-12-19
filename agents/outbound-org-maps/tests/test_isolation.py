import builtins
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from orgmap.agent import run_pipeline
from orgmap.common import BUILD, repo_root

ROOT = repo_root(BUILD)
PIPELINE = ["agent", "load", "classify", "draft", "mapping", "coverage", "plan", "render", "budget", "common", "taxonomy"]
FORBIDDEN = re.compile(r"""['"/]answer['"/]|\banswer/|\bevals/|['"]evals['"]|contacts_truth|cases\.yaml""")


def test_pipeline_source_never_names_the_answer_or_eval_folders():
    for name in PIPELINE:
        text = (BUILD / "orgmap" / f"{name}.py").read_text()
        assert not FORBIDDEN.search(text), name


def test_only_reports_and_validation_modules_name_them():
    named = {p.stem for p in (BUILD / "orgmap").glob("*.py") if FORBIDDEN.search(p.read_text())}
    assert named <= {"evalrun", "validate", "generate", "live", "reports", "cut"}


def test_pipeline_opens_no_file_in_answer_or_evals(tmp_path, monkeypatch):
    seen = []
    real_open = builtins.open
    real_read = Path.read_text
    real_op = Path.open

    def spy_open(f, *a, **k):
        seen.append(str(f))
        return real_open(f, *a, **k)

    def spy_read(self, *a, **k):
        seen.append(str(self))
        return real_read(self, *a, **k)

    def spy_path_open(self, *a, **k):
        seen.append(str(self))
        return real_op(self, *a, **k)
    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(Path, "read_text", spy_read)
    monkeypatch.setattr(Path, "open", spy_path_open)
    w = tmp_path / "agents" / "outbound-org-maps"
    w.mkdir(parents=True)
    shutil.copy(BUILD / "config.yaml", w / "config.yaml")
    shutil.copytree(BUILD / "inputs", w / "inputs")
    run_pipeline(w, root=ROOT, demo=False, write=False)
    assert seen and not [s for s in seen if "/answer/" in s or "/evals/" in s]


def test_run_without_answer_and_evals_gives_the_same_outputs(tmp_path):
    work = tmp_path / "agents" / "outbound-org-maps"
    work.mkdir(parents=True)
    for name in ("orgmap", "prompts", "inputs"):
        shutil.copytree(BUILD / name, work / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("config.yaml", "agent.yaml", "run.py"):
        shutil.copy(BUILD / name, work / name)
    os.symlink(ROOT / "data", tmp_path / "data")
    os.symlink(ROOT / "agentkit", tmp_path / "agentkit")
    assert not (work / "answer").exists() and not (work / "evals").exists()
    r = subprocess.run([sys.executable, str(work / "run.py"), "--pipeline-only"], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr[-400:]
    skip = {"scorecard.md", "scorecard.json"}          # written by the reports step, not by the pipeline
    got = {p.relative_to(work / "out"): p.read_bytes() for p in (work / "out").rglob("*") if p.is_file() and p.name not in skip}
    want = {p.relative_to(BUILD / "out"): p.read_bytes() for p in (BUILD / "out").rglob("*") if p.is_file() and p.name not in skip}
    assert got == want and len(got) > 200


def test_missing_input_stops_run_py_with_a_message_not_a_traceback(tmp_path):
    work = tmp_path / "agents" / "outbound-org-maps"
    work.mkdir(parents=True)
    for name in ("orgmap", "prompts", "inputs"):
        shutil.copytree(BUILD / name, work / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("config.yaml", "run.py"):
        shutil.copy(BUILD / name, work / name)
    os.symlink(ROOT / "data", tmp_path / "data")
    os.symlink(ROOT / "agentkit", tmp_path / "agentkit")
    (work / "inputs" / "suppression.csv").unlink()
    r = subprocess.run([sys.executable, str(work / "run.py"), "--pipeline-only"], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 1 and "suppression.csv" in r.stdout and "Traceback" not in r.stderr
