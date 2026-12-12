import json
import sys
from pathlib import Path

import yaml

from agentkit.live import KEY_VAR, NOT_REQUESTED, run_live
from agentkit.model import LiveClient

from knowassist.config import BUILD
from knowassist.live_entry import live_entry

AGENTKIT_TESTS = Path(__file__).resolve().parents[3] / "agentkit" / "tests"
sys.path.insert(0, str(AGENTKIT_TESTS))
from stubs import FAKE_KEY, StubSDK, live_cfg, reply   # noqa: E402

sys.path.remove(str(AGENTKIT_TESTS))

ANSWER = {"status": "answered", "applies_to": "all tiers", "sentences": [
    {"text": "Business seats cost 24.00 EUR per seat per month.", "cite": "pricing-packaging#platform-tiers",
     "quote": "Business | 24.00"}]}


def test_the_live_files_are_wired_and_switched_off():
    req = yaml.safe_load((BUILD / "live" / "run_request.yaml").read_text())
    cfg = yaml.safe_load((BUILD / "live" / "live_config.yaml").read_text())
    assert req["run"] is False and str(req["date"]) == "2026-12-11"
    assert cfg["entry_module"] == "knowassist.live_entry" and cfg["entry_function"] == "live_entry"
    assert cfg["max_calls"] >= 92 and cfg["model"] and cfg["timeout_seconds"] > 0
    live_lines = [ln for ln in (BUILD / "requirements-live.txt").read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    base_lines = [ln for ln in (BUILD / "requirements.txt").read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    assert live_lines[0] == "-r requirements.txt" and len(live_lines) == 2 and live_lines[1] not in base_lines


def test_the_live_run_does_nothing_while_the_request_says_false(tmp_path):
    sdk = StubSDK([reply("{}")])
    out = run_live(BUILD, env={KEY_VAR: FAKE_KEY}, sdk=sdk)
    assert out == {"ran": False, "reason": NOT_REQUESTED} and sdk.requests == []
    assert not (BUILD / "live" / "results").exists()


def test_the_entry_scores_a_stub_client_through_the_same_cases():
    """A stub that returns one fixed, invalid-for-most answer: the run completes, every case is scored, nothing crashes."""
    sdk = StubSDK([reply(json.dumps(ANSWER), 20, 10)])
    client = LiveClient(live_cfg(max_calls=400, max_output_tokens_per_run=100000), FAKE_KEY, client=sdk)
    out = live_entry(client)
    card = out["scorecard"]
    assert card["total"] == 92 and set(card["by_step"]) == {"answer", "write_note"}
    assert card["verdict"] in ("met", "not met") or isinstance(card["verdict"], str)
    assert out["notes"].startswith("Live model run on 92 cases")
    assert len(sdk.requests) >= 80 and all(r["model"] == "test-model" for r in sdk.requests)


def test_a_failing_stub_is_scored_as_failures_not_as_crashes():
    sdk = StubSDK([reply("not json at all")])
    client = LiveClient(live_cfg(max_calls=400, max_output_tokens_per_run=100000, transient_retries=0), FAKE_KEY, client=sdk)
    card = live_entry(client)["scorecard"]
    assert card["total"] == 92 and card["passed"] < 92
