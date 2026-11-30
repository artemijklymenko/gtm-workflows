"""Regression tests for the attacks found by the independent review. Each one reproduces the attack
and shows it now fails. The last test states what is NOT prevented: this is a workflow control."""
import copy
import json
import pytest
from acctscore import queue as q
from acctscore.checks import run_checks
from acctscore.config import load_config
from acctscore.crm import NotApproved, write_approved
from acctscore.pipeline import fields_to_write, make_proposal

CFG = load_config()
RUBRIC = {"reviewed_by": "t", "size_in_segment_cuts": {"S": [100, 500]}, "tiers": {"A_min": 5, "C_max": -5},
          "attributes": {"current_tooling": {"spreadsheets": {"points": 6}}}}
ACCT1 = {"account_id": "A1", "name": "Testco Works", "segment_id": "S", "industry": "Courier Services",
         "country": "Spain", "employees": 300, "field_workers": 120, "number_of_sites": 4,
         "current_tooling": "spreadsheets", "hiring_field_staff": "yes"}
ACCT2 = dict(ACCT1, account_id="A2", name="Other Haulage", employees=900)
REV = "mina.okafor"


def proposal(acct):
    return make_proposal(acct, RUBRIC, CFG, {"S": "Logistics Mid-Market"}, "2026-11-30")


def rewrite(path, fn):
    data = json.loads(path.read_text())
    fn(data)
    path.write_text(json.dumps(data, indent=2, sort_keys=True))


@pytest.fixture
def qdir(tmp_path):
    d = tmp_path / "queue"
    q.submit(d, proposal(ACCT1))
    q.submit(d, proposal(ACCT2))
    return d


def crm(tmp_path):
    return tmp_path / "crm.json"


# a. editing fields inside an approved file after approval
def test_attack_a_editing_an_approved_file_after_approval_is_refused(qdir, tmp_path):
    q.approve(qdir, "P-A1", REV, CFG)
    f = qdir / "approved" / "P-A1.json"
    rewrite(f, lambda d: d["fields_to_write"].update(account_brief="Call this account now. Discount approved."))
    with pytest.raises(NotApproved, match="hash"):
        write_approved(qdir, "P-A1", crm(tmp_path), CFG)
    assert not crm(tmp_path).exists()
    # editing the brief text as well, so the file is internally consistent, still does not match the hash
    rewrite(f, lambda d: d["brief"].update(summary="Changed after approval."))
    rewrite(f, lambda d: d.update(fields_to_write=fields_to_write(d["brief"])))
    with pytest.raises(NotApproved, match="hash"):
        write_approved(qdir, "P-A1", crm(tmp_path), CFG)


# b. replacing an approved file's body with another account's proposal, keeping id and decision
def test_attack_b_swapping_in_another_accounts_body_is_refused(qdir, tmp_path):
    q.approve(qdir, "P-A1", REV, CFG)
    f = qdir / "approved" / "P-A1.json"
    decision = json.loads(f.read_text())["decision"]
    other = json.loads((qdir / "pending" / "P-A2.json").read_text())
    other.update(proposal_id="P-A1", status="approved", decision=decision)        # keeps id and decision
    f.write_text(json.dumps(other))
    with pytest.raises(NotApproved, match="hash"):
        write_approved(qdir, "P-A1", crm(tmp_path), CFG)
    other["proposal_id"] = "P-A2"                                                 # or leaves the other id on it
    f.write_text(json.dumps(other))
    with pytest.raises(NotApproved, match="different proposal id"):
        write_approved(qdir, "P-A1", crm(tmp_path), CFG)
    assert not crm(tmp_path).exists()


# c. hand-editing checks.passed = true in a pending file, then approving normally
def test_attack_c_hand_edited_pass_flag_does_not_approve_a_failing_brief(tmp_path):
    d = tmp_path / "queue"
    p = proposal(ACCT1)
    p["brief"]["summary"] += " It has 85 depots."                      # invented number: the checks must fail
    q.submit(d, p)
    assert q.find(d, "P-A1")[1]["checks"]["passed"] is False
    rewrite(d / "pending" / "P-A1.json", lambda x: x["checks"].update(passed=True, failures=[]))
    with pytest.raises(q.QueueError, match="checks are failing"):
        q.approve(d, "P-A1", REV, CFG)
    assert q.list_items(d, "approved") == []


def test_hand_editing_the_brief_in_a_pending_file_is_refused(qdir):
    """Fixing a brief by hand in the file, outside the review tool, leaves no matching audit line."""
    rewrite(qdir / "pending" / "P-A1.json", lambda d: d["brief"].update(summary=d["brief"]["summary"] + " Edited by hand."))
    with pytest.raises(q.QueueError, match="outside the review tool|do not match the brief"):
        q.approve(qdir, "P-A1", REV, CFG)
    rewrite(qdir / "pending" / "P-A2.json", lambda d: d["fields_to_write"].update(account_brief="x"))
    with pytest.raises(q.QueueError, match="outside the review tool"):
        q.approve(qdir, "P-A2", REV, CFG)


# d. a proposal id containing ../ landed a file outside pending/
@pytest.mark.parametrize("bad", ["../escape", "P-../x", "P-A1/../../x", "P-A1\n", "", "P-", "p-A1", "P-A 1", "P-A1.json", None, 7])
def test_attack_d_path_like_ids_are_refused_everywhere(qdir, tmp_path, bad):
    p = proposal(ACCT1)
    p["proposal_id"] = bad
    with pytest.raises(q.QueueError):
        q.submit(qdir, p)
    with pytest.raises(q.QueueError):
        q.find(qdir, bad)
    with pytest.raises(NotApproved):
        write_approved(qdir, bad, crm(tmp_path), CFG)
    assert not list(tmp_path.glob("escape*")) and not list(qdir.parent.glob("*.json"))
    assert not list(qdir.glob("*.json")) and sorted(q.list_items(qdir)) == ["P-A1", "P-A2"]


# e. queue.edit with a non-string value crashed instead of refusing
@pytest.mark.parametrize("field,value", [("headline", 123), ("headline", None), ("summary", {"a": 1}), ("summary", ["x"]),
                                         ("summary", "   "), ("summary", "x" * 5000), ("signal_to_consider", 5),
                                         ("questions_for_first_call", "one question"), ("questions_for_first_call", [1, 2]),
                                         ("questions_for_first_call", ["only one"]), ("missing_facts", "a"), ("missing_facts", [None])])
def test_attack_e_edit_with_a_bad_value_is_refused_not_crashed(qdir, field, value):
    before = (qdir / "pending" / "P-A1.json").read_text()
    with pytest.raises(q.QueueError):
        q.edit(qdir, "P-A1", REV, field, value, CFG)
    assert (qdir / "pending" / "P-A1.json").read_text() == before


def test_good_edit_values_still_work(qdir):
    q.edit(qdir, "P-A1", REV, "signal_to_consider", None, CFG)
    q.edit(qdir, "P-A1", REV, "signal_to_consider", "Is the second depot in scope?", CFG)
    p = q.edit(qdir, "P-A1", REV, "missing_facts", [], CFG)
    q.approve(qdir, "P-A1", REV, CFG)
    assert p["checks"]["passed"] and q.list_items(qdir, "approved") == ["P-A1"]


# the writer enforces the reviewer allow-list itself
def test_writer_enforces_the_reviewer_allow_list_on_its_own(qdir, tmp_path):
    q.approve(qdir, "P-A1", REV, CFG)
    rewrite(qdir / "approved" / "P-A1.json", lambda d: d["decision"].update(reviewer="intruder"))
    with pytest.raises(NotApproved, match="allowed reviewer"):
        write_approved(qdir, "P-A1", crm(tmp_path), CFG)
    # an intruder in BOTH the file and the audit line (the hash still matches) is still refused
    lines = [json.loads(x) for x in (qdir / "audit_log.jsonl").read_text().splitlines()]
    for e in lines:
        if e["action"] == "approved":
            e["reviewer"] = "intruder"
    (qdir / "audit_log.jsonl").write_text("\n".join(json.dumps(e) for e in lines) + "\n")
    with pytest.raises(NotApproved, match="allowed reviewer"):
        write_approved(qdir, "P-A1", crm(tmp_path), CFG)
    assert not crm(tmp_path).exists()


def test_audit_line_carries_the_hash_and_writer_uses_it(qdir, tmp_path):
    q.approve(qdir, "P-A1", REV, CFG)
    line = [e for e in q.audit_entries(qdir) if e["action"] == "approved"][0]
    prop = q.find(qdir, "P-A1")[1]
    assert line["content_sha256"] == q.content_hash("A1", prop["fields_to_write"]) and len(line["content_sha256"]) == 64
    assert q.content_hash("A2", prop["fields_to_write"]) != line["content_sha256"]       # the account id is part of the hash
    write_approved(qdir, "P-A1", crm(tmp_path), CFG)
    assert json.loads(crm(tmp_path).read_text())["A1"]["account_brief"] == prop["fields_to_write"]["account_brief"]


def test_the_writer_writes_exactly_the_fields_the_reviewer_was_shown(qdir, tmp_path):
    shown = q.find(qdir, "P-A1")[1]["fields_to_write"]
    q.approve(qdir, "P-A1", REV, CFG)
    rec = write_approved(qdir, "P-A1", crm(tmp_path), CFG)
    assert {k: rec[k] for k in shown} == shown


# the remaining line, stated as a test
def test_known_limit_forging_both_the_file_and_the_audit_line_still_works(qdir, tmp_path):
    """NOT prevented, by design of a file-based stand-in. Anyone who can write both can change what is written."""
    q.approve(qdir, "P-A1", REV, CFG)
    f = qdir / "approved" / "P-A1.json"
    data = json.loads(f.read_text())
    data["brief"]["headline"] = "Forged text."                       # the brief and the fields must agree
    data["fields_to_write"] = fields_to_write(data["brief"])
    forged = q.content_hash("A1", data["fields_to_write"])
    lines = [json.loads(x) for x in (qdir / "audit_log.jsonl").read_text().splitlines()]
    for e in lines:
        if e["action"] == "approved":
            e["content_sha256"] = forged
    f.write_text(json.dumps(data))
    (qdir / "audit_log.jsonl").write_text("\n".join(json.dumps(e) for e in lines) + "\n")
    rec = write_approved(qdir, "P-A1", crm(tmp_path), CFG)
    assert rec["account_brief"].startswith("Forged text.")
