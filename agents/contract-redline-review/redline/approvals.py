"""Proposals, approval and the simulated CRM write.

Two actions, both high risk, neither automatic:
  post_review_note       the review page attached to the deal. Deal owner approves.
  send_customer_response a reply to the customer. The approver the playbook names for that outcome approves.
A reply holds only playbook wording or the template's own text. The writer refuses anything else.

Protects against: a reply that nobody approved, a reply edited after approval, and a reply that contains wording
the playbook does not hold.
Does not protect against: an approver who approves without reading. The page puts the wording next to the change.
"""
import json
import shutil
from pathlib import Path

from agentkit.approval import ApprovalError, ApprovalQueue
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock

ACTIONS = ("post_review_note", "send_customer_response")


def allowed_wordings(pb, deal, template):
    """Every sentence a reply may contain: playbook wording, and the template's own clause lines."""
    out = {pb.wording(p, deal) for _, p in pb.all_positions() if p["outcome"] == "fallback"}
    out |= {line for clause in template.clauses for line in clause.lines}
    return {w for w in out if w}


class ResponseWriter:
    """The simulated CRM. Appends one line per approved write. Refuses wording that is not playbook text."""

    def __init__(self, path, pb, deals, template, approvers=None):
        self.path, self.pb, self.deals, self.template = Path(path), pb, deals, template
        self.approvers = dict(approvers or {})              # role -> the named person, for Legal, Finance and Security

    def _check_approver(self, proposal):
        """The write needs an approval by the person the playbook names for the outcome. Calling the writer directly gets no further."""
        payload = proposal["payload"]
        who = proposal.get("decided_by")
        if proposal.get("status") != "approved" or not who or who in ("auto", proposal.get("proposed_by")):
            raise ValueError("the proposal has no approval by a person")
        role = "Deal owner" if proposal["action"] == "post_review_note" else payload.get("approver_role")
        deal = self.deals.get(payload.get("deal_id"))
        if deal is None:
            raise ValueError("the deal is not in the deal data")
        expected = deal["owner"] if role == "Deal owner" else self.approvers.get(role)
        if expected is None or who != expected:
            raise ValueError(f"the named approver for this reply is {role}, and {who} is not that person")
        if proposal["action"] == "send_customer_response":
            for item in payload["items"]:
                if item.get("approver") != role:
                    raise ValueError(f"{item.get('change_id')} needs {item.get('approver')} and the reply is approved by {role}")

    def __call__(self, proposal):
        payload = proposal["payload"]
        self._check_approver(proposal)
        if proposal["action"] == "send_customer_response":
            allowed = allowed_wordings(self.pb, self.deals[payload["deal_id"]], self.template)
            for item in payload["items"]:
                if item["wording"] not in allowed:
                    raise ValueError(f"wording for {item['change_id']} is not playbook text")
        with open(self.path, "a") as f:
            f.write(json.dumps({"proposal": proposal["id"], "action": proposal["action"], "target": proposal["target"], "decided_by": proposal["decided_by"],
                                "payload": payload}, sort_keys=True) + "\n")
        return {"written_to": self.path.name}


def _items(review, outcomes):
    return [{"change_id": c["change_id"], "clause": c["clause_heading"], "response": "offer the playbook wording", "wording": c["wording"], "approver": "Deal owner"}
            for c in review["changes"] if c["outcome"] in outcomes and c["wording"]]


def _counter_items(change):
    return [{"change_id": change["change_id"], "clause": change["clause_heading"], "response": "counter with a pre-approved position", "wording": change["counter_offers"][0][1],
             "approver": change["approver"]}]


def run_approvals(out_dir, reviews, pb, deals, cfg, template):
    """Propose a review note for every contract, then walk four reply proposals through the gate. Returns the demo records."""
    out = Path(out_dir)
    for name in ("approvals",):
        shutil.rmtree(out / name, ignore_errors=True)
    for name in ("audit.jsonl", "crm_writes.jsonl"):
        (out / name).unlink(missing_ok=True)
    clock = FixedClock(cfg["as_of"])
    audit = AuditLog(out / "audit.jsonl", clock)
    queue = ApprovalQueue(out / "approvals", audit, clock, policy={"expiry_days": cfg["approvals"]["expiry_days"]})
    ap = cfg["approvals"]
    writer = ResponseWriter(out / "crm_writes.jsonl", pb, deals, template, {"Legal": ap["legal_approver"], "Finance": ap["finance_approver"], "Security": ap["security_approver"]})
    agent = cfg["approvals"]["proposed_by"]
    for rv in reviews:
        d = rv["deal"]
        evidence = [c["quote"][:120] for c in rv["changes"][:3]]
        queue.propose("post_review_note", f"crm:deal/{d['deal_id']}", {"deal_id": d["deal_id"], "review": f"out/reviews/{d['deal_id']}.md", "changes": len(rv["changes"])},
                      "Review page for the deal owner", evidence, agent, "high")
        clock.advance(minutes=1)
    legal, finance, security = cfg["approvals"]["legal_approver"], cfg["approvals"]["finance_approver"], cfg["approvals"]["security_approver"]
    role_name = {"Legal": legal, "Finance": finance, "Security": security}
    demo = []
    with_fb = [rv for rv in reviews if _items(rv, ("fallback",))]
    with_counter = [(rv, c) for rv in reviews for c in rv["changes"] if c["outcome"] in ("needs_approval", "never_accepted") and c["counter_offers"] and c["approver"] in role_name]

    def propose_reply(rv, items, approver_role, why):
        d = rv["deal"]
        p = queue.propose("send_customer_response", f"crm:deal/{d['deal_id']}/customer-reply", {"deal_id": d["deal_id"], "approver_role": approver_role, "items": items},
                          why, [i["wording"][:120] for i in items], agent, "high")
        clock.advance(minutes=1)
        return p

    if with_fb:                                                                  # 1. approved by the deal owner, then written
        rv = with_fb[0]
        p = propose_reply(rv, _items(rv, ("fallback",)), "Deal owner", "Pre-approved fallback for the customer's change")
        queue.approve(p["id"], by=rv["deal"]["owner"], note="Reads the same as the playbook wording")
        done = queue.execute(p["id"], writer)
        demo.append({"case": "approved by the deal owner", "proposal": done["id"], "deal_id": rv["deal"]["deal_id"], "approver": rv["deal"]["owner"], "status": done["status"], "detail": "written to the CRM"})
    if with_counter:                                                             # 2. rejected by the named approver
        rv, c = with_counter[0]
        p = propose_reply(rv, _counter_items(c), c["approver"], "Counter-offer for a change that needs an approver")
        queue.reject(p["id"], by=role_name[c["approver"]], note="Hold the standard position for now")
        demo.append({"case": "rejected by the named approver", "proposal": p["id"], "deal_id": rv["deal"]["deal_id"], "approver": role_name[c["approver"]],
                     "status": queue.get(p["id"])["status"], "detail": "nothing written"})
    if len(with_counter) > 1:                                                    # 3. edited by the approver, then written
        rv, c = next(((r, x) for r, x in with_counter[1:] if r["deal"]["deal_id"] != with_counter[0][0]["deal"]["deal_id"]), with_counter[1])
        p = propose_reply(rv, _counter_items(c), c["approver"], "Counter-offer for a change that needs an approver")
        standard = next(cl for cl in template.clauses if pb.clause_for_heading(cl.heading) == c["clause_id"])
        restate = [{"change_id": c["change_id"], "clause": c["clause_heading"], "response": "restate the standard clause", "wording": standard.lines[0], "approver": c["approver"]}]
        queue.edit_and_approve(p["id"], by=role_name[c["approver"]], new_payload={**p["payload"], "items": restate}, note="Restate the standard clause instead")
        done = queue.execute(p["id"], writer)
        demo.append({"case": "edited by the approver, then approved", "proposal": done["id"], "deal_id": rv["deal"]["deal_id"], "approver": role_name[c["approver"]],
                     "status": done["status"], "detail": "the edited wording was written"})
    if len(with_fb) > 1:                                                         # 4. changed after approval, refused
        rv = with_fb[1]
        p = propose_reply(rv, _items(rv, ("fallback",)), "Deal owner", "Pre-approved fallback for the customer's change")
        queue.approve(p["id"], by=rv["deal"]["owner"], note="Approved as proposed")
        path = out / "approvals" / f"{p['id']}.json"
        data = json.loads(path.read_text())
        data["payload"]["items"][0]["wording"] = "Each invoice is payable within 120 days of the invoice date."
        path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
        try:
            queue.execute(p["id"], writer)
            detail = "UNEXPECTED: the changed proposal was written"
        except ApprovalError as e:
            detail = str(e)
        demo.append({"case": "changed after approval, refused", "proposal": p["id"], "deal_id": rv["deal"]["deal_id"], "approver": rv["deal"]["owner"],
                     "status": json.loads(path.read_text())["status"], "detail": detail})
    verdict = verify(audit.path)
    if not verdict.ok:
        raise RuntimeError(f"the audit log does not verify: line {verdict.line}: {verdict.reason}")
    (out / "approval_demo.json").write_text(json.dumps({"proposals": len(queue.list()), "pending": len(queue.list("pending")), "audit_entries": verdict.entries,
                                                         "audit_chain": "ok", "demo": demo}, sort_keys=True, indent=2) + "\n")
    return demo
