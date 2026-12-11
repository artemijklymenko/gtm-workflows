"""The approval gate on show: six small scenarios on a queue of their own, using real drafts from the run."""
import json
from pathlib import Path

from agentkit.approval import ApprovalError, ApprovalQueue
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock


def _try(fn):
    try:
        return "ok", fn()
    except ApprovalError as exc:
        return "refused", str(exc)


def run_demo(work_dir, start, drafts):
    """`drafts` is a list of at least four send_first_reply payloads. Returns {scenarios, chain_ok, entries}."""
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    log = work / "audit_demo.jsonl"
    log.unlink(missing_ok=True)
    qdir = work / "queue_demo"
    for f in qdir.glob("*.json") if qdir.is_dir() else []:
        f.unlink()
    clock = FixedClock(start)
    audit = AuditLog(log, clock)
    q = ApprovalQueue(qdir, audit, clock, policy={"auto": [], "expiry_days": 7})
    sent = []
    writer = lambda p: sent.append(p["payload"]["body"]) or {"sent": True}                     # noqa: E731
    new = lambda i, tag: q.propose("send_first_reply", f"email:demo/{tag}", dict(drafts[i], lead_id=f"DEMO-{tag}"), "demo", [], "leadqual-agent", "high")   # noqa: E731
    out = []

    p = new(0, "approve")
    q.approve(p["id"], by="Rep A")
    done = q.execute(p["id"], writer)
    out.append({"scenario": "approved, then sent", "proposal": p["id"], "result": done["status"], "detail": "sent exactly as drafted"})

    p = new(1, "reject")
    q.reject(p["id"], by="Rep B", note="not suitable")
    status, msg = _try(lambda: q.execute(p["id"], writer))
    out.append({"scenario": "rejected, never sent", "proposal": p["id"], "result": q.get(p["id"])["status"], "detail": msg if status == "refused" else "unexpected"})

    p = new(2, "edit")
    edited = dict(p["payload"], body=p["payload"]["body"] + "\nP.S. Added by the rep.")
    q.edit_and_approve(p["id"], by="Rep C", new_payload=edited, note="added a line")
    done = q.execute(p["id"], writer)
    out.append({"scenario": "edited by the rep, then sent", "proposal": p["id"], "result": done["status"], "detail": "the edited text was sent: " + str(sent[-1].endswith("Added by the rep.")).lower()})

    p = new(3, "tamper")
    q.approve(p["id"], by="Rep D")
    path = qdir / f"{p['id']}.json"
    data = json.loads(path.read_text())
    data["payload"]["body"] = data["payload"]["body"] + "\nThe first year is free."
    path.write_text(json.dumps(data))
    status, msg = _try(lambda: q.execute(p["id"], writer))
    out.append({"scenario": "changed after approval, refused", "proposal": p["id"], "result": status, "detail": msg})

    p = new(0, "self")
    status, msg = _try(lambda: q.approve(p["id"], by="leadqual-agent"))
    out.append({"scenario": "approved by the agent itself, refused", "proposal": p["id"], "result": status, "detail": msg})

    p = new(1, "late")
    clock.advance(days=8)
    status, msg = _try(lambda: q.approve(p["id"], by="Rep E"))
    out.append({"scenario": "approved after 7 days, refused", "proposal": p["id"], "result": status, "detail": msg})
    chain = verify(log)
    return {"scenarios": out, "chain_ok": bool(chain), "entries": chain.entries, "sent": len(sent)}
