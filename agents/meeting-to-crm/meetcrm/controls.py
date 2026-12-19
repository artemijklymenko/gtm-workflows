"""A small, fixed demonstration of the approval gate on four close date proposals, run on its own queue.

One is approved, one rejected, one edited then approved, and one is approved and then has its file changed, so the
write is refused. The audit log of the demo is checked at the end.
"""
import json
from pathlib import Path

from agentkit.approval import ApprovalError, ApprovalQueue
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock

from .crm import CrmStandIn

ROWS = [{"deal_id": f"D9000{i}", "account_id": f"A900{i}", "account_name": f"Demo Account {i}", "owner_ae_id": "R04", "stage": "Proposal",
         "forecast_category": "Pipeline", "amount_eur": "50000", "seats": "100", "close_date": "2026-12-15", "next_step": "", "next_step_date": "",
         "last_meeting_date": "2026-11-01", "stakeholders": "", "competitor": "", "risks": ""} for i in range(1, 5)]


def run_controls_demo(work_dir, as_of):
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    for f in work.glob("**/*"):
        if f.is_file():
            f.unlink()
    clock = FixedClock(as_of)
    audit = AuditLog(work / "audit.jsonl", clock)
    queue = ApprovalQueue(work / "queue", audit, clock, policy={"expiry_days": 7})
    crm = CrmStandIn(ROWS, clock, queue)
    ids = []
    for i, r in enumerate(ROWS, start=1):
        p = {"deal_id": r["deal_id"], "note_id": f"N-9{i}", "old": "2026-12-15", "new": "2027-01-29", "basis": "stated", "quote": "They expect to sign by 29 January."}
        ids.append(queue.propose("crm_update_close_date", f"crm:deal/{r['deal_id']}", p, "demo", [p["quote"]], "agent:meeting-to-crm", "medium")["id"])
    out = {}
    queue.approve(ids[0], by="deal owner", note="matches the note")
    out["approved"] = queue.execute(ids[0], crm.write, by="deal owner")["status"]
    queue.reject(ids[1], by="deal owner", note="the buyer meant the budget date, not signature")
    out["rejected"] = queue.get(ids[1])["status"]
    queue.edit_and_approve(ids[2], by="deal owner", new_payload={**queue.get(ids[2])["payload"], "new": "2027-02-26"}, note="the note says end of February")
    out["edited"] = queue.execute(ids[2], crm.write, by="deal owner")["status"]
    queue.approve(ids[3], by="deal owner")
    path = work / "queue" / f"{ids[3]}.json"
    data = json.loads(path.read_text())
    data["payload"]["new"] = "2026-12-01"                      # someone edits the approved file
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    try:
        queue.execute(ids[3], crm.write, by="system")
        out["tampered"] = "executed"
    except ApprovalError as e:
        out["tampered"] = "refused"
        out["tampered_reason"] = str(e).split(": ", 1)[1]
    out["close_dates"] = {r["deal_id"]: crm.deals[r["deal_id"]]["close_date"] for r in ROWS}
    v = verify(audit.path)
    out["audit_ok"], out["audit_entries"] = v.ok, v.entries
    out["proposal_ids"] = ids
    return out
