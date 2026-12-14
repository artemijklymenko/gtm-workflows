"""Headline numbers are pinned, and the text reports follow the house rules and regenerate identically."""
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from routing import backtest
from routing.common import REPO_ROOT

HERE = Path(__file__).resolve().parent.parent


def test_headline_counts_are_pinned(full_run):
    st = full_run["result"]["stages"]
    assert st["total_in"] == 9657
    got = {r["stage"]: (r["in"], r["out"]) for r in st["rows"]}
    assert got == {"intake": (9657, 9453), "matching": (9453, 8466), "dedupe": (8466, 7469), "suppression": (7469, 2101),
                   "scoring": (2101, 1256), "routing": (1256, 1256)}
    assert (st["instant"], st["digest"]) == (1246, 10)


def test_the_backtest_numbers_are_pinned(cfg, full_run):
    bt = backtest.run_backtest(full_run["result"], full_run["ctx"], cfg)
    a = bt["alerts"]
    assert (a["all"]["units"], a["all"]["hits"]) == (997, 427)
    assert (a["new_hire"]["units"], a["new_hire"]["hits"]) == (199, 131)
    assert (a["web_visit"]["units"], a["web_visit"]["hits"]) == (599, 204)
    # the planted strong effects are seen and the noise types are not
    assert a["new_hire"]["p_value"] < 0.01 and a["job_advert"]["p_value"] < 0.01
    assert a["web_visit"]["p_value"] > 0.05 and a["company_news"]["p_value"] > 0.05


MD = sorted(HERE.glob("*.md")) + sorted((HERE / "notes").glob("*.md")) + sorted((HERE / "reports").glob("*.md"))


@pytest.mark.parametrize("path", MD, ids=lambda p: p.name)
def test_markdown_has_no_em_dash_and_no_first_person(path):
    text = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)
    assert "—" not in text
    for word in re.findall(r"\b(I|we|We|my|My|our|Our|me)\b", text):
        pytest.fail(f"{path.name} has first person: {word}")


def test_every_chart_is_referenced_and_every_reference_exists():
    reports = "\n".join(p.read_text(encoding="utf-8") for p in (HERE / "reports").glob("*.md"))
    charts = {p.name for p in (HERE / "reports" / "charts").glob("*.png")}
    refs = set(re.findall(r"charts/([a-z_]+\.png)", reports))
    assert charts == refs and len(charts) == 4


def _hashes(root=HERE):
    paths = [p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts and p.suffix != ".png"]
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def test_run_py_regenerates_every_text_file_identically(tmp_path):
    """run.py runs on a copy of the build and the shared data in a temporary folder, so the tracked charts are not rewritten."""
    ignore = shutil.ignore_patterns("__pycache__", ".pytest_cache")
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data", ignore=ignore)
    copy = tmp_path / HERE.relative_to(REPO_ROOT)
    shutil.copytree(HERE, copy, ignore=ignore)
    subprocess.run([sys.executable, str(copy / "run.py")], check=True, capture_output=True)
    assert _hashes(HERE) == _hashes(copy)
    assert len(list((copy / "reports" / "charts").glob("*.png"))) == 4
