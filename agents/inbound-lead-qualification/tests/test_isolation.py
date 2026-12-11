"""The pipeline must never read answer/ or evals/. A source scan, and a run with both folders moved away."""
import ast
import re
import shutil
from pathlib import Path

from leadqual.common import BUILD, load_config
from leadqual.pipeline import run_pipeline

PIPELINE_MODULES = ["pipeline", "intake", "crm", "match", "enrich", "assign", "routing", "fit", "read_message", "draft", "worktime", "langs", "outputs", "approval_demo",
                    "fastaudit", "budget", "injection", "common", "__init__"]
CHECKS_ONLY = ["validation", "gen_inputs", "evals_run", "live_entry", "reports"]
TOUCH = re.compile(r"""["'/](answer|evals)["'/]|answer/|evals/|lead_truth|cases\.yaml""")


def test_no_pipeline_module_names_the_answer_key_or_the_eval_cases():
    for name in PIPELINE_MODULES:
        tree = ast.parse((BUILD / "leadqual" / f"{name}.py").read_text(encoding="utf-8"))
        docstrings = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
                      and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)}
        strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings]
        assert not [s for s in strings if TOUCH.search(s)], name


def test_no_pipeline_module_imports_a_checking_module():
    for name in PIPELINE_MODULES:
        text = (BUILD / "leadqual" / f"{name}.py").read_text(encoding="utf-8")
        for other in CHECKS_ONLY:
            assert not re.search(rf"(from \.{other} import|from \. import .*\b{other}\b|import leadqual\.{other}|from leadqual\.{other} import|from leadqual import .*\b{other}\b)", text), (name, other)


def test_the_pipeline_declares_what_it_never_reads():
    import yaml
    m = yaml.safe_load((BUILD / "agent.yaml").read_text(encoding="utf-8"))
    assert m["data_never_read"] == ["answer/", "evals/"]


def test_a_run_gives_the_same_result_with_answer_and_evals_moved_away(tmp_path):
    cfg = load_config()
    lines = (BUILD / "inputs" / "leads.jsonl").read_text(encoding="utf-8").splitlines()[:60]
    inputs = tmp_path / "inputs"
    shutil.copytree(BUILD / "inputs", inputs)
    (inputs / "leads.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    before = run_pipeline(cfg, inputs, tmp_path / "w1", leads_path=inputs / "leads.jsonl")
    parked = tmp_path / "parked"
    parked.mkdir()
    moved = []
    try:
        for name in ("answer", "evals"):
            shutil.move(str(BUILD / name), str(parked / name))
            moved.append(name)
        after = run_pipeline(cfg, inputs, tmp_path / "w2", leads_path=inputs / "leads.jsonl")
    finally:
        for name in moved:
            shutil.move(str(parked / name), str(BUILD / name))
    assert (BUILD / "answer" / "lead_truth.csv").is_file() and (BUILD / "evals" / "cases.yaml").is_file()
    assert [d["route"] for d in before.decisions] == [d["route"] for d in after.decisions]
    assert [d["rep_id"] for d in before.decisions] == [d["rep_id"] for d in after.decisions]
    assert len(after.decisions) > 40
