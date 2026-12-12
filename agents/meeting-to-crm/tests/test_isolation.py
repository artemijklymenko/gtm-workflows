import ast
import csv
import re
import shutil
import sys
from pathlib import Path

from conftest import HERE, baseline_client
from meetcrm.pipeline import run_pipeline

PKG = HERE / "meetcrm"
PIPELINE_MODULES = ["config", "dates", "extract", "validate", "policy", "matching", "crm", "hygiene", "pipeline", "controls", "names", "reports", "charts"]
KEY_READERS = ["gen_inputs", "gen_text", "gen_lang", "gen_evals", "simreview", "validation", "evals_run", "build", "live_entry"]


def strings_and_imports(path):
    tree = ast.parse(path.read_text())
    docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)}
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]
    imports = []
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            imports.append((n.module or "") + "." + ",".join(a.name for a in n.names))
        elif isinstance(n, ast.Import):
            imports += [a.name for a in n.names]
    return strings, imports


def test_pipeline_modules_never_name_the_answer_key_or_the_evals():
    for mod in PIPELINE_MODULES:
        strings, imports = strings_and_imports(PKG / f"{mod}.py")
        for s in strings:
            assert not re.search(r"answer/|evals/|\"answer\"|\"evals\"|^answer$|^evals$|truth\.json|cases\.yaml|hygiene_plants", s), (mod, s)
        for i in imports:
            assert not re.search(r"simreview|validation|gen_|evals_run|\.build|live_entry", i), (mod, i)


def test_only_the_key_readers_touch_the_key_folders():
    touching = []
    for f in sorted(PKG.glob("*.py")):
        strings, _ = strings_and_imports(f)
        if any(re.fullmatch(r"answer|evals", s) or re.search(r"answer/|evals/|truth\.json|cases\.yaml|hygiene_plants", s) for s in strings):
            touching.append(f.stem)
    assert set(touching) <= set(KEY_READERS), touching


def test_run_py_never_names_the_answer_key_or_the_evals():
    text = (HERE / "run.py").read_text()
    code = "\n".join(line for line in text.splitlines() if not line.strip().startswith(('"""', "#")))
    assert "answer" not in code.split('"""')[-1] and "evals" not in code.split('"""')[-1]


def test_pipeline_runs_with_the_answer_key_and_evals_folders_absent(cfg, tmp_path):
    build = tmp_path / "build"
    build.mkdir()
    shutil.copytree(HERE / "inputs", build / "inputs")
    assert not (build / "answer").exists() and not (build / "evals").exists()
    import copy
    small = copy.deepcopy(cfg)
    small["budget"]["max_calls_per_run"] = 20
    run = run_pipeline(small, build / "inputs", build / "out", baseline_client(), None)
    assert run.counts["model_calls"] == 20 and len(run.crm.history) > 0


def test_no_wall_clock_anywhere_in_the_package():
    for f in PKG.glob("*.py"):
        text = f.read_text()
        assert not re.search(r"datetime\.now|date\.today|time\.time\(|utcnow|time\.sleep|\bnow\(\)", text.replace("self.clock.now()", "").replace("clock.now()", "")), f.name


def test_no_network_or_provider_import_outside_the_live_path():
    for f in PKG.glob("*.py"):
        _, imports = strings_and_imports(f)
        assert not any(re.match(r"(requests|urllib|http|socket)", i) for i in imports), f.name
        third_party = {i.split(".")[0] for i in imports if not i.startswith(".") and i.split(".")[0] not in sys.stdlib_module_names}
        assert third_party <= {"agentkit", "yaml", "matplotlib", "meetcrm"} | {p.stem for p in PKG.glob("*.py")}, (f.name, third_party)


def test_python_312_syntax_only():
    for f in list(PKG.glob("*.py")) + [HERE / "run.py"]:
        ast.parse(f.read_text(), feature_version=(3, 12))


def test_importing_and_running_the_pipeline_loads_no_key_reader_and_opens_no_key_file(tmp_path):
    """The check by import graph and by file opens, in a fresh process, so shared helpers are covered too."""
    import subprocess
    code = f"""
import sys
sys.path[:0] = [{str(HERE)!r}, {str(HERE.parent.parent)!r}]
opened = []
sys.addaudithook(lambda e, a: opened.append(str(a[0])) if e == "open" else None)
from agentkit.model import BaselineClient
from meetcrm.config import load_config
from meetcrm.extract import baseline_extract
from meetcrm.pipeline import run_pipeline
import pathlib
cfg = load_config()
cfg["budget"]["max_calls_per_run"] = 6
run_pipeline(cfg, pathlib.Path({str(HERE / "inputs")!r}), pathlib.Path({str(tmp_path / "o")!r}), BaselineClient({{"extract_update": baseline_extract}}), None)
loaded = sorted(m for m in sys.modules if m.startswith("meetcrm."))
bad_mod = [m for m in loaded if any(k in m for k in ("simreview", "validation", "gen_", "evals_run", "build", "live_entry"))]
bad_open = [o for o in opened if any(k in o for k in ("answer", "evals", "truth.json", "cases.yaml", "hygiene_plants"))]
print(bad_mod, bad_open)
"""
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-500:]
    assert out.stdout.strip().splitlines()[-1] == "[] []", out.stdout
