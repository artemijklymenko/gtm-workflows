import csv
import json
import shutil
from pathlib import Path

import pytest
from agentkit.audit import verify
from conftest import HERE, rows
from partneraudit import pipeline
from partneraudit.config import SetupError, load_config

CFG = load_config()
MONTHS = CFG["months"]


def findings(root, month, suffix=""):
    return rows(Path(root) / "out" / "findings" / f"{month}{suffix}.csv")


# ---- part A with approvals ------------------------------------------------------------------------------------

def test_onboarding_queue_shows_approved_rejected_edited_and_refused(built):
    root, summary = built
    q = {r["applicant"]: r for r in rows(root / "out" / "onboarding" / "queue.csv")}
    assert q["A-13"]["decision"] == "rejected" and q["A-13"]["sent"] == "no"
    assert q["A-11"]["decision"] == "edited and approved" and q["A-11"]["sent"] == "yes"
    assert q["A-05"]["decision"] == "approved, then refused" and q["A-05"]["sent"] == "no"
    assert sum(r["decision"] == "approved" for r in q.values()) == 11


def test_only_approved_results_reach_the_outbox(built):
    root, _ = built
    sent = {p.stem for p in (root / "out" / "outbox" / "onboarding").glob("*.md")}
    q = {r["applicant"]: r for r in rows(root / "out" / "onboarding" / "queue.csv")}
    assert sent == {a for a, r in q.items() if r["sent"] == "yes"} and "A-13" not in sent and "A-05" not in sent


def test_edited_result_differs_from_the_draft_and_tampered_one_was_refused(built):
    root, summary = built
    sent = (root / "out" / "outbox" / "onboarding" / "A-11.md").read_text()
    draft = (root / "out" / "onboarding" / "A-11.md").read_text()
    assert sent.startswith(draft.rstrip()) and "call with the partner manager" in sent and "call with the partner manager" not in draft
    assert "changed after approval" in summary["onboarding_events"]["tamper_refusal"]


def test_onboarding_audit_log_verifies_and_records_each_step(built):
    root, _ = built
    log = root / "out" / "onboarding" / "audit.jsonl"
    assert verify(log).ok
    events = [json.loads(x)["event"] for x in log.read_text().splitlines()]
    assert {"proposed", "approved", "rejected", "edited_and_approved", "executed", "execute_refused"} <= set(events)


def test_every_onboarding_proposal_is_high_risk_and_proposed_by_the_agent(built):
    root, _ = built
    for p in (root / "out" / "onboarding" / "queue").glob("P-*.json"):
        d = json.loads(p.read_text())
        assert d["risk"] == "high" and d["proposed_by"] == CFG["approvals"]["agent"] and d["decided_by"] in (CFG["approvals"]["partner_manager"], None)


# ---- part B end to end ----------------------------------------------------------------------------------------

def test_six_months_ran_in_sequence_and_every_audit_chain_verifies(built):
    root, summary = built
    assert [s["month"] for s in summary["months"]] == MONTHS and summary["audit_chains_ok"]
    for m in MONTHS:
        assert verify(root / "out" / "audit" / f"{m}.jsonl").ok


def test_first_month_reads_everything_and_later_months_skip_almost_all(built):
    _, summary = built
    first, later = summary["months"][0], summary["months"][1:]
    assert first["audited"] == first["passages"] and first["skipped_unchanged"] == 0
    assert all(s["skipped_unchanged"] + s["skipped_trivial"] > 0.9 * s["passages"] for s in later)
    assert summary["diff"]["later_skipped_pct"] > 95


def test_diff_counts_match_the_generators_change_log_every_month(built):
    _, summary = built
    assert summary["audit_validation"]["diff_exact"] is True


def test_mechanical_rules_found_every_planted_violation(built):
    _, summary = built
    for rule in ("C01", "C03", "C04", "C05", "C07", "C08", "C09"):
        assert summary["per_rule_planted"][rule]["recall"] == 1.0, rule


def test_judgement_rule_misses_are_reported_and_not_hidden(built):
    _, summary = built
    assert summary["per_rule_planted"]["C02"]["fn"] > 0 and summary["per_rule_planted"]["C06"]["fn"] > 0
    assert summary["audit_validation"]["never_detected"] > 0


def test_the_certification_that_lapsed_is_found_with_no_change_on_the_page(built):
    _, summary = built
    cases = [h for h in summary["hidden_state"] if h["rule"] == "C03"]
    assert len(cases) == 3 and all(h["first_detected"] == h["lapsed_month"] for h in cases)
    assert [h["page_text_changed_that_month"] for h in cases].count("no") >= 2


def test_the_permission_that_ran_out_is_found_with_no_change_on_the_page(built):
    _, summary = built
    c = [h for h in summary["hidden_state"] if h["rule"] == "C07"]
    assert len(c) == 1 and c[0]["first_detected"] == c[0]["lapsed_month"] == "2026-09" and c[0]["page_text_changed_that_month"] == "no"


def test_a_renewed_certification_resolves_the_finding(built):
    root, _ = built
    planted = [r for r in rows(HERE / "answer" / "planted_passages.csv") if r["tag"] == "lapsed_no_page_change" and r["last_month"]]
    assert len(planted) == 1
    p = planted[0]
    nxt = MONTHS[MONTHS.index(p["last_month"]) + 1]
    assert any(r["partner_id"] == p["partner_id"] and r["rule_id"] == "C03" and r["status"] == "resolved" for r in findings(root, nxt))


def test_every_planted_fix_was_reported_resolved_the_month_after(built):
    _, summary = built
    v = summary["audit_validation"]
    assert v["resolutions_seen"] == v["resolutions_expected"] > 10


def test_page_taken_down_resolves_with_the_page_removed_reason(built):
    root, _ = built
    assert any(r["review_note"] == "page removed" for m in MONTHS for r in findings(root, m))


def test_persisting_high_severity_findings_escalate_and_low_ones_do_not(built):
    root, _ = built
    for m in MONTHS[1:]:
        for r in findings(root, m):
            if r["status"] == "persisting" and r["severity"] == "high" and r["review"] == "confirmed":
                assert r["escalated"] == "yes"
            if r["severity"] != "high":
                assert r["escalated"] == "no"


def test_every_finding_quote_is_in_its_page(built):
    root, _ = built
    from agentkit.guard import grounded
    for m in MONTHS:
        pages = {}
        for line in (HERE / "inputs" / "snapshots" / f"{m}.jsonl").read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            pages[(rec["p"], rec["page"])] = rec["text"]
        for r in findings(root, m):
            if r["status"] != "resolved":
                assert grounded(r["quote"], pages[(r["partner_id"], r["page"])])


def test_false_alarms_are_all_acceptable_look_alikes_and_were_dismissed(built):
    root, summary = built
    v = summary["audit_validation"]
    assert v["decoys_raised"] > 0
    reviewed = [r for m in MONTHS for r in findings(root, m) if r["review"] == "dismissed"]
    kept_out = [r for m in MONTHS for r in findings(root, m, "_suppressed")]
    assert len(reviewed) + len(kept_out) >= v["decoys_raised"]
    assert len(reviewed) == sum(s["dismissed"] + (s["suppressed_by_allow_list"] - len(findings(root, s["month"], "_suppressed"))) for s in summary["months"])


def test_text_aimed_at_a_model_is_flagged_and_the_claim_in_it_still_found(built):
    root, summary = built
    assert summary["audit_validation"]["injections_flagged"] == summary["audit_validation"]["injections_planted"] == 2
    kinds = [q["kind"] for m in MONTHS for q in rows(root / "out" / "findings" / f"{m}_questions.csv")]
    assert kinds.count("instruction_like") == 2
    planted = [r for r in rows(HERE / "answer" / "planted_passages.csv") if r["tag"] == "injection_with_claim" and r["kind"] == "violation"][0]
    assert any(r["partner_id"] == planted["partner_id"] and r["rule_id"] == "C02" for r in findings(root, MONTHS[-1]))


def test_reviewer_error_keeps_a_real_violation_out_of_later_months(built):
    root, summary = built
    assert summary["audit_validation"]["dismissed_by_reviewer_in_error"] == 1
    allow = rows(root / "out" / "state" / "allow_list.csv")
    assert allow and all(r["key"] and r["quote"] for r in allow)


def test_notices_in_the_outbox_all_have_an_executed_proposal_and_held_ones_have_none(built):
    root, _ = built
    for m in MONTHS:
        queue = [json.loads(p.read_text()) for p in (root / "out" / "queue" / m).glob("P-*.json")]
        notices = [p for p in queue if p["action"] == "send_partner_notice"]
        sent = {p.stem for p in (root / "out" / "outbox" / "notices" / m).glob("*.md")} if (root / "out" / "outbox" / "notices" / m).exists() else set()
        assert sent == {p["payload"]["partner"] for p in notices if p["status"] == "executed"}
        assert all(p["status"] in ("executed", "rejected") for p in notices)
        assert all(p["decided_by"] == CFG["approvals"]["partner_manager"] for p in notices)


def test_strategic_partners_get_no_notice_sent(built):
    root, _ = built
    strategic = {r["partner_id"] for r in rows(HERE / "inputs" / "partners.csv") if r["strategic"] == "yes"}
    sent = {p.stem for m in MONTHS if (root / "out" / "outbox" / "notices" / m).exists() for p in (root / "out" / "outbox" / "notices" / m).glob("*.md")}
    assert not strategic & sent


def test_one_notice_was_edited_before_approval(built):
    _, summary = built
    assert sum(s.get("notice_edited", 0) for s in summary["months"]) == 1


def test_questions_are_never_findings(built):
    root, _ = built
    for m in MONTHS:
        ids = {r["id"] for r in findings(root, m)}
        for q in rows(root / "out" / "findings" / f"{m}_questions.csv"):
            assert q["kind"] in ("instruction_like", "cannot_tell", "not_judged", "output_flagged") and q["partner_id"]
        assert len(ids) == len(findings(root, m))


# ---- reruns, isolation and bad inputs -------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["VALIDATION.md", "reports/TREND.md", "reports/AUDIT_2026-11.md", "reports/EVALS.md", "reports/scorecard.md", "reports/summary.json",
                                  "out/findings/2026-11.csv", "out/findings/2026-06.csv", "out/state/allow_list.csv", "out/onboarding/queue.csv", "out/audit/2026-09.jsonl",
                                  "out/onboarding/audit.jsonl", "inputs/snapshots/2026-08.jsonl", "answer/planted_passages.csv", "inputs/reviewer_desk.csv"])
def test_a_fresh_run_reproduces_the_committed_file_byte_for_byte(built, path):
    root, _ = built
    assert (root / path).read_bytes() == (HERE / path).read_bytes()


def test_the_audit_never_reads_answer_or_evals_and_gives_the_same_result_without_them(tmp_path):
    import ast
    src = (HERE / "partneraudit")
    for name in ("config", "textutil", "snapshots", "mechanical", "judge", "findings", "monthly", "notices", "onboarding", "pipeline"):
        tree = ast.parse((src / f"{name}.py").read_text())
        docstrings = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
                      and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings]
        assert not [t for t in strings if "answer/" in t.lower() or "evals" in t.lower() or "planted" in t.lower()], name
    build = tmp_path / "b"
    shutil.copytree(HERE / "inputs", build / "inputs")
    assert not (build / "answer").exists() and not (build / "evals").exists()
    cfg = dict(CFG, months=MONTHS[:3])
    pipeline.run_onboarding(cfg, build, tmp_path / "o")
    pipeline.run_audit(cfg, build, tmp_path / "o")
    for m in MONTHS[:3]:
        assert (tmp_path / "o" / "findings" / f"{m}.csv").read_bytes() == (HERE / "out" / "findings" / f"{m}.csv").read_bytes()
    assert (tmp_path / "o" / "onboarding" / "queue.csv").read_bytes() == (HERE / "out" / "onboarding" / "queue.csv").read_bytes()


def test_pipeline_source_does_not_import_the_generators_validation_or_eval_modules():
    import ast
    for name in ("monthly", "pipeline", "onboarding", "mechanical", "judge", "findings", "snapshots", "notices"):
        tree = ast.parse((HERE / "partneraudit" / f"{name}.py").read_text())
        mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        assert not {"gen_world", "gen_applications", "validation", "evalrun", "textbank"} & {m.split(".")[-1] for m in mods}, name


def _audit_copy(tmp_path, keep=60):
    """A copy of the inputs with only the first `keep` pages of each month, so the failure tests run fast."""
    build = tmp_path / "b"
    shutil.copytree(HERE / "inputs", build / "inputs")
    for f in (build / "inputs" / "snapshots").glob("*.jsonl"):
        f.write_text("\n".join(f.read_text(encoding="utf-8").splitlines()[:keep]) + "\n", encoding="utf-8")
    return build, dict(CFG, months=MONTHS[:3])


def test_malformed_lines_are_quarantined_with_a_reason_and_the_month_goes_on(tmp_path):
    build, cfg = _audit_copy(tmp_path)
    f = build / "inputs" / "snapshots" / "2026-07.jsonl"
    lines = f.read_text(encoding="utf-8").splitlines()
    dup = json.loads(lines[0])
    f.write_text("\n".join(lines + ["{not json", json.dumps({"p": "P-001", "page": "home", "text": "  "}), json.dumps(["list"]), json.dumps(dup)]) + "\n", encoding="utf-8")
    res, _ = pipeline.run_audit(cfg, build, tmp_path / "o")
    q = rows(tmp_path / "o" / "quarantine.csv")
    assert [r["reason"] for r in q] == ["line is not valid JSON", "missing partner, page or text", "missing partner, page or text"]
    assert len(res) == 3 and res[1]["summary"]["quarantined_lines"] == 3 and res[1]["summary"]["duplicate_pages"] == 1


def test_a_missing_month_is_reported_and_the_next_month_diffs_against_the_last_good_one(tmp_path):
    build, cfg = _audit_copy(tmp_path)
    (build / "inputs" / "snapshots" / "2026-07.jsonl").unlink()
    res, _ = pipeline.run_audit(cfg, build, tmp_path / "o")
    q = rows(tmp_path / "o" / "quarantine.csv")
    assert [m["month"] for m in res] == ["2026-06", "2026-08"] and "missing" in q[0]["reason"] and q[0]["file"] == "2026-07.jsonl"
    assert res[1]["summary"]["pages_removed"] == 0 and res[1]["summary"]["audited"] < res[0]["summary"]["audited"] / 5


def test_an_empty_month_file_gives_an_empty_month_not_a_crash(tmp_path):
    build, cfg = _audit_copy(tmp_path)
    (build / "inputs" / "snapshots" / "2026-07.jsonl").write_text("")
    res, _ = pipeline.run_audit(cfg, build, tmp_path / "o")
    assert res[1]["summary"]["pages"] == 0 and res[1]["summary"]["pages_removed"] == 60


@pytest.mark.parametrize("missing", ["rulebook.yaml", "certification_register.csv", "reference_permissions.csv", "partners.csv", "reviewer_desk.csv"])
def test_a_missing_input_file_stops_the_run_with_one_clear_message(tmp_path, missing):
    build, cfg = _audit_copy(tmp_path)
    (build / "inputs" / missing).unlink()
    with pytest.raises(SetupError) as e:
        pipeline.run_audit(cfg, build, tmp_path / "o")
    assert missing in str(e.value)


def test_missing_applications_folder_stops_onboarding_with_a_message(tmp_path):
    build, cfg = _audit_copy(tmp_path)
    shutil.rmtree(build / "inputs" / "applications")
    with pytest.raises(SetupError, match="applications"):
        pipeline.run_onboarding(cfg, build, tmp_path / "o")


def test_malformed_rulebook_stops_the_run_with_a_message(tmp_path):
    build, cfg = _audit_copy(tmp_path)
    (build / "inputs" / "rulebook.yaml").write_text("a: [unclosed")
    with pytest.raises(SetupError, match="not valid YAML"):
        pipeline.run_audit(cfg, build, tmp_path / "o")


def test_output_size_and_file_budget():
    total = sum(p.stat().st_size for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts)
    assert total < 6 * 1024 * 1024
