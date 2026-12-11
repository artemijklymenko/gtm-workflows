"""Puts the build folder and the repository root on sys.path and runs the whole build once for the tests that need it."""
import csv
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parents[1]
for p in (str(HERE), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Runs run.py once into a temporary folder. Returns (folder, summary)."""
    import run as run_module

    root = tmp_path_factory.mktemp("build")
    summary = run_module.main(out_dir=root, quiet=True)
    return root, summary


@pytest.fixture(scope="session")
def committed_inputs():
    return HERE / "inputs"


def make_auditor(tmp_path, snapshot_months=None, client=None, desk_rows=(), register=None, permissions=None, cfg_audit=None, approvals=None):
    """A small Auditor on the real rulebook and real list prices, for one-off scenarios."""
    from agentkit.model import BaselineClient
    from partneraudit.config import customer_accounts, load_config, load_products, load_yaml
    from partneraudit.judge import STEP, baseline_judge, build_system
    from partneraudit.mechanical import Reference
    from partneraudit.monthly import Auditor, Desk

    cfg = load_config()
    if cfg_audit:
        cfg["audit"].update(cfg_audit)
    if approvals:
        cfg["approvals"].update(approvals)
    rb = load_yaml(HERE / "inputs" / "rulebook.yaml", "rulebook.yaml")
    ref = Reference(load_products(), rb, register or {}, permissions or {}, customer_accounts())
    partners = {pid: {"partner_id": pid, "label": f"Partner {pid}, test, Spain", "strategic": "no", "country": "Spain"} for pid in ("P-900", "P-901", "P-902")}
    client = client or BaselineClient({STEP: baseline_judge})
    return Auditor(cfg, rb, ref, partners, client, build_system(rb), Desk(list(desk_rows)), tmp_path / "out")


def page(text, lang="en"):
    return {"lang": lang, "text": text}


def day(s):
    return date.fromisoformat(s)
