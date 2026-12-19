import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

GOOD = {
    "name": "demo-build",
    "title": "Demo build",
    "group": "workflows",
    "theme": "Planning and pay",
    "question": "What does it answer?",
    "summary": "Does one thing on the synthetic data.",
    "headline_result": "It found 12 things.",
    "teams": "[Sales, Finance]",
    "systems": "[CRM]",
    "run": "python workflows/demo-build/run.py",
    "test": "python -m pytest workflows/demo-build -q",
}


def build_yaml(**overrides):
    values = {**GOOD, **overrides}
    lines = []
    for key, value in values.items():
        if value is None:
            continue
        text = str(value)
        quoted = text if text.startswith(("[", "{")) or key == "ci" else '"' + text.replace('"', '\\"') + '"'
        lines.append(f"{key}: {quoted}")
    return "\n".join(lines) + "\n"


def make_build(root: Path, name="demo-build", group="workflows", extra_yaml="", files=True, **overrides):
    """Create a complete build folder in a fake repo and return it."""
    meta = {"name": name, "group": group, "run": f"python {group}/{name}/run.py", "test": f"python -m pytest {group}/{name} -q"}
    meta.update(overrides)
    folder = root / group / name
    (folder / "tests").mkdir(parents=True, exist_ok=True)
    (folder / "build.yaml").write_text(build_yaml(**meta) + extra_yaml, encoding="utf-8")
    if files:
        (folder / "run.py").write_text("print('ok')\n", encoding="utf-8")
        (folder / "tests" / "test_x.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
        (folder / "README.md").write_text("# Demo\n", encoding="utf-8")
        (folder / "DESIGN.md").write_text("# Design\n", encoding="utf-8")
        (folder / "notes").mkdir(exist_ok=True)
        (folder / "notes" / "CHANGELOG.md").write_text("# Log\n\n- 2026-12-11 first line with 12 things.\n", encoding="utf-8")
    return folder


@pytest.fixture
def repo(tmp_path):
    """A fake repo root: shared data marker and a root README with the catalogue markers."""
    (tmp_path / "data" / "out").mkdir(parents=True)
    (tmp_path / "data" / "out" / "accounts.csv").write_text("account_id\nA1\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text(textwrap.dedent("""\
        # Repo

        <!-- catalogue:start -->

        <!-- catalogue:end -->

        Footer line.
        """), encoding="utf-8")
    return tmp_path
