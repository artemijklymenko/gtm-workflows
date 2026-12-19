"""Run statistics rolled up from the audit logs and approval queues of each agent.

The counts come from audit events. The share of proposals that people edited or rejected is the cheapest quality signal there is:
a proposal that a person has to change is a proposal the agent got wrong.
"""

OUTCOME_EVENTS = {
    "proposed": "proposed",
    "approved": "approved",
    "edited_and_approved": "edited",
    "rejected": "rejected",
    "expired": "expired",
    "auto_approved": "auto_approved",
    "crm_write": "crm_write",
    "executed": "executed",
    "execute_refused": "refused",
}
MODEL_FAILURE_EVENTS = ("model_failed", "model_failure", "routed_to_person_model_failure")


def agent_stats(ev):
    """Counts for one agent, from the audit logs it left behind. `logs` is how many logs were read."""
    totals = {v: 0 for v in OUTCOME_EVENTS.values()}
    failures = 0
    for log in ev["audit_logs"]:
        for event, n in log["events"].items():
            if event in OUTCOME_EVENTS:
                totals[OUTCOME_EVENTS[event]] += n
            if event in MODEL_FAILURE_EVENTS:
                failures += n
    decisions = totals["approved"] + totals["edited"] + totals["rejected"]
    changed = totals["edited"] + totals["rejected"]
    pending = sum(1 for p in ev["queue"] if p["status"] == "pending")
    budget = (ev["manifest"] or {}).get("budget") or ev["raw"].get("budget") or {}
    cap = budget.get("max_calls_per_run") if isinstance(budget, dict) else None
    return {
        "logs": len(ev["audit_logs"]),
        "proposed": totals["proposed"],
        "approved": totals["approved"],
        "edited": totals["edited"],
        "rejected": totals["rejected"],
        "expired": totals["expired"],
        "pending_in_queue": pending,
        "auto_applied": totals["auto_approved"] + totals["crm_write"],
        "executed": totals["executed"],
        "refused": totals["refused"],
        "decisions_by_people": decisions,
        "edited_or_rejected": changed,
        "edited_or_rejected_share": round(changed / decisions, 4) if decisions else None,
        "model_failures_routed_to_person": failures,
        "model_calls": ev["model_calls"],
        "model_calls_source": ev["model_calls_source"],
        "call_budget": cap if isinstance(cap, int) else None,
        "queue_files": len(ev["queue"]),
    }
