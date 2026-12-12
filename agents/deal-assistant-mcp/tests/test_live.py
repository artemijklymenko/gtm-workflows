"""The live path is wired and switched off. Nothing here calls a model."""
import re
import tempfile
from pathlib import Path

import yaml

from agentkit.live import KEY_VAR, NO_KEY, NOT_REQUESTED, run_live
from agentkit.model import LIVE_KEYS

from dealassist.live_entry import live_entry
from dealassist.session import baseline_client

from helpers import BUILD

TEXT_SUFFIXES = {".py", ".md", ".yaml", ".yml", ".txt", ".json", ".csv", ".jsonl"}


def test_the_live_run_is_switched_off_and_writes_nothing():
    req = yaml.safe_load((BUILD / "live" / "run_request.yaml").read_text())
    assert req["run"] is False and req["date"] == "2026-12-11"
    res = run_live(BUILD, env={KEY_VAR: "x"})
    assert res["ran"] is False and res["reason"] == NOT_REQUESTED
    assert not (BUILD / "live" / "results").exists()


def test_a_requested_run_without_a_key_does_nothing():
    with tempfile.TemporaryDirectory() as t:
        live = Path(t) / "live"
        live.mkdir()
        (live / "run_request.yaml").write_text("run: true\ndate: 2026-12-11\n")
        assert run_live(t, env={})["reason"] == NO_KEY
        assert not (live / "results").exists()


def test_live_config_has_every_key_the_client_needs_and_names_the_entry():
    cfg = yaml.safe_load((BUILD / "live" / "live_config.yaml").read_text())
    assert all(k in cfg for k in LIVE_KEYS)
    assert cfg["entry_module"] == "dealassist.live_entry" and cfg["entry_function"] == "live_entry"
    assert cfg["max_calls"] >= 120 and cfg["max_calls"] <= 400


def test_the_live_call_cap_is_inside_the_budget_declared_in_the_manifest():
    cfg = yaml.safe_load((BUILD / "live" / "live_config.yaml").read_text())
    manifest = yaml.safe_load((BUILD / "agent.yaml").read_text())
    assert cfg["max_calls"] <= manifest["budget"]["max_calls_per_run"]


def test_the_model_id_and_provider_appear_only_in_the_live_files():
    cfg = yaml.safe_load((BUILD / "live" / "live_config.yaml").read_text())
    needles = [re.escape(cfg["model"].split("-")[0] + "-"), re.escape(cfg["provider"])]
    hits = []
    for path in BUILD.rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES and "__pycache__" not in path.parts and path.name != "test_live.py":
            if any(re.search(n, path.read_text(), re.I) for n in needles):
                hits.append(path.relative_to(BUILD).as_posix())
    assert sorted(hits) == ["live/live_config.yaml", "requirements-live.txt"], hits


def test_live_entry_runs_the_same_suite_with_any_client_and_returns_a_scorecard():
    out = live_entry(baseline_client())
    assert out["scorecard"]["total"] == 120 and "checks" in out["scorecard"] and "checks passed" in out["notes"]


def test_the_live_requirements_are_separate_from_the_base_ones():
    base = (BUILD / "requirements.txt").read_text()
    extra = [re.split(r"[<>=!~ ]", l.strip())[0].lower() for l in (BUILD / "requirements-live.txt").read_text().splitlines() if l.strip() and not l.startswith(("-", "#"))]
    assert extra and "mcp==" in base and not [name for name in extra if name in base.lower()]
    assert "-r requirements.txt" in (BUILD / "requirements-live.txt").read_text()
