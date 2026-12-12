import shutil
from pathlib import Path

import yaml
from agentkit.evals import scorecard
from agentkit.live import KEY_VAR, NO_KEY, NOT_REQUESTED, run_live
from agentkit.manifest import load_manifest
from orgmap.common import BUILD, load_config
from orgmap.evalrun import evaluate, pass_bar
from orgmap.reports import write_evals_report
from stubs import FAKE_KEY, StubSDK, baseline, reply

import json

CLASSIFY_REPLY = json.dumps({"function": "operations", "seniority": "manager", "role": "problem_owner", "confidence": 0.9, "reason": "x", "quote": "Manager"})


def live_build(tmp_path, run=True, cap=None):
    b = tmp_path / "agents" / "outbound-org-maps"
    shutil.copytree(BUILD / "live", b / "live", ignore=shutil.ignore_patterns("results"))
    (b / "live" / "run_request.yaml").write_text(yaml.safe_dump({"run": run, "date": "2026-12-11"}))
    if cap:
        cfg = yaml.safe_load((b / "live" / "live_config.yaml").read_text())
        cfg["max_calls"] = cap
        (b / "live" / "live_config.yaml").write_text(yaml.safe_dump(cfg))
    return b


def test_manifest_loads_and_is_honest():
    m = load_manifest(BUILD / "agent.yaml")
    assert m["status"] == "shadow" and m["risk_tier"] == "medium" and "answer/" in m["data_never_read"] and "evals/" in m["data_never_read"]
    writes = {t["name"]: t["approval"] for t in m["tools"] if t["kind"] == "write"}
    assert writes == {"write_account_note": "auto-logged", "create_plan_task": "auto-logged", "release_outreach_draft": "required"}
    assert {s["step"] for s in m["model_steps"]} == {"classify_title", "draft_outreach"}


def test_manifest_budget_matches_config():
    assert load_manifest(BUILD / "agent.yaml")["budget"] == load_config()["budget"]


def test_declared_pass_bar_has_the_three_commitments():
    bar = pass_bar()
    assert bar["by_step"]["classify_title"] >= 0.85 and bar["by_tag"]["never_budget"] == 1.0
    m = yaml.safe_load((BUILD / "agent.yaml").read_text())
    assert any("budget owner" in x for x in m["evals"]["never_acceptable"])


def test_live_is_off_by_default_and_writes_nothing(tmp_path):
    assert yaml.safe_load((BUILD / "live" / "run_request.yaml").read_text())["run"] is False
    assert not (BUILD / "live" / "results").exists()
    b = live_build(tmp_path, run=False)
    assert run_live(b, env={KEY_VAR: FAKE_KEY})["reason"] == NOT_REQUESTED
    b2 = live_build(tmp_path / "x", run=True)
    assert run_live(b2, env={})["reason"] == NO_KEY
    assert not (b / "live" / "results").exists() and not (b2 / "live" / "results").exists()


def test_live_entry_runs_through_the_kit_with_a_stub_client(tmp_path):
    b = live_build(tmp_path)
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=StubSDK([reply(CLASSIFY_REPLY)]))
    assert out["ran"] and out["reason"] == "completed" and out["summary"]["calls"] <= 260
    assert (b / "live" / "results" / "scorecard.json").is_file()
    sc = json.loads((b / "live" / "results" / "scorecard.json").read_text())
    assert sc["extra"]["classify_cases"] == 180 and FAKE_KEY not in (b / "live" / "results" / "recording.jsonl").read_text()


def test_live_run_stops_at_the_call_cap(tmp_path):
    b = live_build(tmp_path, cap=30)
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=StubSDK([reply(CLASSIFY_REPLY)]))
    assert out["reason"] == "call_cap_reached" and out["summary"]["calls"] == 30


def test_model_id_lives_only_in_the_live_config():
    model = yaml.safe_load((BUILD / "live" / "live_config.yaml").read_text())["model"]
    hits = [p.relative_to(BUILD) for p in BUILD.rglob("*") if p.is_file() and "__pycache__" not in p.parts and "tests" not in p.parts and p.suffix in (".py", ".yaml", ".md", ".txt", ".csv")
            and model in p.read_text()]
    assert hits == [Path("live/live_config.yaml")]


def test_evals_report_shows_the_live_scorecard_next_to_the_baseline_when_one_exists(tmp_path):
    (tmp_path / "reports").mkdir()
    base = evaluate(baseline())
    live = dict(base, verdict="pass", pass_rate=0.95)
    write_evals_report(tmp_path, base, load_config(), None)
    assert "No live run has been recorded" in (tmp_path / "reports" / "EVALS.md").read_text()
    write_evals_report(tmp_path, base, load_config(), live)
    assert "Recorded live scorecard" in (tmp_path / "reports" / "EVALS.md").read_text() and "No live run has been recorded" not in (tmp_path / "reports" / "EVALS.md").read_text()


def test_the_run_with_a_stub_live_back_end_uses_the_same_door():
    from agentkit.model import LiveClient
    sdk = StubSDK([reply(CLASSIFY_REPLY)])
    from stubs import live_cfg
    client = LiveClient(live_cfg(max_calls=400, max_output_tokens_per_run=100000), FAKE_KEY, client=sdk)
    card = evaluate(client)
    assert card["extra"]["classify_cases"] == 180 and sdk.requests
