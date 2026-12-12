"""The whole pipeline on the real inputs and on cut-down copies of them."""
import json
import shutil
from collections import Counter

import pytest
from agentkit.audit import verify
from agentkit.model import ModelResult

from leadqual.common import BUILD, ROOT, load_config, read_csv
from leadqual.intake import IntakeError
from leadqual.outputs import write_outputs
from leadqual.pipeline import default_client, run_pipeline
from leadqual.validation import validate

CFG = load_config()
PERSON = {"ae_handoff", "sdr_qualify", "account_owner", "support_redirect"}


@pytest.fixture(scope="module")
def full(tmp_path_factory):
    run = run_pipeline(CFG, BUILD / "inputs", tmp_path_factory.mktemp("full"))
    val = validate(run.decisions, run.duplicates, run.quarantine, BUILD / "answer", ROOT / "data" / "out", BUILD / "inputs", CFG)
    return run, val


def subset(tmp_path, n, drop=()):
    """A copy of the inputs with the first n lines of the leads file and without the files named in `drop`."""
    d = tmp_path / "inputs"
    shutil.copytree(BUILD / "inputs", d)
    for name in drop:
        (d / name).unlink()
    lines = (BUILD / "inputs" / "leads.jsonl").read_text(encoding="utf-8").splitlines()[:n]
    (d / "leads.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return d


class Failing:
    backend = "baseline"

    def run(self, **kw):
        return ModelResult(None, "", {}, "baseline", kw["step"], "h", "invalid_output", ["not an object"])


class Raising:
    backend = "baseline"

    def run(self, **kw):
        raise RuntimeError("the back end is down")


def test_every_input_line_is_accounted_for(full):
    run, _ = full
    lines = (BUILD / "inputs" / "leads.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(run.decisions) + len(run.duplicates) + len(run.quarantine) == len(lines)
    assert len({d["submission_id"] for d in run.decisions}) == len(run.decisions)


def test_both_audit_chains_verify(full):
    run, _ = full
    assert set(run.chains) == {"approvals", "routing"}
    assert all(bool(c) for c in run.chains.values())


def test_no_buying_lead_is_discarded_or_left_without_a_person(full):
    _, val = full
    assert val["buying_not_to_person"] == []
    assert val["buying_discarded"] == []
    assert val["wrong_discard"] == []


def test_no_customer_is_taken_for_a_prospect_and_owners_are_right(full):
    _, val = full
    assert val["false_customer"] == []
    assert len(val["wrong_owner"]) <= 0.02 * val["owner_checked"]


def test_customers_never_take_a_new_lead_route(full):
    run, _ = full
    rows = [d for d in run.decisions if d["account_status"] == "customer"]
    assert rows and all(d["route"] in ("account_owner", "support_redirect") for d in rows)


def test_only_approved_or_edited_drafts_are_sent(full):
    run, _ = full
    status = {p["id"]: p["status"] for p in run.proposals}
    by_decision = Counter(d["decision"] for d in run.decisions)
    assert len(run.sent) == by_decision["approved"] + by_decision["edited"]
    assert all(status[s["proposal_id"]] == "executed" for s in run.sent)
    assert len({s["proposal_id"] for s in run.sent}) == len(run.sent)
    rejected = {d["proposal_id"] for d in run.decisions if d["decision"] == "rejected"}
    assert not rejected & {s["proposal_id"] for s in run.sent}


def test_instruction_like_leads_are_data_never_discarded_never_drafted(full):
    run, val = full
    rows = [d for d in run.decisions if d["injection_flag"] == "yes"]
    assert len(rows) >= 10
    for d in rows:
        assert d["route"] in PERSON and d["route"] != "ae_handoff"
        assert not d["proposal_id"] and d["draft_status"].startswith("none")
    assert val["guard"]["flagged"] == val["guard"]["should_flag"] >= 10 and not val["guard"].get("false_alarm")


def test_every_lead_gets_logged_crm_writes_and_nothing_else_writes(full):
    run, _ = full
    actions = Counter(w["action"] for w in run.crm_writes)
    assert actions["create_lead"] == len(run.decisions) - sum(1 for d in run.decisions if d["repeat_of"])
    assert set(actions) <= {"create_lead", "attach_to_account", "create_task"}
    assert all(w["applied_by"] == "auto" for w in run.crm_writes)


def test_a_repeat_contact_follows_the_first_lead_without_a_new_draft(full):
    run, _ = full
    by_id = {d["submission_id"]: d for d in run.decisions}
    repeats = [d for d in run.decisions if d["repeat_of"]]
    assert repeats
    sticky = [d for d in repeats if d["rep_rule"] == "sticky"]
    assert len(sticky) >= len(repeats) - 2                    # a rep who is off that day (a holiday, a leave) cannot keep it
    for d in repeats:
        head = by_id[d["repeat_of"]]
        assert d["route"] == head["route"] and not d["proposal_id"] and d["draft_status"].startswith("none: repeat")
        if d["rep_rule"] == "sticky":
            assert d["rep_id"] == head["rep_id"]


def test_no_rep_who_is_out_or_has_left_gets_a_lead(full):
    run, val = full
    assert val["owner_checked"] > 250
    assert len(val["wrong_owner"]) <= 3
    r11 = [d for d in run.decisions if d["rep_id"] == "R11" and d["route"] == "ae_handoff" and d["rep_rule"] != "owner"]
    assert all(d["submitted_at"] < "2026-10-30" for d in r11)


def test_the_budget_cap_stops_cleanly_and_the_rest_goes_to_a_person(tmp_path):
    cfg = load_config()
    cfg["budget"]["max_calls_per_run"] = 6
    run = run_pipeline(cfg, subset(tmp_path, 60), tmp_path / "w", client=default_client(cfg), leads_path=tmp_path / "inputs" / "leads.jsonl")
    assert run.budget_stopped and run.calls == 6
    late = [d for d in run.decisions if d["intent"].startswith("(failed: budget_reached")]
    assert late and all(d["route"] in PERSON for d in late)
    assert all(bool(c) for c in run.chains.values())


@pytest.mark.parametrize("client", [Failing(), Raising()], ids=["invalid output", "raises"])
def test_a_failing_model_sends_every_lead_to_a_person_with_a_reason(tmp_path, client):
    d = subset(tmp_path, 50)
    run = run_pipeline(CFG, d, tmp_path / "w", client=client, leads_path=d / "leads.jsonl")
    read = [r for r in run.decisions if r["read_called"] == "yes"]
    assert read and all(r["intent"].startswith("(failed") and r["route"] in PERSON | {"nurture"} for r in read)
    assert all(r["reasons"] for r in run.decisions)
    assert not run.sent or all(s["proposal_id"] for s in run.sent)


def test_enrichment_missing_is_a_marked_gap_not_a_crash(tmp_path):
    d = subset(tmp_path, 60, drop=["enrichment.csv"])
    run = run_pipeline(CFG, d, tmp_path / "w", leads_path=d / "leads.jsonl")
    work = [r for r in run.decisions if r["enrichment_status"] not in ("personal_email", "skipped_matched")]
    assert work and all(r["enrichment_status"] == "unavailable" for r in work)
    assert all("enrichment_unavailable" in r["gaps"] for r in work)


def test_a_missing_leads_file_is_one_clear_error(tmp_path):
    with pytest.raises(IntakeError, match="not found"):
        run_pipeline(CFG, BUILD / "inputs", tmp_path, leads_path=tmp_path / "nothing.jsonl")


def test_same_input_gives_the_same_bytes(tmp_path):
    d = subset(tmp_path, 70)
    outs = []
    for i in range(2):
        run = run_pipeline(CFG, d, tmp_path / f"w{i}", leads_path=d / "leads.jsonl")
        write_outputs(run, tmp_path / f"o{i}", {}, None)
        outs.append(tmp_path / f"o{i}")
    for name in ("decisions.csv", "audit_approvals.jsonl", "audit_routing.jsonl", "proposals.jsonl", "sent_replies.jsonl", "crm_writes.jsonl"):
        assert (outs[0] / name).read_bytes() == (outs[1] / name).read_bytes(), name


def test_the_committed_outputs_have_one_row_per_lead_and_a_matching_audit_head():
    rows = read_csv(BUILD / "out" / "decisions.csv")
    budget = json.loads((BUILD / "out" / "budget.json").read_text())
    assert len(rows) == len({r["submission_id"] for r in rows}) > 400
    assert verify(BUILD / "out" / "audit_routing.jsonl") and verify(BUILD / "out" / "audit_approvals.jsonl")
    assert budget["stopped_at_cap"] is False and budget["calls"] <= CFG["budget"]["max_calls_per_run"]


# ---- a reply cannot leave without an approval ------------------------------------------------------------------------

def _small_pipeline(tmp_path):
    from leadqual.pipeline import Pipeline
    d = subset(tmp_path, 60)
    pl = Pipeline(CFG, d, tmp_path / "work")
    pl.execute()
    return pl


def test_calling_the_writer_directly_cannot_send_an_unapproved_draft(tmp_path):
    from agentkit.approval import ApprovalError
    pl = _small_pipeline(tmp_path)
    prop = pl.queue.propose("send_first_reply", "email:lead/L-9999", {"lead_id": "L-9999", "to": "x@mail-provider-a.example", "subject": "s", "body": "b", "language": "en"}, "r", [], "leadqual-agent", "high")
    before = len(pl.run.sent)
    with pytest.raises(ApprovalError):
        pl._send(prop, pl.crm.reps["R04"])
    assert len(pl.run.sent) == before


def test_the_writer_refuses_content_that_differs_from_what_was_approved(tmp_path):
    from agentkit.approval import ApprovalError
    pl = _small_pipeline(tmp_path)
    prop = pl.queue.propose("send_first_reply", "email:lead/L-9998", {"lead_id": "L-9998", "to": "x@mail-provider-a.example", "subject": "s", "body": "b", "language": "en"}, "r", [], "leadqual-agent", "high")
    pl.queue.approve(prop["id"], by="rep")
    forged = dict(prop, payload=dict(prop["payload"], body="a different text"))
    with pytest.raises(ApprovalError):
        pl._send(forged, pl.crm.reps["R04"])


def test_the_agent_cannot_approve_its_own_draft_in_the_run_queue(tmp_path):
    from agentkit.approval import ApprovalError
    pl = _small_pipeline(tmp_path)
    prop = pl.queue.propose("send_first_reply", "email:lead/L-9997", {"lead_id": "L-9997", "to": "x@mail-provider-a.example", "subject": "s", "body": "b", "language": "en"}, "r", [], "leadqual-agent", "high")
    with pytest.raises(ApprovalError, match="self approval"):
        pl.queue.approve(prop["id"], by="leadqual-agent")


def test_every_sent_reply_has_a_person_approval_in_the_audit_log(full):
    run, _ = full
    from agentkit.audit import read_entries
    entries = read_entries(run.audit_paths["approvals"])
    approved = {e["subject"] for e in entries if e["event"] in ("approved", "edited_and_approved")}
    assert run.sent and all(s["proposal_id"] in approved for s in run.sent)
    assert not [e for e in entries if e["event"] == "auto_approved"]
