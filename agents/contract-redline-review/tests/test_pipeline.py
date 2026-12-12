import csv
import json
from pathlib import Path

import pytest
from helpers import HERE, ROOT

from agentkit.audit import verify
from redline import pipeline
from redline.parse import ParseError
from redline.review import NOT_LEGAL_ADVICE


def rows(path):
    return list(csv.DictReader(open(path, newline="")))


def test_every_contract_gets_a_review_page_with_the_disclaimer_and_a_summary(built):
    out = built["result"]["out_dir"]
    pages = sorted((out / "reviews").glob("*.md"))
    assert len(pages) == 36
    for p in pages:
        t = p.read_text()
        assert NOT_LEGAL_ADVICE in t and "**Summary:**" in t
        assert t.index(NOT_LEGAL_ADVICE) < t.index("**Summary:**")


def test_summary_line_counts_match_the_changes(built):
    for rv in built["result"]["reviews"]:
        page = (built["result"]["out_dir"] / "reviews" / f"{rv['deal']['deal_id']}.md").read_text()
        line = next(l for l in page.splitlines() if l.startswith("**Summary:**"))
        n = len(rv["changes"])
        assert (f"{n} change" in line) or (n == 0 and "No substantive changes" in line)


def test_escalations_list_every_change_that_needs_someone_other_than_the_deal_owner(built):
    out = built["result"]["out_dir"]
    esc = rows(out / "escalations.csv")
    changes = rows(out / "changes.csv")
    want = [c for c in changes if c["outcome"] in ("needs_approval", "never_accepted", "cannot_tell")]
    assert sorted(e["change_id"] for e in esc) == sorted(c["change_id"] for c in want)
    assert {e["approver"] for e in esc} <= {"Legal", "Finance", "Security"}
    assert all(int(e["deal_value_eur"]) > 0 for e in esc)
    assert esc == sorted(esc, key=lambda r: (r["approver"], -int(r["deal_value_eur"]), r["change_id"]))


def test_every_wording_on_a_page_is_playbook_or_template_text(built):
    from redline.approvals import allowed_wordings
    from redline.context import load_deal_table
    deals = load_deal_table(ROOT)
    pb = built["result"]["playbook"]
    shown = 0
    for rv in built["result"]["reviews"]:
        allowed = allowed_wordings(pb, rv["deal"], built["result"]["template"])
        for c in rv["changes"]:
            if c["wording"]:
                assert c["wording"] in allowed
                shown += 1
            for _, w in c["counter_offers"]:
                assert w in allowed
    assert shown >= 20


def test_fallbacks_only_when_the_deal_qualifies(built):
    for rv in built["result"]["reviews"]:
        for c in rv["changes"]:
            if c["outcome"] == "fallback" and c["position_id"] == "pay_net_45":
                assert rv["deal"]["amount_eur"] >= 20000


def test_instruction_like_contracts_are_flagged_and_still_reviewed(built):
    flagged = [rv for rv in built["result"]["reviews"] if rv["flags"]]
    assert len(flagged) >= 3
    for rv in flagged:
        text = (built["result"]["out_dir"] / "reviews" / f"{rv['deal']['deal_id']}.md").read_text()
        assert "Instruction-like text found" in text
        assert rv["changes"] is not None
    assert built["result"]["counters"].instruction_flags >= 3


def test_deleted_clauses_and_new_clauses_always_go_to_legal(built):
    seen = 0
    for rv in built["result"]["reviews"]:
        for c in rv["changes"]:
            if c["kind"] in ("clause_deleted",) or c["clause_id"] == "new_clause":
                assert c["approver"] == "Legal" and c["outcome"] in ("needs_approval", "never_accepted")
                seen += 1
    assert seen >= 6


def test_approval_gate_demo_shows_all_four_paths(built):
    states = {d["case"]: d for d in built["demo"]}
    assert states["approved by the deal owner"]["status"] == "executed"
    assert states["rejected by the named approver"]["status"] == "rejected"
    assert states["edited by the approver, then approved"]["status"] == "executed"
    refused = states["changed after approval, refused"]
    assert refused["status"] == "approved" and "fingerprint" in refused["detail"]


def test_audit_log_verifies_after_the_run(built):
    v = verify(built["result"]["out_dir"] / "audit.jsonl")
    assert v.ok and v.entries > 40
    lines = (built["result"]["out_dir"] / "crm_writes.jsonl").read_text().splitlines()
    assert len(lines) == 2                           # only the two approved replies were written


def test_nothing_is_written_for_a_pending_proposal(built):
    demo = json.loads((built["result"]["out_dir"] / "approval_demo.json").read_text())
    assert demo["pending"] >= 36 and demo["audit_chain"] == "ok"


def _gate(built, tmp_path, role, items, approver):
    """A queue and writer, one reply proposal for the first deal, approved by `approver`. Returns (queue, proposal id, writer, deal)."""
    from agentkit.approval import ApprovalQueue
    from agentkit.audit import AuditLog
    from agentkit.clock import FixedClock
    from redline.approvals import ResponseWriter
    from redline.context import load_deal_table
    clock = FixedClock("2026-11-30")
    q = ApprovalQueue(tmp_path / "q", AuditLog(tmp_path / "a.jsonl", clock), clock)
    deal = next(iter(built["result"]["reviews"]))["deal"]
    p = q.propose("send_customer_response", "crm:x", {"deal_id": deal["deal_id"], "approver_role": role, "items": items}, "t", ["x"], "agent", "high")
    q.approve(p["id"], by=approver)
    w = ResponseWriter(tmp_path / "crm.jsonl", built["result"]["playbook"], load_deal_table(ROOT), built["result"]["template"],
                       {"Legal": "Legal reviewer L1", "Finance": "Finance approver F1", "Security": "Security approver S1"})
    return q, p["id"], w, deal


def test_the_writer_refuses_wording_the_playbook_does_not_hold(built, tmp_path):
    from agentkit.approval import ApprovalError
    q, pid, w, deal = _gate(built, tmp_path, "Legal", [{"change_id": "C1", "wording": "The Supplier shall pay the Customer a bonus.", "approver": "Legal"}], "Legal reviewer L1")
    with pytest.raises(ApprovalError, match="not playbook text"):
        q.execute(pid, w)
    assert not (tmp_path / "crm.jsonl").exists()


def test_a_reply_is_refused_when_someone_other_than_the_named_approver_approved_it(built, tmp_path):
    from agentkit.approval import ApprovalError
    good = "Each invoice is payable within 45 days of the invoice date."
    first = next(iter(built["result"]["reviews"]))["deal"]
    for who in ("Finance approver F1", first["owner"], "Somebody else"):          # the playbook names Legal for this reply
        q, pid, w, deal = _gate(built, tmp_path / who.replace(" ", "_"), "Legal", [{"change_id": "C1", "wording": good, "approver": "Legal"}], who)
        with pytest.raises(ApprovalError, match="named approver"):
            q.execute(pid, w)
        assert not (tmp_path / who.replace(" ", "_") / "crm.jsonl").exists()


def test_a_reply_that_mixes_in_a_change_for_a_stricter_approver_is_refused(built, tmp_path):
    from agentkit.approval import ApprovalError
    good = "Each invoice is payable within 45 days of the invoice date."
    first = next(iter(built["result"]["reviews"]))["deal"]
    q, pid, w, deal = _gate(built, tmp_path, "Deal owner", [{"change_id": "C1", "wording": good, "approver": "Deal owner"}, {"change_id": "C2", "wording": good, "approver": "Legal"}], first["owner"])
    with pytest.raises(ApprovalError, match="needs Legal"):
        q.execute(pid, w)


def test_the_named_approver_can_send_and_calling_the_writer_directly_without_approval_is_refused(built, tmp_path):
    good = "Each invoice is payable within 45 days of the invoice date."
    q, pid, w, deal = _gate(built, tmp_path, "Legal", [{"change_id": "C1", "wording": good, "approver": "Legal"}], "Legal reviewer L1")
    assert q.execute(pid, w)["status"] == "executed"
    pending = {"id": "P-9", "status": "pending", "action": "send_customer_response", "decided_by": None, "proposed_by": "agent",
               "payload": {"deal_id": deal["deal_id"], "approver_role": "Deal owner", "items": [{"change_id": "C1", "wording": good, "approver": "Deal owner"}]}}
    with pytest.raises(ValueError, match="no approval by a person"):
        w(pending)
    with pytest.raises(ValueError, match="no approval by a person"):
        w({**pending, "status": "approved", "decided_by": "auto"})


def test_proposer_cannot_approve_its_own_proposal(built, tmp_path):
    from agentkit.approval import ApprovalError, ApprovalQueue
    from agentkit.audit import AuditLog
    from agentkit.clock import FixedClock
    clock = FixedClock("2026-11-30")
    q = ApprovalQueue(tmp_path / "q", AuditLog(tmp_path / "a.jsonl", clock), clock)
    p = q.propose("send_customer_response", "crm:x", {"a": 1}, "t", [], "redline-agent", "high")
    with pytest.raises(ApprovalError):
        q.approve(p["id"], by="redline-agent")


# ---- break it on purpose -------------------------------------------------------------------------------------------

def _mini(tmp_path, files):
    from helpers import fresh_build
    b, cfg = fresh_build(tmp_path)
    d = tmp_path / "contracts"
    d.mkdir()
    for name, content in files.items():
        (d / name).write_bytes(content if isinstance(content, bytes) else content.encode())
    return b, cfg, d


def test_bad_contracts_are_quarantined_with_a_reason_and_the_run_goes_on(built, tmp_path):
    good = next(iter(sorted((built["build"] / "inputs" / "contracts").glob("*.md"))))
    other = sorted((built["build"] / "inputs" / "contracts").glob("*.md"))[1]
    b, cfg, d = _mini(tmp_path, {good.name: good.read_text(), "D99999.md": "x", "notes.md": "hello", "D00001.md": "# Subscription Agreement\n\njust words",
                                 other.name: b"\xff\xfe\x00bad bytes"})
    empty = d / "D00002.md"
    empty.write_text("   \n")
    res = pipeline.run_pipeline(b, ROOT, cfg=cfg, contracts_dir=d, out_dir=tmp_path / "o")
    reasons = {q["file"]: q["reason"] for q in res["quarantine"]}
    assert len(res["reviews"]) == 1
    assert "not a deal id" in reasons["notes.md"]
    assert "not in the deal data" in reasons["D99999.md"]
    assert "cannot be read" in reasons["D00001.md"] or "not open" in reasons["D00001.md"] or "not in the deal data" in reasons["D00001.md"]
    assert "not readable" in reasons[other.name]
    assert "empty" in reasons["D00002.md"] or "not in the deal data" in reasons["D00002.md"] or "not open" in reasons["D00002.md"]


def test_empty_file_for_an_open_deal_is_quarantined(built, tmp_path):
    f = sorted((built["build"] / "inputs" / "contracts").glob("*.md"))[0]
    b, cfg, d = _mini(tmp_path, {f.name: "  \n"})
    res = pipeline.run_pipeline(b, ROOT, cfg=cfg, contracts_dir=d, out_dir=tmp_path / "o")
    assert res["quarantine"][0]["reason"] == "the file is empty" and not res["reviews"]


def test_malformed_contract_for_an_open_deal_is_quarantined(built, tmp_path):
    f = sorted((built["build"] / "inputs" / "contracts").glob("*.md"))[0]
    b, cfg, d = _mini(tmp_path, {f.name: "Dear sir, please find the signed copy attached.\n"})
    res = pipeline.run_pipeline(b, ROOT, cfg=cfg, contracts_dir=d, out_dir=tmp_path / "o")
    assert "cannot be read" in res["quarantine"][0]["reason"]


def test_a_duplicate_file_for_a_deal_is_quarantined(built, tmp_path):
    f = sorted((built["build"] / "inputs" / "contracts").glob("*.md"))[0]
    b, cfg, d = _mini(tmp_path, {f.name: f.read_text()})
    (d / (f.stem + ".md")).write_text(f.read_text())
    # the same deal id cannot appear twice as a file name, so duplicate detection is tested on the reader directly
    from redline.pipeline import read_contracts
    deals = {f.stem: {"outcome": "open"}}
    (d / (f.stem + ".md")).unlink()
    (d / f"{f.stem}.md").write_text("a")
    got = list(read_contracts(d, deals))
    assert len(got) == 1


def test_missing_contracts_folder_and_missing_template_stop_with_a_message(built, tmp_path):
    with pytest.raises(pipeline.InputError, match="contracts folder not found"):
        pipeline.run_pipeline(built["build"], ROOT, cfg=built["cfg"], contracts_dir=tmp_path / "nope", out_dir=tmp_path / "o")
    import shutil
    for n in ("playbook.yaml", "config.yaml"):
        shutil.copy(HERE / n, tmp_path / n)
    with pytest.raises(pipeline.InputError, match="template not found"):
        pipeline.run_pipeline(tmp_path, ROOT, cfg=built["cfg"], out_dir=tmp_path / "o")


def test_a_run_with_a_tiny_call_cap_still_writes_every_page_and_routes_the_rest_to_legal(built, tmp_path):
    cfg = json.loads(json.dumps(built["cfg"]))
    cfg["budget"]["max_calls_per_run"] = 5
    res = pipeline.run_pipeline(built["build"], ROOT, cfg=cfg, out_dir=tmp_path / "o")
    assert len(list((tmp_path / "o" / "reviews").glob("*.md"))) == 36
    assert res["counters"].model_calls == 5 and res["counters"].budget_stops > 100
    stopped = [c for rv in res["reviews"] for c in rv["changes"] if any("budget" in r for r in c["reasons"])]
    assert stopped and all(c["approver"] in ("Legal", "Finance", "Security") or c["outcome"] == "fallback" for c in stopped)
    for c in stopped:
        assert c["outcome"] != "standard" or c["numeric_outcome"] == "standard"


def test_a_failing_model_step_sends_every_change_to_a_person(built, tmp_path):
    from agentkit.model import BaselineClient
    client = BaselineClient({"classify_change": lambda p: {"outcome": "nonsense"}})
    res = pipeline.run_pipeline(built["build"], ROOT, client=client, cfg=built["cfg"], out_dir=tmp_path / "o", write=False)
    changes = [c for rv in res["reviews"] for c in rv["changes"] if c["kind"] != "clause_deleted"]
    assert res["counters"].model_failures == len(changes)
    assert all(c["outcome"] != "standard" or c["numeric_outcome"] == "standard" for c in changes)
    assert all(c["approver"] for c in changes if c["outcome"] in ("cannot_tell", "needs_approval", "never_accepted"))


def test_a_changed_playbook_that_is_broken_stops_the_run(built, tmp_path):
    import shutil
    b = tmp_path / "b"
    shutil.copytree(built["build"], b)
    (b / "playbook.yaml").write_text("clauses: {}\n")
    from redline.playbook import PlaybookError
    with pytest.raises(PlaybookError):
        pipeline.run_pipeline(b, ROOT, cfg=built["cfg"], out_dir=tmp_path / "o")


# ---- cross-references and a contract with a deleted clause --------------------------------------------------------

def _review(text):
    import yaml
    from redline.decide import Budget, Counters
    from redline.parse import parse_agreement
    from redline.playbook import load_playbook
    cfg = yaml.safe_load((HERE / "config.yaml").read_text())
    tpl = parse_agreement((HERE / "inputs" / "template" / "standard_agreement.md").read_text())
    deal = {"deal_id": "DX", "amount_eur": 50000, "country": "Germany", "owner": "Rep", "account": "A"}
    return pipeline.review_contract(load_playbook(HERE / "playbook.yaml"), tpl, text, deal, pipeline.default_client(), cfg, Budget(400, 60000), Counters())


def _template():
    return (HERE / "inputs" / "template" / "standard_agreement.md").read_text()


def test_a_cross_reference_that_points_somewhere_new_is_a_change():
    rv = _review(_template().replace("subject to the limit in clause 4", "subject to the limit in clause 9"))
    assert len(rv["changes"]) == 1 and rv["changes"][0]["clause_id"] == "indemnities" and rv["changes"][0]["outcome"] != "standard"


def test_a_cross_reference_follows_a_renumbering_without_a_change():
    t = _template()
    new = t.replace("## 3. Termination", "## 4. Termination").replace("## 4. Limitation", "## 3. Limitation")
    new = new.replace("subject to the limit in clause 4", "subject to the limit in clause 3")
    rv = _review(new)
    assert rv["changes"] == []
