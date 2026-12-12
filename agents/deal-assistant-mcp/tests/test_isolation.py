"""The pipeline never reads the eval cases or the answer key, and a run is repeatable byte for byte."""
import ast
import shutil
import tempfile
from pathlib import Path

from dealassist import pipeline
from dealassist.config import data_dir

from helpers import BUILD, CFG

PKG = BUILD / "dealassist"
EVAL_SIDE = {"evalrun", "grading", "evaluate", "live_entry"}
PIPELINE_ROOTS = ["pipeline", "demo"]


def imports_of(path):
    tree = ast.parse(path.read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 1:
            names.add(node.module.split(".")[0] if node.module else None)
            names.update(a.name for a in node.names if node.module is None)
        elif isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
    return {n for n in names if n}


def closure(roots):
    seen, todo = set(), list(roots)
    while todo:
        name = todo.pop()
        if name in seen or not (PKG / f"{name}.py").is_file():
            continue
        seen.add(name)
        todo += imports_of(PKG / f"{name}.py")
    return seen


def test_pipeline_modules_do_not_import_the_eval_side():
    reach = closure(PIPELINE_ROOTS)
    assert reach and not (reach & EVAL_SIDE), reach & EVAL_SIDE


def test_pipeline_sources_name_neither_the_eval_folder_nor_the_answer_key():
    for name in sorted(closure(PIPELINE_ROOTS)):
        text = (PKG / f"{name}.py").read_text()
        for banned in ("evals/", "answer/", "planted_notes", "cases.yaml", "reference.py"):
            assert banned not in text, (name, banned)


def test_no_module_reads_the_answer_key():
    for path in PKG.glob("*.py"):
        assert "planted_notes" not in path.read_text(), path.name


def test_only_run_py_and_the_eval_side_import_the_eval_side():
    for path in PKG.glob("*.py"):
        if path.stem in EVAL_SIDE:
            continue
        assert not (imports_of(path) & EVAL_SIDE), path.name


def test_the_server_and_service_do_not_import_the_eval_side_either():
    assert not (closure(["server", "service", "assistant"]) & EVAL_SIDE)


def run_to(tmp):
    tmp = Path(tmp)
    facts = pipeline.run_pipeline(CFG, tmp / "out", tmp / "notes.csv", tmp / "key.json")
    return facts, {p.relative_to(tmp).as_posix(): p.read_bytes() for p in sorted(tmp.rglob("*")) if p.is_file()}


def test_pipeline_run_twice_gives_the_same_bytes():
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        fa, files_a = run_to(a)
        fb, files_b = run_to(b)
    assert files_a == files_b and fa == fb and len(files_a) >= 8


def test_pipeline_output_equals_the_committed_files_with_the_eval_folders_moved_away():
    """Moves evals/ and answer/ out of the way, runs the pipeline, puts them back. The output must not change."""
    away = Path(tempfile.mkdtemp(prefix="dealassist-away-"))
    moved = []
    try:
        for name in ("evals", "answer"):
            shutil.move(str(BUILD / name), str(away / name))
            moved.append(name)
        with tempfile.TemporaryDirectory() as t:
            facts, files = run_to(t)
    finally:
        for name in moved:
            shutil.move(str(away / name), str(BUILD / name))
        shutil.rmtree(away, ignore_errors=True)
    assert (BUILD / "evals" / "cases.yaml").is_file() and (BUILD / "answer" / "planted_notes.json").is_file()
    for rel, data in files.items():
        if rel.startswith("out/"):
            assert (BUILD / rel).read_bytes() == data, rel
    assert files["notes.csv"] == (BUILD / "inputs" / "record_notes.csv").read_bytes()
    assert files["key.json"] == (BUILD / "answer" / "planted_notes.json").read_bytes()


def test_no_source_reads_the_clock_or_unseeded_randomness():
    for path in PKG.glob("*.py"):
        text = path.read_text()
        for banned in ("datetime.now", "date.today", "time.time(", "time.sleep", "uuid4", "os.urandom"):
            assert banned not in text, (path.name, banned)
        if "random" in text:
            assert "random.Random(cfg[\"seed\"])" in text or "random.Random(" in text, path.name


def test_the_shared_data_folder_is_read_not_written():
    import hashlib

    def digest():
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(data_dir(CFG).glob("*.csv"))}
    before = digest()
    with tempfile.TemporaryDirectory() as t:
        run_to(t)
    assert before and digest() == before
