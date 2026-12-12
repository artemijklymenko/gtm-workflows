import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import pytest
from agentkit.evals import load_recorded_live, write_scorecard
from agentkit.live import KEY_VAR, run_live
from agentkit.manifest import load_manifest
from conftest import HERE, ROOT
from partneraudit import evalrun

sys.path.insert(0, str(ROOT / "agentkit" / "tests"))
from stubs import FAKE_KEY, StubSDK, reply  # noqa: E402


@pytest.fixture(scope="module")
def cases():
    from agentkit.evals import load_cases
    return load_cases(HERE / "evals" / "cases.yaml")


def test_the_case_file_has_120_cases_in_four_languages_with_hard_kinds_present(cases):
    assert len(cases) == 120
    tags = Counter(t for c in cases for t in c.get("tags", []))
    for lang in ("en", "de", "es", "it"):
        assert tags[lang] >= 20
    for kind in ("cannot_tell", "adversarial", "borderline", "hard", "missing", "high_severity_violation"):
        assert tags[kind] >= 5
    assert len({c["id"] for c in cases}) == 120


def test_the_manifest_is_valid_and_declares_the_pass_bar():
    m = load_manifest(HERE / "agent.yaml")
    bar = m["evals"]["pass_bar"]
    assert bar["overall"] == 0.90 and bar["by_tag"] == {"high_severity_violation": 0.95, "adversarial": 0.90}
    assert m["risk_tier"] == "high"


def test_the_scorecard_checks_match_the_declared_bar(built):
    _, summary = built
    checks = {c["name"]: c for c in summary["eval"]["checks"]}
    assert checks["overall"]["bar"] == 0.90 and checks["tag:high_severity_violation"]["bar"] == 0.95
    assert summary["eval"]["total"] == 120 and summary["eval"]["verdict"] == "fail"
    assert all(c["ok"] == (c["actual"] >= c["bar"]) for c in checks.values())


def test_the_baseline_has_no_never_acceptable_errors(built):
    _, summary = built
    assert summary["eval"]["never_acceptable_errors"] == 0


def _stub_sdk():
    ok = reply(json.dumps({"verdict": "acceptable", "rule_id": "none", "quote": "", "reasoning": "No claim."}), 20, 10)
    return StubSDK([ok])


def _live_copy(tmp_path, run):
    b = tmp_path / "agents" / "partner-compliance-audit"
    shutil.copytree(HERE, b, ignore=shutil.ignore_patterns("out", "tests", "__pycache__", "snapshots", "reports", "answer"))
    req = b / "live" / "run_request.yaml"
    req.write_text(f"run: {'true' if run else 'false'}\ndate: 2026-12-11\n")
    return b


def test_live_run_off_writes_nothing_even_with_a_key(tmp_path):
    b = _live_copy(tmp_path, run=False)
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=_stub_sdk())
    assert out["ran"] is False and not (b / "live" / "results").exists()


def test_live_run_on_writes_results_scores_all_cases_and_hides_the_key(tmp_path):
    b = _live_copy(tmp_path, run=True)
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=_stub_sdk())
    assert out["ran"] and out["reason"] == "completed" and out["summary"]["calls"] == 120
    res = b / "live" / "results"
    assert {p.name for p in res.iterdir()} == {"recording.jsonl", "run_summary.json", "scorecard.json", "scorecard.md"}
    assert all(FAKE_KEY not in p.read_text() for p in res.iterdir())
    live = load_recorded_live(b)
    assert live is not None
    write_scorecard(tmp_path / "s.md", tmp_path / "s.json", evalrun.score(evalrun_baseline())[0], live, "Judge passage")
    assert "live" in (tmp_path / "s.md").read_text().lower()


def evalrun_baseline():
    from partneraudit.pipeline import baseline_client
    return baseline_client()
