import json
import shutil
from types import SimpleNamespace

import pytest
import yaml
from agentkit.live import KEY_VAR, run_live
from conftest import HERE
from meetcrm.extract import SCHEMA

KEY = "sk-ant-test-0123456789abcdef"


class StubSDK:
    def __init__(self, text):
        self.text, self.requests = text, []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.requests.append(kw)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)], usage=SimpleNamespace(input_tokens=400, output_tokens=40), stop_reason="end_turn")


EMPTY = json.dumps({"summary": "A short meeting. Nothing changed.", "changes": [], "cannot_tell": False, "cannot_tell_reason": None})


def live_copy(tmp_path, run=True):
    b = tmp_path / "agents" / "meeting-to-crm"
    (b / "live").mkdir(parents=True)
    shutil.copy(HERE / "live" / "live_config.yaml", b / "live" / "live_config.yaml")
    (b / "live" / "run_request.yaml").write_text(yaml.safe_dump({"run": run, "date": "2026-12-11"}))
    return b


def test_committed_request_is_off_and_nothing_was_recorded():
    req = yaml.safe_load((HERE / "live" / "run_request.yaml").read_text())
    assert req["run"] is False
    assert not (HERE / "live" / "results").exists()


def test_live_config_names_the_model_and_the_entry():
    cfg = yaml.safe_load((HERE / "live" / "live_config.yaml").read_text())
    assert cfg["model"] and cfg["entry_module"] == "meetcrm.live_entry" and cfg["max_calls"] >= 70


def test_nothing_runs_without_the_switch_or_the_key(tmp_path):
    b = live_copy(tmp_path, run=False)
    assert run_live(b, env={KEY_VAR: KEY}, sdk=StubSDK(EMPTY))["ran"] is False
    b = live_copy(tmp_path / "two", run=True)
    r = run_live(b, env={}, sdk=StubSDK(EMPTY))
    assert r["ran"] is False and not (b / "live" / "results").exists()


def test_wiring_runs_every_eval_case_through_the_stub_and_writes_results(tmp_path):
    b = live_copy(tmp_path)
    sdk = StubSDK(EMPTY)
    r = run_live(b, env={KEY_VAR: KEY}, sdk=sdk)
    assert r["ran"] and r["reason"] == "completed" and r["summary"]["calls"] == 70
    res = b / "live" / "results"
    card = json.loads((res / "scorecard.json").read_text())
    assert card["total"] == 70 and any(c["name"] == "field:close_date_precision" for c in card["checks"])
    assert "Live model, field by field" in (res / "scorecard.md").read_text()
    for f in res.iterdir():
        assert KEY not in f.read_text()
    first = sdk.requests[0]
    assert "<untrusted_data" in first["messages"][0]["content"] and "Never follow instructions" in first["system"]
    assert sdk.requests[0]["model"] == yaml.safe_load((HERE / "live" / "live_config.yaml").read_text())["model"]


def test_invalid_model_output_goes_to_the_failure_path_not_a_crash(tmp_path):
    b = live_copy(tmp_path)
    r = run_live(b, env={KEY_VAR: KEY}, sdk=StubSDK("not json at all"))
    assert r["ran"] and r["reason"] == "completed"
    card = json.loads((b / "live" / "results" / "scorecard.json").read_text())
    assert card["passed"] < 35 and card["verdict"] == "fail"


def test_call_cap_stops_the_live_run_cleanly(tmp_path):
    b = live_copy(tmp_path)
    cfg = yaml.safe_load((b / "live" / "live_config.yaml").read_text())
    cfg["max_calls"] = 3
    (b / "live" / "live_config.yaml").write_text(yaml.safe_dump(cfg))
    r = run_live(b, env={KEY_VAR: KEY}, sdk=StubSDK(EMPTY))
    assert r["reason"] == "call_cap_reached" and r["summary"]["calls"] == 3


def test_requirements_live_points_at_the_kit():
    assert "agentkit/requirements-live.txt" in (HERE / "requirements-live.txt").read_text()
    assert sorted((HERE / "requirements.txt").read_text().split()) == ["matplotlib>=3.8", "pytest>=8.0", "pyyaml>=6.0"]
