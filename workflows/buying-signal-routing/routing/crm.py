"""CRM-shaped output files: a task, a note on the account, and a signal log row for every signal.

Every file that carries a rep response (final_state, state, status or dismiss_reason) has a `simulated` column. The responses come
from a fixed-probability model, and no real rep saw an alert, so `simulated` is "true" on every row that has one and "false" on
a signal log row with no alert, which has no response at all.
"""
from datetime import timedelta

from .common import fmt_ts, write_csv

TASK_STATUS = {"acted": "completed", "dismissed": "cancelled", "expired": "cancelled"}

LOG_FIELDS = ["row_number", "signal_id", "arrived_at", "feed", "signal_type", "account_id", "match_status", "match_confidence",
              "final_stage", "reason_code", "score", "routed_to", "delivery", "alert_id", "final_state", "simulated"]
ALERT_FIELDS = ["alert_id", "signal_id", "account_id", "signal_type", "feed", "arrived_at", "owner", "routed_to", "routing_note",
                "delivery", "deliver_at", "score", "final_state", "dismiss_reason", "simulated"]
TASK_FIELDS = ["task_id", "alert_id", "account_id", "assigned_to", "created_at", "due_date", "subject", "status", "state", "simulated"]
NOTE_FIELDS = ["note_id", "account_id", "created_at", "author", "body"]
REJECT_FIELDS = ["row_number", "reason", "signal_id", "feed", "signal_type", "company_name", "domain", "event_at", "arrived_at", "detail"]
QUEUE_FIELDS = ["row_number", "signal_id", "feed", "company_name", "domain", "reason", "domain_account", "candidates"]
UNMATCHED_FIELDS = ["row_number", "signal_id", "feed", "company_name", "domain", "reason"]
UNROUTED_FIELDS = ["row_number", "signal_id", "account_id", "owner", "arrived_at"]


def write_outputs(result, ctx, cfg, out_dir):
    """Write every CRM-shaped file. Returns nothing. Text only, so two runs give identical bytes."""
    alerts = result["alerts"]
    final = {a["alert_id"]: a["final_state"] for a in alerts}
    log = []
    for d in result["decisions"]:
        log.append({"row_number": d["row"], "signal_id": d["signal_id"], "arrived_at": d["arrived_at"], "feed": d["feed"],
                    "signal_type": d["type"], "account_id": d["account_id"], "match_status": d["match_status"],
                    "match_confidence": d["match_confidence"], "final_stage": d["final_stage"], "reason_code": d["reason"],
                    "score": d["score"], "routed_to": d["receiver"], "delivery": d["delivery"], "alert_id": d["alert_id"],
                    "final_state": final.get(d["alert_id"], ""), "simulated": "true" if d["alert_id"] else "false"})
    write_csv(out_dir / "crm_signal_log.csv", LOG_FIELDS, log)
    arows, tasks, notes = [], [], []
    for i, a in enumerate(alerts, start=1):
        dismissed = [h[2] for h in a["history"] if h[0] == "dismissed"]
        arows.append({"alert_id": a["alert_id"], "signal_id": a["signal_id"], "account_id": a["account_id"], "signal_type": a["type"],
                      "feed": a["feed"], "arrived_at": fmt_ts(a["arrived_at"]), "owner": a["owner"], "routed_to": a["receiver"],
                      "routing_note": a["reason"], "delivery": a["delivery"], "deliver_at": fmt_ts(a["deliver_at"]) if a["deliver_at"] else "",
                      "score": a["score"]["score"], "final_state": a["final_state"], "dismiss_reason": dismissed[0] if dismissed else "", "simulated": "true"})
        start = a["deliver_at"] or a["arrived_at"]
        tasks.append({"task_id": f"T{i:06d}", "alert_id": a["alert_id"], "account_id": a["account_id"], "assigned_to": a["receiver"],
                      "created_at": fmt_ts(start), "due_date": (start + timedelta(days=cfg["outcomes"]["task_due_days"])).date().isoformat(),
                      "subject": f"{a['type']}: {ctx.accounts[a['account_id']]['name']}", "status": TASK_STATUS.get(a["final_state"], "open"),
                      "state": a["final_state"], "simulated": "true"})
        notes.append({"note_id": f"N{i:06d}", "account_id": a["account_id"], "created_at": fmt_ts(start), "author": "signal-router",
                      "body": a["text"].replace("\n", " / ")})
    write_csv(out_dir / "alerts.csv", ALERT_FIELDS, arows)
    write_csv(out_dir / "crm_tasks.csv", TASK_FIELDS, tasks)
    write_csv(out_dir / "crm_notes.csv", NOTE_FIELDS, notes)
    write_csv(out_dir / "rejects.csv", REJECT_FIELDS, result["rejects"])
    write_csv(out_dir / "needs_person_queue.csv", QUEUE_FIELDS, result["queue"])
    write_csv(out_dir / "unmatched.csv", UNMATCHED_FIELDS, result["unmatched"])
    write_csv(out_dir / "unrouted.csv", UNROUTED_FIELDS, result["unrouted"])
