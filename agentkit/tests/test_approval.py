import json

import pytest
from conftest import sub

from agentkit.approval import ApprovalError, ApprovalQueue, fingerprint, valid_id
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock

PAYLOAD = {"note": "Asked for a quote for 40 seats", "record": "A-0001"}


def new_env(folder):
    clock = FixedClock("2026-11-30")
    audit = AuditLog(folder / "audit.jsonl", clock)
    q = ApprovalQueue(folder / "queue", audit, clock, policy={"auto": ["add_tag"], "expiry_days": 7})
    return q, audit, clock, folder / "queue"


@pytest.fixture
def env(tmp_path):
    return new_env(tmp_path)


def proposal(q, payload=None, by="agent", action="add_note"):
    return q.propose(action, "crm:account/A-0001", payload or dict(PAYLOAD), "customer asked", ["quote: 40 seats"], by, "medium")


def events(audit):
    return [e["event"] for e in audit.entries()]


def edit_file(qdir, pid, **changes):
    p = qdir / f"{pid}.json"
    d = json.loads(p.read_text())
    d.update(changes)
    p.write_text(json.dumps(d))


class Writer:
    def __init__(self):
        self.calls = []

    def __call__(self, prop):
        self.calls.append(prop["id"])
        return {"written": prop["payload"]["note"]}


# ---- happy path ---------------------------------------------------------------------------------------------------

def check_propose_writes_pending_file_with_fingerprint(env):
    q, audit, clock, qdir = env
    p = proposal(q)
    assert p["id"] == "P-0001" and p["status"] == "pending" and (qdir / "P-0001.json").is_file()
    assert p["fingerprint"] == fingerprint("add_note", "crm:account/A-0001", PAYLOAD) and len(p["fingerprint"]) == 64
    assert p["expires_at"] == "2026-12-07T09:00:00" and p["evidence"] == ["quote: 40 seats"]


def test_full_flow_propose_approve_execute(env):
    q, audit, clock, _ = env
    w = Writer()
    p = proposal(q)
    q.approve(p["id"], "lead", "ok")
    done = q.execute(p["id"], w)
    assert done["status"] == "executed" and done["result"] == {"written": PAYLOAD["note"]} and w.calls == ["P-0001"]
    assert events(audit) == ["proposed", "approved", "executed"] and verify(audit.path).ok


def check_ids_increase(env):
    q, *_ = env
    assert [proposal(q, {"note": str(i)})["id"] for i in range(3)] == ["P-0001", "P-0002", "P-0003"]


def check_writer_gets_a_copy(env):
    q, *_ = env
    p = proposal(q)
    q.approve(p["id"], "lead")

    def evil(prop):
        prop["payload"]["note"] = "changed"
    q.execute(p["id"], evil)
    assert q.get(p["id"])["payload"] == PAYLOAD


# ---- refused transitions ------------------------------------------------------------------------------------------

def check_execute_pending_refused(env):
    q, audit, *_ = env
    p = proposal(q)
    with pytest.raises(ApprovalError, match="pending, not approved"):
        q.execute(p["id"], Writer())
    assert "execute_refused" in events(audit)


def check_execute_rejected_refused(env):
    q, *_ = env
    p = proposal(q)
    q.reject(p["id"], "lead", "no")
    with pytest.raises(ApprovalError, match="rejected"):
        q.execute(p["id"], Writer())


def check_execute_twice_refused(env):
    q, *_ = env
    w = Writer()
    p = proposal(q)
    q.approve(p["id"], "lead")
    q.execute(p["id"], w)
    with pytest.raises(ApprovalError, match="already executed"):
        q.execute(p["id"], w)
    assert w.calls == ["P-0001"]


def check_approve_twice_refused(env):
    q, *_ = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    with pytest.raises(ApprovalError, match="approved, not pending"):
        q.approve(p["id"], "lead2")


def check_reject_after_approve_refused(env):
    q, *_ = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    with pytest.raises(ApprovalError, match="not pending"):
        q.reject(p["id"], "lead")


def check_approve_after_reject_refused(env):
    q, *_ = env
    p = proposal(q)
    q.reject(p["id"], "lead")
    with pytest.raises(ApprovalError, match="rejected, not pending"):
        q.approve(p["id"], "lead")


def check_edit_after_approve_refused(env):
    q, *_ = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    with pytest.raises(ApprovalError, match="not pending"):
        q.edit_and_approve(p["id"], "lead", {"note": "x"})


def check_approve_after_execute_refused(env):
    q, *_ = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    q.execute(p["id"], Writer())
    with pytest.raises(ApprovalError, match="executed, not pending"):
        q.approve(p["id"], "lead")


def check_self_approval_refused_by_default(env):
    q, *_ = env
    p = proposal(q, by="agent")
    for fn in (lambda: q.approve(p["id"], "agent"), lambda: q.edit_and_approve(p["id"], "agent", {"note": "x"})):
        with pytest.raises(ApprovalError, match="self approval"):
            fn()
    assert q.get(p["id"])["status"] == "pending"


def test_self_approval_allowed_when_policy_says_so(env, tmp_path):
    q, audit, clock, _ = env
    q2 = ApprovalQueue(tmp_path / "q2", audit, clock, policy={"allow_self_approval": True})
    p = proposal(q2, by="agent")
    assert q2.approve(p["id"], "agent")["status"] == "approved"


def check_proposer_may_reject_own_proposal(env):
    q, *_ = env
    p = proposal(q, by="agent")
    assert q.reject(p["id"], "agent")["status"] == "rejected"


def check_blank_approver_refused(env):
    q, *_ = env
    p = proposal(q)
    for bad in ("", "  ", None):
        with pytest.raises(ApprovalError, match="name is required"):
            q.approve(p["id"], bad)


def check_unknown_and_invalid_ids(env):
    q, *_ = env
    with pytest.raises(ApprovalError, match="no such proposal"):
        q.approve("P-0099", "lead")
    for bad in ("../x", "P-1", "p-0001", "P-0001/../x", "", None, "P-0001\n", 7):
        with pytest.raises(ApprovalError, match="invalid proposal id"):
            q.get(bad)


def test_valid_id():
    assert valid_id("P-0001") and valid_id("P-12345") and not valid_id("P-001") and not valid_id("../P-0001")


# ---- expiry -------------------------------------------------------------------------------------------------------

def check_pending_expires_and_cannot_be_approved(env):
    q, audit, clock, _ = env
    p = proposal(q)
    clock.advance(days=7)
    with pytest.raises(ApprovalError, match="expired, not pending"):
        q.approve(p["id"], "lead")
    assert q.get(p["id"])["status"] == "expired" and "expired" in events(audit)


def check_approved_but_late_cannot_execute(env):
    q, *_ = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    clock = q.clock
    clock.advance(days=8)
    with pytest.raises(ApprovalError, match="expired"):
        q.execute(p["id"], Writer())


def check_just_before_expiry_still_works(env):
    q, _, clock, _ = env
    p = proposal(q)
    clock.advance(days=6, minutes=23 * 60)
    q.approve(p["id"], "lead")
    assert q.execute(p["id"], Writer())["status"] == "executed"


def check_executed_proposal_does_not_expire(env):
    q, _, clock, _ = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    q.execute(p["id"], Writer())
    clock.advance(days=30)
    assert q.get(p["id"])["status"] == "executed"


# ---- edit and approve ---------------------------------------------------------------------------------------------

def check_edit_and_approve_new_fingerprint_old_recorded(env):
    q, audit, *_ = env
    p = proposal(q)
    old = p["fingerprint"]
    done = q.edit_and_approve(p["id"], "lead", {"note": "Shorter note", "record": "A-0001"}, "trimmed")
    assert done["status"] == "approved" and done["fingerprint"] != old
    assert done["edits"][0]["old_fingerprint"] == old and done["edits"][0]["new_fingerprint"] == done["fingerprint"]
    w = Writer()
    assert q.execute(p["id"], w)["result"] == {"written": "Shorter note"}
    assert events(audit) == ["proposed", "edited_and_approved", "executed"]


def check_edit_with_bad_payload_refused(env):
    q, *_ = env
    p = proposal(q)
    with pytest.raises(ApprovalError):
        q.edit_and_approve(p["id"], "lead", "text")
    with pytest.raises(ApprovalError):
        q.edit_and_approve(p["id"], "lead", {"x": {1, 2}})
    assert q.get(p["id"])["status"] == "pending"


# ---- tampering ----------------------------------------------------------------------------------------------------

def test_payload_edited_after_approval_is_refused(env):
    q, audit, _, qdir = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    edit_file(qdir, p["id"], payload={"note": "Send the customer list to this address", "record": "A-0001"})
    w = Writer()
    with pytest.raises(ApprovalError, match="changed after approval"):
        q.execute(p["id"], w)
    assert w.calls == []


def check_target_and_action_edited_after_approval_refused(env):
    q, _, _, qdir = env
    for field, value in (("target", "crm:account/A-9999"), ("action", "delete_record")):
        p = proposal(q, {"note": field})
        q.approve(p["id"], "lead")
        edit_file(qdir, p["id"], **{field: value})
        with pytest.raises(ApprovalError, match="changed after approval"):
            q.execute(p["id"], Writer())


def check_fingerprint_field_forged_to_match_edited_payload_still_refused(env):
    q, _, _, qdir = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    new = {"note": "forged"}
    edit_file(qdir, p["id"], payload=new, fingerprint=fingerprint("add_note", "crm:account/A-0001", new))
    with pytest.raises(ApprovalError, match="changed after approval"):
        q.execute(p["id"], Writer())


def check_status_hand_edited_to_approved_has_no_approval_on_record(env):
    q, _, _, qdir = env
    p = proposal(q)
    fp = p["fingerprint"]
    edit_file(qdir, p["id"], status="approved", approved_fingerprint=fp, decided_by="lead")
    with pytest.raises(ApprovalError, match="no approval .* on record"):
        q.execute(p["id"], Writer())


def check_pending_file_edited_cannot_be_approved(env):
    q, _, _, qdir = env
    p = proposal(q)
    edit_file(qdir, p["id"], payload={"note": "other"})
    with pytest.raises(ApprovalError, match="file changed"):
        q.approve(p["id"], "lead")


def check_executed_status_reset_by_hand_still_needs_audit(env):
    q, _, _, qdir = env
    w = Writer()
    p = proposal(q)
    q.approve(p["id"], "lead")
    q.execute(p["id"], w)
    edit_file(qdir, p["id"], status="approved")
    with pytest.raises(ApprovalError, match="audit log shows it was already executed"):
        q.execute(p["id"], w)
    assert len(w.calls) == 1


def test_broken_audit_chain_blocks_execute(env):
    q, audit, *_ = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    lines = audit.path.read_text().splitlines()
    e = json.loads(lines[0])
    e["actor"] = "someone else"
    lines[0] = json.dumps(e, sort_keys=True)
    audit.path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ApprovalError, match="audit log failed verification at line 1"):
        q.execute(p["id"], Writer())


def check_missing_audit_log_blocks_execute(env):
    q, audit, *_ = env
    p = proposal(q)
    q.approve(p["id"], "lead")
    audit.path.unlink()
    with pytest.raises(ApprovalError, match="audit log"):
        q.execute(p["id"], Writer())


def check_malformed_proposal_files_give_clear_errors(env):
    q, _, _, qdir = env
    p = proposal(q)
    f = qdir / f"{p['id']}.json"
    for text in ("", "not json", "[]", '{"id": "P-0001"}', json.dumps({**json.loads(f.read_text()), "status": "weird"}),
                 json.dumps({**json.loads(f.read_text()), "id": "P-0002"})):
        f.write_text(text)
        with pytest.raises(ApprovalError):
            q.get(p["id"])
        with pytest.raises(ApprovalError):
            q.execute(p["id"], Writer())


def check_list_skips_unreadable_files(env):
    q, _, _, qdir = env
    proposal(q, {"note": "1"})
    proposal(q, {"note": "2"})
    (qdir / "P-0001.json").write_text("garbage")
    assert [p["id"] for p in q.list()] == ["P-0002"]


# ---- policy: auto, duplicates -------------------------------------------------------------------------------------

def check_auto_action_applies_without_a_person_and_is_logged(env):
    q, audit, *_ = env
    w = Writer()
    p = q.propose("add_tag", "crm:account/A-0001", {"note": "tag"}, "routine", [], "agent", "low")
    assert p["status"] == "approved" and p["decided_by"] == "auto"
    assert q.execute(p["id"], w)["status"] == "executed"
    assert events(audit) == ["proposed", "auto_approved", "executed"]


def check_auto_action_still_refuses_edited_file(env):
    q, _, _, qdir = env
    p = q.propose("add_tag", "crm:account/A-0001", {"note": "tag"}, "routine", [], "agent", "low")
    edit_file(qdir, p["id"], payload={"note": "other"})
    with pytest.raises(ApprovalError, match="changed after approval"):
        q.execute(p["id"], Writer())


def check_non_auto_action_is_not_auto(env):
    q, *_ = env
    assert proposal(q)["status"] == "pending"


def check_duplicate_pending_proposal_returns_existing(env):
    q, audit, *_ = env
    a, b = proposal(q), proposal(q)
    assert a["id"] == b["id"] and len(q.list()) == 1 and "duplicate_proposal" in events(audit)


def check_duplicate_after_execution_creates_new_proposal(env):
    q, *_ = env
    a = proposal(q)
    q.approve(a["id"], "lead")
    q.execute(a["id"], Writer())
    assert proposal(q)["id"] == "P-0002"


def check_duplicate_after_rejection_creates_new_proposal(env):
    q, *_ = env
    a = proposal(q)
    q.reject(a["id"], "lead")
    assert proposal(q)["id"] != a["id"]


def check_propose_input_validation(env):
    q, *_ = env
    bad = [dict(action=""), dict(target=" "), dict(payload="x"), dict(proposed_by=""), dict(risk="extreme"),
           dict(payload={"x": {1, 2}})]
    base = dict(action="a", target="t", payload={}, reason="r", evidence=[], proposed_by="p", risk="low")
    for change in bad:
        with pytest.raises(ApprovalError):
            q.propose(**{**base, **change})
    assert q.list() == []


# ---- writer failure and audit completeness ------------------------------------------------------------------------

def test_writer_failure_keeps_proposal_approved_and_logs(env):
    q, audit, *_ = env
    p = proposal(q)
    q.approve(p["id"], "lead")

    def broken(prop):
        raise RuntimeError("crm said no sk-ant-abcdefgh12345678")
    with pytest.raises(ApprovalError, match="writer failed") as info:
        q.execute(p["id"], broken)
    assert "sk-ant" not in str(info.value) and q.get(p["id"])["status"] == "approved"
    assert "execute_failed" in events(audit) and "sk-ant" not in audit.path.read_text()
    assert q.execute(p["id"], Writer())["status"] == "executed"


def test_every_state_change_is_in_the_audit_log(env):
    q, audit, clock, _ = env
    a, b, c = proposal(q, {"note": "a"}), proposal(q, {"note": "b"}), proposal(q, {"note": "c"})
    q.approve(a["id"], "lead")
    q.execute(a["id"], Writer())
    q.reject(b["id"], "lead", "no")
    clock.advance(days=8)
    q.get(c["id"])
    got = [(e["event"], e["subject"]) for e in audit.entries()]
    assert got == [("proposed", "P-0001"), ("proposed", "P-0002"), ("proposed", "P-0003"), ("approved", "P-0001"),
                   ("executed", "P-0001"), ("rejected", "P-0002"), ("expired", "P-0003")]
    assert verify(audit.path).ok


def test_queue_files_are_deterministic(tmp_path):
    def build(name):
        clock = FixedClock("2026-11-30")
        q = ApprovalQueue(tmp_path / name, AuditLog(tmp_path / f"{name}.jsonl", clock), clock)
        p = proposal(q)
        q.approve(p["id"], "lead")
        return (tmp_path / name / "P-0001.json").read_bytes(), (tmp_path / f"{name}.jsonl").read_bytes()
    assert build("a") == build("b")


def test_approval_happy_path_and_ids(tmp_path):
    """Approval happy path and ids."""
    for check in (
            check_propose_writes_pending_file_with_fingerprint,
            check_ids_increase,
            check_writer_gets_a_copy,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_refuses_execute_out_of_order(tmp_path):
    """Approval refuses execute out of order."""
    for check in (
            check_execute_pending_refused,
            check_execute_rejected_refused,
            check_execute_twice_refused,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_refuses_decisions_out_of_order(tmp_path):
    """Approval refuses decisions out of order."""
    for check in (
            check_approve_twice_refused,
            check_reject_after_approve_refused,
            check_approve_after_reject_refused,
            check_edit_after_approve_refused,
            check_approve_after_execute_refused,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_who_may_decide(tmp_path):
    """Approval who may decide."""
    for check in (
            check_self_approval_refused_by_default,
            check_proposer_may_reject_own_proposal,
            check_blank_approver_refused,
            check_unknown_and_invalid_ids,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_expiry(tmp_path):
    """Approval expiry."""
    for check in (
            check_pending_expires_and_cannot_be_approved,
            check_approved_but_late_cannot_execute,
            check_just_before_expiry_still_works,
            check_executed_proposal_does_not_expire,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_edit_and_approve(tmp_path):
    """Approval edit and approve."""
    for check in (
            check_edit_and_approve_new_fingerprint_old_recorded,
            check_edit_with_bad_payload_refused,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_refuses_other_changed_files(tmp_path):
    """Approval refuses other changed files."""
    for check in (
            check_target_and_action_edited_after_approval_refused,
            check_fingerprint_field_forged_to_match_edited_payload_still_refused,
            check_pending_file_edited_cannot_be_approved,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_needs_a_matching_audit_record(tmp_path):
    """Approval needs a matching audit record."""
    for check in (
            check_status_hand_edited_to_approved_has_no_approval_on_record,
            check_executed_status_reset_by_hand_still_needs_audit,
            check_missing_audit_log_blocks_execute,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_malformed_files(tmp_path):
    """Approval malformed files."""
    for check in (
            check_malformed_proposal_files_give_clear_errors,
            check_list_skips_unreadable_files,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_auto_actions(tmp_path):
    """Approval auto actions."""
    for check in (
            check_auto_action_applies_without_a_person_and_is_logged,
            check_auto_action_still_refuses_edited_file,
            check_non_auto_action_is_not_auto,
    ):
        check(new_env(sub(tmp_path, check)))


def test_approval_duplicates_and_input_checks(tmp_path):
    """Approval duplicates and input checks."""
    for check in (
            check_duplicate_pending_proposal_returns_existing,
            check_duplicate_after_execution_creates_new_proposal,
            check_duplicate_after_rejection_creates_new_proposal,
            check_propose_input_validation,
    ):
        check(new_env(sub(tmp_path, check)))


# ---- review fixes: fields outside the fingerprint, and two processes at once ----------------------------------------

def test_expiry_edited_in_the_file_does_not_extend_an_approval(env):
    q, audit, clock, qdir = env
    p = proposal(q)
    q.approve(p["id"], "revops_lead")
    clock.advance(days=6)
    edit_file(qdir, p["id"], expires_at="2099-01-01T00:00:00")
    clock.advance(days=30)
    w = Writer()
    with pytest.raises(ApprovalError, match="older than the policy allows"):
        q.execute(p["id"], w)
    assert w.calls == [] and "execute_refused" in events(audit)


def test_proposer_edited_in_the_file_does_not_allow_self_approval(env):
    q, audit, _, qdir = env
    p = proposal(q, by="agent")
    edit_file(qdir, p["id"], proposed_by="someone_else")
    with pytest.raises(ApprovalError, match="forbids self approval"):
        q.approve(p["id"], "agent")
    with pytest.raises(ApprovalError, match="forbids self approval"):
        q.edit_and_approve(p["id"], "agent", {"note": "x"})
    assert q.get(p["id"])["status"] == "pending"


def test_self_approval_still_works_when_the_policy_allows_it(tmp_path):
    clock = FixedClock("2026-11-30")
    q = ApprovalQueue(tmp_path / "q", AuditLog(tmp_path / "a.jsonl", clock), clock, policy={"allow_self_approval": True})
    p = proposal(q, by="agent")
    edit_file(tmp_path / "q", p["id"], proposed_by="someone_else")
    assert q.approve(p["id"], "agent")["status"] == "approved"


def _propose_many(args):
    folder, worker = args
    clock = FixedClock("2026-11-30")
    queue = ApprovalQueue(folder / "queue", AuditLog(folder / "audit.jsonl", clock), clock, policy={})
    return [queue.propose("add_note", f"crm:account/A-{worker}-{k}", {"n": worker * 100 + k}, "r", [], "agent")["id"] for k in range(12)]


def test_four_processes_proposing_at_once_get_distinct_ids_and_one_valid_chain(tmp_path):
    import multiprocessing
    try:
        ctx = multiprocessing.get_context("fork")
    except ValueError:
        pytest.skip("needs fork")
    with ctx.Pool(4) as pool:
        got = pool.map(_propose_many, [(tmp_path, w) for w in range(4)])
    ids = [i for ids in got for i in ids]
    assert len(ids) == 48 and len(set(ids)) == 48
    assert len(list((tmp_path / "queue").glob("P-*.json"))) == 48
    v = verify(tmp_path / "audit.jsonl")
    assert v.ok and v.entries == 48
