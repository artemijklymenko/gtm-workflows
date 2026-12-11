"""Writes the run to out/. Same input, same bytes."""
import csv
import json
import shutil
from collections import defaultdict
from pathlib import Path

from agentkit.guard import redact_contact_details

from .common import write_csv, write_jsonl

DECISION_FIELDS = ["lead_id", "submission_id", "lead_key", "submitted_at", "company", "repeat_of", "match_how", "match_confidence", "account_id", "account_status", "enrichment_status", "gaps",
                   "intent", "sender_kind", "language", "dropped_facts", "fit", "segment_id", "route", "rep_id", "rep_rule", "assign_reason", "reasons", "overrides", "injection_flag", "flags",
                   "draft_status", "proposal_id", "read_called", "draft_ready_at", "out_of_hours", "target_working_min", "delay_minutes", "first_touch_working_min", "decision", "decision_due_at",
                   "decided_at", "decision_note"]


def _digest(run, messages):
    by_day = defaultdict(list)
    for d in run.decisions:
        if d["route"] == "discard":
            by_day[d["submitted_at"][:10]].append(d)
    blocked = defaultdict(list)
    for d in run.decisions:
        if "dismiss_guard" in d["overrides"] or d["injection_flag"] == "yes":
            blocked[d["submitted_at"][:10]].append(d)
    lines = ["# Discard digest", "", "One section per day. Every discarded lead is listed with the reason, so a person can spot a wrong discard and reopen it in the CRM.",
             "Leads that a guard stopped from being discarded or nurtured, and leads with instruction-like text, are listed after each table: they went to a person.", ""]
    for day in sorted(set(by_day) | set(blocked)):
        lines += [f"## {day}", ""]
        if by_day.get(day):
            lines += ["| Lead | Company as typed | Read as | Reason | Words that decided it |", "| --- | --- | --- | --- | --- |"]
            for d in by_day[day]:
                q = redact_contact_details(messages.get(d["submission_id"], "")).replace("|", "/")[:90]
                lines.append(f"| {d['lead_id']} | {d['company'].replace('|', '/')} | {d['intent']}, {d['sender_kind']} | {d['reasons'].replace('|', ';')} | {q} |")
            lines.append("")
        if blocked.get(day):
            lines.append("Sent to a person instead of dismissed: " + "; ".join(f"{d['lead_id']} ({d['overrides'] or 'instruction-like text'})" for d in blocked[day]) + ".")
            lines.append("")
    total = sum(len(v) for v in by_day.values())
    lines += [f"Total discarded: {total}. Days with a discard: {len(by_day)}.", ""]
    return "\n".join(lines), total


def write_outputs(run, out_dir, messages, demo=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "decisions.csv", run.decisions, DECISION_FIELDS)
    write_jsonl(out / "proposals.jsonl", run.proposals)
    write_jsonl(out / "drafts_withheld.jsonl", [d for d in run.drafts if d["status"] == "withheld"])
    write_jsonl(out / "crm_writes.jsonl", run.crm_writes)
    write_jsonl(out / "sent_replies.jsonl", run.sent)
    write_csv(out / "quarantine.csv", run.quarantine, ["line_no", "submission_id", "reason", "excerpt"])
    write_csv(out / "duplicates.csv", run.duplicates, ["submission_id", "duplicate_of", "lead_key", "submitted_at", "reason"])
    for name, path in run.audit_paths.items():
        shutil.copyfile(path, out / f"audit_{name}.jsonl")
    text, total = _digest(run, messages)
    (out / "discard_digest.md").write_text(text, encoding="utf-8")
    (out / "budget.json").write_text(json.dumps({"calls": run.calls, "output_tokens": run.output_tokens, "backend": run.backend, "stopped_at_cap": run.budget_stopped,
                                                 "audit_heads": run.audit_heads}, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if demo is not None:
        (out / "approval_demo.json").write_text(json.dumps(demo, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return total
