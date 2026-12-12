"""Missing, empty and malformed evidence ends in a reported gap, never a traceback."""
import json

from agentreg import evidence, registry
from conftest import make_agent, scorecard_dict


def collect(repo, policy, name="fixture-agent"):
    return evidence.collect(repo / "agents" / name, policy)


def test_an_agent_with_only_a_manifest_is_collected(repo, policy):
    d = make_agent(repo, with_run=False, scorecard=None)
    for sub in ("prompts", "fixpkg", "reports"):
        if (d / sub).exists():
            import shutil
            shutil.rmtree(d / sub)
    ev = collect(repo, policy)
    assert ev["scorecard"]["baseline"] is None and ev["audit_logs"] == [] and ev["queue"] == []
    assert ev["live"]["config_present"] is False and ev["live"]["model_configured"] is False


def test_an_agent_without_a_manifest_is_listed_and_named_after_its_folder(repo, policy):
    d = make_agent(repo, name="no-manifest")
    (d / "agent.yaml").unlink()
    assert [f.name for f in evidence.agent_folders(repo)] == ["no-manifest"]
    ev = collect(repo, policy, "no-manifest")
    assert ev["name"] == "no-manifest" and ev["manifest"] is None and ev["problems"]


def test_a_build_with_ai_step_false_is_not_an_agent(repo):
    d = repo / "agents" / "governance"
    d.mkdir(parents=True)
    (d / "build.yaml").write_text("name: governance\ngroup: agents\nai_step: false\n")
    assert evidence.agent_folders(repo) == []


def test_an_unreadable_scorecard_is_treated_as_missing(repo, policy):
    d = make_agent(repo)
    (d / "reports" / "scorecard.json").write_text("{not json")
    assert collect(repo, policy)["scorecard"]["baseline"] is None


def test_a_scorecard_json_without_checks_is_treated_as_missing(repo, policy):
    d = make_agent(repo)
    (d / "reports" / "scorecard.json").write_text(json.dumps({"baseline": {"verdict": "pass"}}))
    assert collect(repo, policy)["scorecard"]["baseline"] is None


def test_a_markdown_scorecard_is_read_when_no_json_exists(repo, policy):
    d = make_agent(repo, scorecard=None)
    (d / "reports").mkdir()
    (d / "reports" / "scorecard.md").write_text(
        "# Scorecard: baseline\n\nVerdict against the declared bar: **fail**. 6 of 10 cases passed (60.0%).\n\n"
        "| Check | Bar | Result | Met |\n| --- | --- | --- | --- |\n| overall | 80.0% | 60.0% | no |\n| step:classify | 80.0% | 60.0% | no |\n\n"
        "| Step | Cases | Passed | Rate |\n| --- | --- | --- | --- |\n| classify | 10 | 6 | 60.0% |\n")
    sc = collect(repo, policy)["scorecard"]
    assert sc["kind"] == "markdown" and sc["baseline"]["verdict"] == "fail" and sc["baseline"]["pass_rate"] == 0.6
    assert sc["baseline"]["checks"][0] == {"name": "overall", "bar": 0.8, "actual": 0.6, "ok": False}
    assert sc["baseline"]["by_step"]["classify"]["pass_rate"] == 0.6


def test_a_markdown_scorecard_in_another_shape_is_treated_as_missing(repo, policy):
    d = make_agent(repo, scorecard=None)
    (d / "reports").mkdir()
    (d / "reports" / "scorecard.md").write_text("# Nothing useful here\n")
    assert collect(repo, policy)["scorecard"]["baseline"] is None


def test_a_log_with_a_line_that_is_not_json_is_reported_unverified(repo, policy):
    d = make_agent(repo)
    with open(d / "out" / "audit.jsonl", "a") as f:
        f.write("garbage\n")
    log = collect(repo, policy)["audit_logs"][0]
    assert log["ok"] is False and "not JSON" in log["reason"]


def test_a_log_without_a_hash_chain_is_not_verified_and_not_a_failure(repo, policy):
    d = make_agent(repo)
    (d / "out" / "audit.jsonl").write_text(json.dumps({"event": "proposed", "subject": "P-1"}) + "\n")
    log = collect(repo, policy)["audit_logs"][0]
    assert log["chained"] is False and log["ok"] is True


def test_a_queue_file_with_missing_keys_is_counted_as_unreadable(repo, policy):
    d = make_agent(repo)
    (d / "out" / "queue" / "P-0002.json").write_text(json.dumps({"id": "P-0002"}))
    (d / "out" / "queue" / "P-0003.json").write_text("{")
    ev = collect(repo, policy)
    assert len(ev["queue"]) == 1 and ev["queue_unreadable"] == 2


def test_proposals_in_a_json_lines_file_are_read(repo, policy):
    d = make_agent(repo, with_run=False)
    (d / "out").mkdir()
    rows = [{"id": "P-1", "status": "executed", "action": "a", "decided_by": "x", "edits": [1]}, {"id": "P-2", "status": "pending", "action": "a"}]
    (d / "out" / "proposals.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    q = collect(repo, policy)["queue"]
    assert [p["edited"] for p in q] == [True, False]


def test_audit_logs_in_nested_folders_are_all_found(repo, policy):
    from conftest import write_audit
    d = make_agent(repo, with_run=False)
    write_audit(d / "out" / "audit" / "2026-01.jsonl", [("proposed", "P-1")])
    write_audit(d / "out" / "demo" / "audit.jsonl", [("proposed", "P-1")])
    assert [x["path"] for x in collect(repo, policy)["audit_logs"]] == ["out/audit/2026-01.jsonl", "out/demo/audit.jsonl"]


def test_the_model_call_count_is_read_from_a_run_summary(repo, policy):
    d = make_agent(repo)
    (d / "out" / "run_summary.json").write_text(json.dumps({"summary": {"model_calls": 12}}))
    ev = collect(repo, policy)
    assert ev["model_calls"] == 12 and ev["model_calls_source"] == "out/run_summary.json"


def test_the_last_run_date_comes_from_config_then_live_config(repo, policy):
    d = make_agent(repo)
    assert collect(repo, policy)["last_run"] == "2026-11-30"
    (d / "config.yaml").unlink()
    (d / "live").mkdir()
    (d / "live" / "live_config.yaml").write_text("model: m\nfacts_as_of: '2026-10-01'\n")
    ev = collect(repo, policy)
    assert ev["last_run"] == "2026-10-01" and "live_config" in ev["last_run_source"]


def test_only_whether_a_model_is_configured_is_kept(repo, policy):
    d = make_agent(repo)
    (d / "live").mkdir()
    (d / "live" / "live_config.yaml").write_text("model: secret-model-id\nmax_calls: 5\n")
    ev = collect(repo, policy)
    assert ev["live"]["model_configured"] is True
    assert "secret-model-id" not in json.dumps(ev["live"])


def test_the_registry_reports_gaps_as_missing_evidence_without_crashing(repo, policy):
    make_agent(repo, with_run=False, scorecard=None)
    make_agent(repo, name="second", live_scorecard=scorecard_dict())
    reg, _, _ = registry.build(repo, policy)
    first = next(a for a in reg["agents"] if a["name"] == "fixture-agent")
    assert {"baseline scorecard", "audit log", "approval queue"} <= set(first["missing_evidence"])
    second = next(a for a in reg["agents"] if a["name"] == "second")
    assert "live scorecard" not in second["missing_evidence"]
