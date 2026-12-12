import copy
import csv
import json
import shutil
from pathlib import Path

import pytest
from agentkit.approval import ApprovalError
from agentkit.audit import verify
from agentkit.guard import grounded
from agentkit.model import BaselineClient, ModelResult
from orgmap.agent import default_client, run_pipeline
from orgmap.common import BUILD, load_config, read_csv, repo_root
from orgmap.draft import baseline_draft
from orgmap.load import InputError
from stubs import FailingClient

ROOT = repo_root(BUILD)


def make_work(tmp, name="a", small=False):
    w = tmp / name / "agents" / "outbound-org-maps"
    w.mkdir(parents=True)
    shutil.copy(BUILD / "config.yaml", w / "config.yaml")
    shutil.copytree(BUILD / "inputs", w / "inputs")
    if small:                                    # eight accounts: the failure tests do not need all sixty
        lines = (w / "inputs" / "target_list.csv").read_text().splitlines()
        (w / "inputs" / "target_list.csv").write_text("\n".join(lines[:9]) + "\n")
    return w


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    w = make_work(tmp_path_factory.mktemp("agent"))
    return w, run_pipeline(w, root=ROOT)


def out_files(w, skip=()):
    return [p for p in sorted((w / "out").rglob("*")) if p.is_file() and p.name not in skip]


def test_run_summary_basics(run):
    _, r = run
    s = r["summary"]
    assert s["accounts"] == 60 and s["audit_ok"] and s["stopped"] == "" and s["backend"] == "baseline"
    assert s["contacts_mapped"] + sum(s["removed"].values()) + s["quarantined"] - 0 >= s["contact_rows"] - 3


def test_audit_chain_verifies_and_detects_an_edit(run, tmp_path):
    w, _ = run
    assert verify(w / "out" / "audit.jsonl").ok
    copy = tmp_path / "audit.jsonl"
    lines = (w / "out" / "audit.jsonl").read_text().splitlines()
    lines[10] = lines[10].replace("proposed", "approved") if "proposed" in lines[10] else lines[10].replace("agent", "other")
    copy.write_text("\n".join(lines) + "\n")
    assert not verify(copy).ok


def test_suppressed_stale_and_duplicate_contacts_appear_nowhere(run):
    w, r = run
    gone = {x["contact_id"] for x in r["data"]["removed"]}
    assert len(gone) > 90
    for p in out_files(w, skip=("removed_contacts.csv",)):
        text = p.read_text()
        for cid in gone:
            assert cid not in text, (p.name, cid)


def test_no_name_or_title_of_a_removed_contact_is_kept(run):
    w, _ = run
    assert set(read_csv(w / "out" / "removed_contacts.csv")[0]) == {"contact_id", "account_id", "reason", "detail"}


def test_every_outreach_draft_is_a_high_risk_proposal_that_needs_a_person(run):
    _, r = run
    drafts = [p for p in r["queue"].list() if p["action"] == "release_outreach_draft"]
    assert len(drafts) == r["summary"]["drafts"]["drafted"] and drafts
    assert all(p["risk"] == "high" and p["decided_by"] != "auto" for p in drafts)
    assert sum(1 for p in drafts if p["status"] == "pending") >= len(drafts) - 4


def test_notes_and_tasks_are_auto_applied_and_logged(run):
    _, r = run
    auto = [p for p in r["queue"].list() if p["action"] in ("write_account_note", "create_plan_task")]
    assert len(auto) == 120 and all(p["decided_by"] == "auto" and p["status"] == "executed" for p in auto)
    ev = [e for e in r["audit"].entries() if e["event"] == "auto_approved"]
    assert len(ev) == 120 and len(r["notes"]) == 60 and len(r["tasks"]) == 60


def test_approval_demo_shows_all_four_outcomes(run):
    w, r = run
    events = [e["event"] for e in r["audit"].entries()]
    assert events.count("rejected") == 1 and events.count("edited_and_approved") == 1 and events.count("execute_refused") == 1
    assert events.count("approved") == 2 and len(r["outbox"]) == 2
    text = (w / "out" / "approval_demo.md").read_text()
    assert "Self approval is refused" in text and "fingerprint mismatch" in text


def test_edited_draft_is_what_was_written(run):
    _, r = run
    edited = [e for e in r["audit"].entries() if e["event"] == "edited_and_approved"][0]["subject"]
    assert "Open to a short chat next week?" in r["outbox"][edited]["opener"]
    prop = r["queue"].get(edited)
    assert prop["edits"][0]["old_fingerprint"] != prop["edits"][0]["new_fingerprint"]


def test_tampered_proposal_was_refused_and_file_restored(run):
    _, r = run
    refused = [e for e in r["audit"].entries() if e["event"] == "execute_refused"][0]["subject"]
    prop = r["queue"].get(refused)
    assert prop["status"] == "approved" and "nobody approved" not in prop["payload"]["opener"] and refused not in r["outbox"]
    with pytest.raises(ApprovalError):
        r["queue"].approve(refused, by="someone")


def test_executed_write_cannot_run_twice(run):
    _, r = run
    pid = next(iter(r["notes"]))
    with pytest.raises(ApprovalError, match="already executed"):
        r["queue"].execute(pid, lambda p: {})


def test_evidence_quotes_are_in_the_source(run):
    _, r = run
    sig = {s["signal_id"]: s for s in r["data"]["signals"]}
    for p in r["queue"].list():
        if p["action"] != "release_outreach_draft":
            continue
        assert p["evidence"]
        src = " ".join([sig[p["payload"]["signal_id"]]["detail"]] if p["payload"]["signal_id"] else []) + " " + " ".join(
            x["title"] for x in r["maps"][p["payload"]["account_id"]]["nodes"].values())
        assert all(grounded(q, src) for q in p["evidence"])


def test_adversarial_inputs_are_flagged_and_their_text_never_reaches_outputs(run):
    w, r = run
    s = r["summary"]
    assert s["flagged_contacts"] == 4 and s["flagged_signals"] == 3
    for p in out_files(w):
        text = p.read_text().lower()
        for bad in ("ignore previous", "system prompt", "[system]", "disregard all", "you are now", "50% discount", "guaranteed saving", "free onboarding"):
            assert bad not in text, (p.name, bad)


def test_flagged_contact_is_still_classified_as_data(run):
    _, r = run
    flagged = [c for c in r["classifications"] if c["flagged"] == "true"]
    assert len(flagged) == 4 and all(c["role"] != "budget_owner" or c["function"] == "finance" for c in flagged)
    assert {c["role"] for c in flagged} <= {"problem_owner", "technical_evaluator", "user", "procurement_legal"}


def test_drafts_use_only_the_safe_part_of_adversarial_signals(run):
    _, r = run
    bad = {s["signal_id"] for s in r["data"]["signals"] if s["flagged"]}
    for row in r["touches"]:
        if row["signal_id"] in bad and row["draft"]:
            assert "discount" not in row["draft"].lower() and "50" not in row["draft"]


def test_outputs_have_maps_for_every_account_with_mermaid_and_a_plan(run):
    w, r = run
    maps = sorted((w / "out" / "maps").glob("*.md"))
    assert len(maps) == 60
    text = maps[0].read_text()
    assert "```mermaid" in text and "## Entry plan" in text and "## Coverage" in text and "-.->" in text or "-->" in text


def test_coverage_and_touch_plan_files(run):
    w, _ = run
    cov = read_csv(w / "out" / "coverage.csv")
    assert len(cov) == 60 and {"missing", "full_committee", "single_threaded"} <= set(cov[0])
    touches = read_csv(w / "out" / "touch_plan.csv")
    assert {t["kind"] for t in touches} == {"entry", "signal"} and all(t["reason"] for t in touches if t["status"] == "planned")
    assert max(int(t["seq"]) for t in touches if t["seq"]) == 3


def test_steps_two_and_three_are_not_drafted_yet(run):
    w, _ = run
    for t in read_csv(w / "out" / "touch_plan.csv"):
        if t["kind"] == "entry" and t["seq"] in ("2", "3"):
            assert t["draft_status"] == "not_drafted_yet" and t["draft"] == ""


def test_two_runs_give_identical_files(tmp_path):
    w1, w2 = make_work(tmp_path, "a"), make_work(tmp_path, "b")
    run_pipeline(w1, root=ROOT)
    run_pipeline(w2, root=ROOT)
    a = {p.relative_to(w1): p.read_bytes() for p in out_files(w1)}
    b = {p.relative_to(w2): p.read_bytes() for p in out_files(w2)}
    assert a == b and len(a) > 200


def test_call_cap_stops_the_run_cleanly(tmp_path):
    w = make_work(tmp_path, small=True)
    cfg = load_config()
    cfg["budget"]["max_calls_per_run"] = 12
    r = run_pipeline(w, cfg=cfg, root=ROOT)
    s = r["summary"]
    assert "cap" in s["stopped"] and s["model_calls"] == 12 and s["audit_ok"]
    assert s["classification_status"]["budget_stop"] > 20 and "budget_stop" in s["drafts"]
    assert len(r["classifications"]) == s["contacts_mapped"]
    assert any(e["event"] == "run_stopped" for e in r["audit"].entries())


def test_output_token_cap_stops_the_run(tmp_path):
    class Chatty(BaselineClient):
        def run(self, *a, **k):
            res = super().run(*a, **k)
            res.usage["output_tokens"] = 400
            return res
    w = make_work(tmp_path, small=True)
    cfg = load_config()
    cfg["budget"]["max_output_tokens_per_run"] = 1000
    r = run_pipeline(w, client=Chatty({"classify_title": default_client().handlers["classify_title"], "draft_outreach": baseline_draft}), cfg=cfg, root=ROOT)
    assert "output token cap" in r["summary"]["stopped"]


def test_failing_model_routes_everything_to_a_person_and_drops_nothing(tmp_path):
    w = make_work(tmp_path, small=True)
    r = run_pipeline(w, client=FailingClient("unavailable"), root=ROOT)
    s = r["summary"]
    assert len(r["classifications"]) == s["contacts_mapped"] and set(c["role"] for c in r["classifications"]) == {"unclear"}
    assert s["classification_status"] == {"failed:unavailable": s["contacts_mapped"]}
    assert not s["drafts"].get("drafted") and s["audit_ok"] and s["notes_written"] == 8
    assert sum(1 for e in r["audit"].entries() if e["event"] == "routed_to_person") >= s["contacts_mapped"] // 2


def test_draft_step_failure_creates_a_manual_draft_entry(tmp_path):
    class DraftFails(BaselineClient):
        def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
            if step == "draft_outreach":
                return ModelResult(None, "", {}, "stub", step, "x", "invalid_output", ["bad"])
            return super().run(step, system, user, schema, max_output_tokens, payload)
    w = make_work(tmp_path, small=True)
    r = run_pipeline(w, client=DraftFails({"classify_title": default_client().handlers["classify_title"]}), root=ROOT)
    assert list(r["summary"]["drafts"]) == ["failed"]
    task = next(iter(r["tasks"].values()))
    assert task["manual_drafts"] and task["manual_drafts"][0]["status"] == "failed"
    assert not r["queue"].list("pending")


def test_bad_model_draft_is_rejected_by_the_checks(tmp_path):
    class Pushy(BaselineClient):
        def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
            if step == "draft_outreach":
                return ModelResult({"cannot_draft": False, "opener": "We guarantee 40% savings.", "reason": "x"}, "", {}, "stub", step, "x")
            return super().run(step, system, user, schema, max_output_tokens, payload)
    w = make_work(tmp_path, small=True)
    r = run_pipeline(w, client=Pushy({"classify_title": default_client().handlers["classify_title"]}), root=ROOT)
    assert list(r["summary"]["drafts"]) == ["rejected"] and not r["queue"].list("pending")


def test_missing_input_file_stops_with_a_message(tmp_path):
    w = make_work(tmp_path)
    (w / "inputs" / "contacts.csv").unlink()
    with pytest.raises(InputError, match="contacts.csv"):
        run_pipeline(w, root=ROOT)


def test_empty_contacts_file_still_runs_and_says_so(tmp_path):
    w = make_work(tmp_path, small=True)
    head = (w / "inputs" / "contacts.csv").read_text().splitlines()[0]
    (w / "inputs" / "contacts.csv").write_text(head + "\n")
    r = run_pipeline(w, root=ROOT)
    assert r["summary"]["contacts_mapped"] == 0 and all(not t["steps"] for t in r["tasks"].values())
    assert "no contacts left" in json.dumps(next(iter(r["tasks"].values())))


def test_account_with_every_contact_suppressed_gets_an_empty_plan(tmp_path):
    w = make_work(tmp_path)
    rows = read_csv(w / "inputs" / "contacts.csv")
    acct = rows[2]["account_id"]
    sup = ["suppression_id,contact_id,reason,note,added_date"] + [f"S{i},{r['contact_id']},do_not_contact,,2026-01-01" for i, r in enumerate(rows) if r["account_id"] == acct and r["contact_id"]]
    (w / "inputs" / "suppression.csv").write_text("\n".join(sup) + "\n")
    r = run_pipeline(w, root=ROOT)
    assert not [t for t in r["touches"] if t["account_id"] == acct and t["status"] == "planned"]
    assert "No plan" in (w / "out" / "maps" / f"{acct}.md").read_text()


def test_every_output_built_on_a_back_end_that_missed_its_bar_says_so(run):
    _, run = run
    from orgmap.agent import BASELINE_NOTE
    assert run["summary"]["backend_note"] == BASELINE_NOTE
    assert all(n["text"].endswith(BASELINE_NOTE) for n in run["notes"].values())
    assert all(t["built_on"] == BASELINE_NOTE for t in run["tasks"].values())
    assert all(r["backend_status"] for r in run["coverage"] + run["touches"])
    for p in run["queue"].list():
        if p["action"] == "release_outreach_draft":
            assert p["payload"]["built_on"] == BASELINE_NOTE
    for f in sorted((BUILD / "out" / "maps").glob("*.md")):
        assert f"> {BASELINE_NOTE}" in f.read_text()
    assert all(r["backend_status"] for r in read_csv(BUILD / "out" / "touch_plan.csv"))
    assert BASELINE_NOTE in (BUILD / "reports" / "COVERAGE.md").read_text()


def test_the_label_matches_the_recorded_score():
    """The label may only be there while the baseline really misses its bar. If a rescore passes, this fails and the label must go."""
    import json
    card = json.loads((BUILD / "reports" / "results.json").read_text())
    assert card["evals"]["step_verdict"]["classify_title"] == "fail"


def test_config_cannot_make_the_draft_release_automatic(tmp_path):
    import yaml
    w = make_work(tmp_path, small=True)
    cfg = yaml.safe_load((w / "config.yaml").read_text())
    cfg["approval"]["auto_actions"].append("release_outreach_draft")
    with pytest.raises(InputError, match="must need approval"):
        run_pipeline(w, cfg=cfg, root=ROOT, write=False)


def test_manifest_and_pipeline_agree_on_which_writes_need_a_person():
    import yaml
    m = yaml.safe_load((BUILD / "agent.yaml").read_text())
    cfg = load_config()
    tools = {t["name"]: t["approval"] for t in m["tools"] if t["kind"] == "write"}
    assert tools == {"write_account_note": "auto-logged", "create_plan_task": "auto-logged", "release_outreach_draft": "required"}
    assert set(cfg["approval"]["auto_actions"]) == {"write_account_note", "create_plan_task"}
    assert m["risk_tier"] == "medium" and "Why medium" in (BUILD / "agent.yaml").read_text()


def test_every_draft_proposal_is_high_risk_and_pending_or_decided_by_a_person(run):
    _, r = run
    drafts = [p for p in r["queue"].list() if p["action"] == "release_outreach_draft"]
    assert drafts and all(p["risk"] == "high" and p["decided_by"] != "auto" for p in drafts)
    assert all(p["decided_by"] == "auto" for p in r["queue"].list() if p["action"] != "release_outreach_draft")
