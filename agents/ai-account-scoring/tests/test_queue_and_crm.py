import json

import pytest

from acctscore import queue as q
from acctscore.config import load_config
from acctscore.crm import NotApproved, write_approved
from acctscore.pipeline import make_proposal
from acctscore.review_cli import main as cli

CFG = load_config()
RUBRIC = {"reviewed_by": "t", "size_in_segment_cuts": {"S": [100, 500]}, "tiers": {"A_min": 5, "C_max": -5},
          "attributes": {"current_tooling": {"spreadsheets": {"points": 6}}}}
ACCT = {"account_id": "A1", "name": "Testco Works", "segment_id": "S", "industry": "Courier Services",
        "country": "Spain", "employees": 300, "field_workers": 120, "number_of_sites": 4,
        "current_tooling": "spreadsheets", "hiring_field_staff": "yes"}
REV = "mina.okafor"


def proposal(acct=ACCT):
    return make_proposal(acct, RUBRIC, CFG, {"S": "Logistics Mid-Market"}, "2026-11-30")


@pytest.fixture
def qdir(tmp_path):
    d = tmp_path / "queue"
    q.submit(d, proposal())
    return d


def test_pending_cannot_be_written(qdir, tmp_path):
    with pytest.raises(NotApproved):
        write_approved(qdir, "P-A1", tmp_path / "crm.json", CFG)
    assert not (tmp_path / "crm.json").exists()


def test_rejected_cannot_be_written(qdir, tmp_path):
    q.reject(qdir, "P-A1", REV, CFG, "tier looks wrong")
    with pytest.raises(NotApproved):
        write_approved(qdir, "P-A1", tmp_path / "crm.json", CFG)
    assert not (tmp_path / "crm.json").exists()


def test_forged_approved_file_cannot_be_written(qdir, tmp_path):
    """Someone copies a pending file into approved/ by hand, or edits its status: still refused."""
    (qdir / "approved").mkdir()
    src = qdir / "pending" / "P-A1.json"
    (qdir / "approved" / "P-A1.json").write_text(src.read_text())            # status still 'pending'
    with pytest.raises(NotApproved):
        write_approved(qdir, "P-A1", tmp_path / "crm.json", CFG)
    forged = json.loads(src.read_text())
    forged.update(status="approved", decision={"action": "approve", "reviewer": REV, "time": "x", "reason": ""})
    (qdir / "approved" / "P-A1.json").write_text(json.dumps(forged))         # looks approved, no audit line
    with pytest.raises(NotApproved, match="audit log"):
        write_approved(qdir, "P-A1", tmp_path / "crm.json", CFG)
    assert not (tmp_path / "crm.json").exists()


def test_approved_is_written_with_exact_fields(qdir, tmp_path):
    q.approve(qdir, "P-A1", REV, CFG, "ok")
    crm = tmp_path / "crm.json"
    rec = write_approved(qdir, "P-A1", crm, CFG)
    stored = json.loads(crm.read_text())["A1"]
    assert set(proposal()["fields_to_write"]) == {"account_brief", "review_status"}
    assert stored["account_brief"] == proposal()["fields_to_write"]["account_brief"]
    assert stored["approved_by"] == REV and stored == rec
    assert stored["_standin"].startswith("local JSON")


def test_unknown_reviewer_refused(qdir):
    with pytest.raises(q.QueueError):
        q.approve(qdir, "P-A1", "random.person", CFG)
    assert q.list_items(qdir, "pending") == ["P-A1"]


def test_reject_needs_reason_and_moves_file(qdir):
    with pytest.raises(q.QueueError):
        q.reject(qdir, "P-A1", REV, CFG, "  ")
    q.reject(qdir, "P-A1", REV, CFG, "brief too generic")
    assert q.list_items(qdir, "rejected") == ["P-A1"] and q.list_items(qdir, "pending") == []
    _, p = q.find(qdir, "P-A1")
    assert p["decision"]["reviewer"] == REV and p["decision"]["reason"] == "brief too generic"
    with pytest.raises(q.QueueError):
        q.approve(qdir, "P-A1", REV, CFG)


def test_failed_checks_block_approval_until_edit_fixes(tmp_path):
    d = tmp_path / "queue"
    p = proposal()
    p["brief"]["summary"] += " It has 85 depots."
    from acctscore.checks import run_checks
    p["checks"] = run_checks(p["brief"], p["facts"], CFG)
    q.submit(d, p)
    with pytest.raises(q.QueueError, match="checks are failing"):
        q.approve(d, "P-A1", REV, CFG)
    fixed = q.edit(d, "P-A1", REV, "summary", proposal()["brief"]["summary"], CFG)
    assert fixed["checks"]["passed"]
    q.approve(d, "P-A1", REV, CFG)
    assert q.list_items(d, "approved") == ["P-A1"]


def test_edit_cannot_add_a_score_field_and_updates_fields(qdir):
    with pytest.raises(q.QueueError):
        q.edit(qdir, "P-A1", REV, "fit_tier", "A", CFG)
    p = q.edit(qdir, "P-A1", REV, "headline", "Testco Works: short note", CFG)
    assert p["fields_to_write"]["account_brief"].startswith("Testco Works: short note")
    assert p["edits"][0]["from"].startswith("Testco")


def test_duplicate_submission_refused(qdir):
    with pytest.raises(q.QueueError, match="duplicate"):
        q.submit(qdir, proposal())


def test_audit_log_is_append_only_and_complete(qdir):
    q.edit(qdir, "P-A1", REV, "headline", "Testco Works: note", CFG, now="2026-01-01T00:00:00")
    before = (qdir / "audit_log.jsonl").read_text()
    q.approve(qdir, "P-A1", REV, CFG, "ok", now="2026-01-02T00:00:00")
    after = (qdir / "audit_log.jsonl").read_text()
    assert after.startswith(before)                               # earlier lines untouched
    acts = [e["action"] for e in q.audit_entries(qdir)]
    assert acts == ["submitted", "edited", "approved"]
    assert q.audit_entries(qdir)[-1]["reviewer"] == REV


def test_cli_list_show_approve(qdir, capsys):
    assert cli(["list", "--queue", str(qdir)]) == 0
    assert "P-A1" in capsys.readouterr().out
    cli(["show", "P-A1", "--queue", str(qdir)])
    out = capsys.readouterr().out
    assert "OFFLINE STAND-IN" in out and "FIELDS THAT WOULD BE WRITTEN" in out
    assert "EXPERIMENTAL" not in out and "tier" not in out.lower() and "score" not in out.lower()
    assert cli(["approve", "P-A1", "--reviewer", "nobody", "--queue", str(qdir)]) == 1
    assert cli(["approve", "P-A1", "--reviewer", REV, "--queue", str(qdir)]) == 0
