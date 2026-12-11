"""Runs both parts end to end: the onboarding check with its approvals, and the six monthly audits in sequence.

Reads inputs/ only. It never reads answer/ or evals/. Every write to the outside world (an applicant result, a partner
notice) goes through the approval queue and is logged in a hash-chained audit log.

Does not protect against: a person who approves without reading. The queue records who approved what and the exact text.
"""
import csv
import json
import shutil
from datetime import date
from pathlib import Path

from agentkit.approval import ApprovalError, ApprovalQueue
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock
from agentkit.model import BaselineClient

from .config import SetupError, customer_accounts, load_products, load_yaml, read_csv, write_csv
from .judge import STEP, baseline_judge, build_system
from .mechanical import Reference
from .monthly import Auditor, Desk, FINDING_FIELDS, QUESTION_FIELDS
from .onboarding import check_application, load_application, render_result
from .snapshots import MonthMissing, load_month


def _dates(row):
    from .textutil import parse_date
    return parse_date(row["valid_from"]), parse_date(row["valid_to"])


def load_reference(build):
    inputs = Path(build) / "inputs"
    rb = load_yaml(inputs / "rulebook.yaml", "rulebook.yaml")
    register, perms = {}, {}
    for r in read_csv(inputs / "certification_register.csv", "certification_register.csv"):
        register.setdefault(r["partner_id"], []).append(_dates(r))
    for r in read_csv(inputs / "reference_permissions.csv", "reference_permissions.csv"):
        a, b = _dates(r)
        perms.setdefault(r["partner_id"], []).append((r["account_id"], a, b))
    ref = Reference(load_products(), rb, register, perms, customer_accounts())
    partners = {r["partner_id"]: r for r in read_csv(inputs / "partners.csv", "partners.csv")}
    desk = Desk(read_csv(inputs / "reviewer_desk.csv", "reviewer_desk.csv"))
    return rb, ref, partners, desk


def baseline_client():
    return BaselineClient({STEP: baseline_judge})


def run_audit(cfg, build, out_dir, client=None):
    """Run every month in order. Returns the list of month summaries and the final state."""
    build, out = Path(build), Path(out_dir)
    rb, ref, partners, desk = load_reference(build)
    client = client or baseline_client()
    aud = Auditor(cfg, rb, ref, partners, client, build_system(rb), desk, out)
    quarantine, results = [], []
    for month in cfg["months"]:
        path = build / "inputs" / "snapshots" / f"{month}.jsonl"
        try:
            snap, bad, dupes = load_month(path)
        except MonthMissing as e:
            quarantine.append({"file": path.name, "line": "", "reason": str(e)})
            continue
        quarantine += bad
        st, open_list, resolved, questions, suppressed = aud.run_month(month, snap)
        st["quarantined_lines"], st["duplicate_pages"] = len(bad), dupes
        results.append({"month": month, "summary": st, "open": open_list, "resolved": resolved, "questions": questions})
    write_csv(out / "quarantine.csv", quarantine, ["file", "line", "reason"])
    write_csv(out / "state" / "allow_list.csv", [aud.state["allow"][k] for k in sorted(aud.state["allow"])], ["month", "key", "partner_id", "page", "rule_id", "quote"])
    register = {}
    for r in results:
        for f in r["open"] + r["resolved"]:
            register[f["id"]] = {**f, "month": r["month"]}
    write_csv(out / "state" / "findings_register.csv", [register[k] for k in sorted(register)], FINDING_FIELDS)
    (out / "state" / "months.json").write_text(json.dumps([r["summary"] for r in results], sort_keys=True, indent=1) + "\n")
    return results, aud


def run_onboarding(cfg, build, out_dir):
    build, out = Path(build), Path(out_dir) / "onboarding"
    rb = load_yaml(build / "inputs" / "rulebook.yaml", "rulebook.yaml")
    root = build / "inputs" / "applications"
    if not root.is_dir():
        raise SetupError("inputs/applications is missing")
    as_of = date.fromisoformat(cfg["as_of"])
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    clock = FixedClock(cfg["as_of"])
    audit = AuditLog(out / "audit.jsonl", clock)
    queue = ApprovalQueue(out / "queue", audit, clock, policy={"expiry_days": cfg["approvals"]["proposal_expiry_days"]})
    who, demo = cfg["approvals"], cfg["approvals"]["onboarding_demo"]
    rows, props = [], {}
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        res = check_application(folder.name, load_application(folder), rb, cfg, as_of)
        text = render_result(res, rb, cfg["as_of"])
        (out / f"{folder.name}.md").write_text(text, encoding="utf-8")
        evidence = [i["found"] for i in res["issues"] if i["found"]] or [p[1] for p in res["passed"]][:3]
        prop = queue.propose("send_onboarding_result", f"applicant:{folder.name}", {"applicant": folder.name, "result": res["status"], "text": text},
                             f"result for {folder.name}: {res['status']}", evidence, who["agent"], "high")
        props[folder.name] = prop["id"]
        rows.append({"applicant": folder.name, "entity": res["entity"], "result": res["status"], "issue_requirements": ";".join(i["req"] for i in res["issues"]),
                     "issue_kinds": ";".join(i["kind"] for i in res["issues"]), "proposal_id": prop["id"]})
    events = {}

    def send(p):
        path = Path(out_dir) / "outbox" / "onboarding" / f"{p['payload']['applicant']}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(p["payload"]["text"], encoding="utf-8")
        return {"file": path.name}
    for row in rows:
        a, pid = row["applicant"], row["proposal_id"]
        if a == demo["reject"]:
            queue.reject(pid, by=who["partner_manager"], note="hold: the applicant asked for a call before receiving the result")
            row.update(decision="rejected", sent="no", note="held for a call")
        elif a == demo["edit"]:
            prop = queue.get(pid)
            new = dict(prop["payload"], text=prop["payload"]["text"] + "\nA call with the partner manager about the missing reference is available on request.\n")
            queue.edit_and_approve(pid, by=who["partner_manager"], new_payload=new, note="added an offer of a call")
            queue.execute(pid, send, by=who["agent"])
            row.update(decision="edited and approved", sent="yes", note="line added by the partner manager")
        elif a == demo["tamper"]:
            queue.approve(pid, by=who["partner_manager"], note="text read")
            path = queue.dir / f"{pid}.json"
            data = json.loads(path.read_text())
            data["payload"]["text"] += "\nA line added to the file after approval.\n"
            path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
            try:
                queue.execute(pid, send, by=who["agent"])
                row.update(decision="approved", sent="yes", note="UNEXPECTED: the changed file was sent")
            except ApprovalError as e:
                events["tamper_refusal"] = str(e)
                row.update(decision="approved, then refused", sent="no", note="file changed after approval, not sent")
        else:
            queue.approve(pid, by=who["partner_manager"], note="text read")
            queue.execute(pid, send, by=who["agent"])
            row.update(decision="approved", sent="yes", note="")
    write_csv(out / "queue.csv", rows, ["applicant", "entity", "result", "issue_requirements", "issue_kinds", "proposal_id", "decision", "sent", "note"])
    return {"rows": rows, "events": events, "audit": verify(audit.path)}
