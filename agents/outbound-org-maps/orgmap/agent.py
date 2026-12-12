"""The pipeline: load, clean, classify, map, check coverage, plan, draft, propose, approve, write, log.

Reads only the input files, the config and the shared segment names. It never reads the answer key or the eval cases.
"""
import json
import re
import shutil
from collections import Counter
from pathlib import Path

from agentkit.approval import ApprovalError, ApprovalQueue
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock
from agentkit.guard import clean_text, grounded
from agentkit.model import BaselineClient, RunStopped

from .budget import BudgetedClient
from .classify import Classifier, baseline_classify, strip_instruction
from .common import BUILD, as_of, load_config, read_csv, repo_root, write_csv, write_json, write_jsonl
from .coverage import coverage
from .draft import Drafter, baseline_draft, safe_signal
from .load import InputError, load_inputs
from .mapping import build_account_map
from .plan import entry_plan, signal_touches
from .render import render_map

COVERAGE_FIELDS = ["account_id", "segment_id", "contacts", "relevant_contacts", "threads", "found", "missing", "substituted", "full_committee", "single_threaded",
                   "unclear_contacts", "assistants", "backend_status"]
TOUCH_FIELDS = ["touch_id", "account_id", "kind", "seq", "contact_id", "target_contact_id", "target_role", "via_assistant", "planned_date", "signal_id",
                "uses_inferred_line", "status", "hold_reason", "draft_status", "proposal_id", "draft", "reason", "backend_status"]
CLASS_FIELDS = ["contact_id", "account_id", "title", "department", "function", "seniority", "role", "confidence", "status", "flagged", "reason"]


BASELINE_NOTE = ("Built on the rules baseline. It missed its declared bar for title classification (see reports/EVALS.md), "
                 "so the roles, gaps and plans here are not validated and a person checks them before use.")


def backend_note(backend):
    """The label every output carries. Only a back end that has not been scored against the bar is labelled as such."""
    return BASELINE_NOTE if backend == "baseline" else ""


def default_client():
    return BaselineClient({"classify_title": baseline_classify, "draft_outreach": baseline_draft})


def _reset(out):
    assert out.name == "out"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)


def _segment_names(root):
    return {r["segment_id"]: r["name"] for r in read_csv(root / "data" / "out" / "segments.csv")}


def run_pipeline(build=None, client=None, cfg=None, root=None, demo=True, use_inference=True, use_signals=True, write=True):
    """Runs everything and writes out/. Returns a result dict. `use_inference` and `use_signals` exist for the cut-test."""
    build = Path(build or BUILD)
    cfg = cfg or load_config(build)
    root = Path(root) if root else repo_root(build)
    out = build / "out"
    if write:
        _reset(out)
    work = out if write else Path(__import__("tempfile").mkdtemp())
    clock = FixedClock(cfg["as_of"])
    audit = AuditLog(work / "audit.jsonl", clock)
    ap = cfg["approval"]
    if set(ap["auto_actions"]) & set(ap["approval_actions"]) or "release_outreach_draft" in ap["auto_actions"] or "release_outreach_draft" not in ap["approval_actions"]:
        raise InputError("config: release_outreach_draft must need approval and can never be auto-applied")
    queue = ApprovalQueue(work / "queue", audit, clock, policy={"auto": ap["auto_actions"], "expiry_days": ap["expiry_days"]})
    data = load_inputs(build, cfg)
    segs = _segment_names(root)
    budget = BudgetedClient(client or default_client(), cfg["budget"]["max_calls_per_run"], cfg["budget"]["max_output_tokens_per_run"])
    classifier = Classifier(budget, cfg["rules"]["confidence_floor"], cfg["rules"]["title_max_chars"])
    drafter = Drafter(budget, cfg["rules"]["draft_max_words"])
    note_on_backend = backend_note(budget.backend)
    audit.append("agent", "run_started", "outbound-org-maps", {"backend": budget.backend, "backend_note": note_on_backend, "as_of": cfg["as_of"], "contacts_loaded": len(data["contacts"]), "removed": len(data["removed"]),
                                                              "quarantined": len(data["quarantine"])})
    stopped = None
    cls_rows, by_acct = [], {}
    for c in data["contacts"]:
        if stopped:
            cls = {"function": "unknown", "seniority": "unknown", "role": "unclear", "confidence": 0.0, "reason": "run stopped at the call cap, a person must classify",
                   "status": "budget_stop", "flagged": False, "raw_role": "unclear", "quote": ""}
        else:
            try:
                cls = classifier.classify(c["title"], c["department"])
            except RunStopped as e:
                stopped = e.reason
                audit.append("agent", "run_stopped", "classification", {"reason": e.reason})
                cls = {"function": "unknown", "seniority": "unknown", "role": "unclear", "confidence": 0.0, "reason": "run stopped at the call cap, a person must classify",
                       "status": "budget_stop", "flagged": False, "raw_role": "unclear", "quote": ""}
        if cls["status"].startswith("failed") or cls["status"] in ("ungrounded", "budget_stop"):
            audit.append("agent", "routed_to_person", c["contact_id"], {"step": "classify_title", "why": cls["status"]})
        cls_rows.append({"contact_id": c["contact_id"], "account_id": c["account_id"], "title": strip_instruction(clean_text(c["title"], 120)), "department": strip_instruction(clean_text(c["department"], 60)),
                         "function": cls["function"], "seniority": cls["seniority"], "role": cls["role"], "confidence": cls["confidence"], "status": cls["status"],
                         "flagged": "true" if cls["flagged"] else "false", "reason": cls["reason"]})
        by_acct.setdefault(c["account_id"], []).append({**c, "title": strip_instruction(clean_text(c["title"], 120)), "department": strip_instruction(clean_text(c["department"], 60)), "cls": cls})

    removed_by_acct = {}
    for r in data["removed"]:
        removed_by_acct.setdefault(r["account_id"], Counter())[r["reason"]] += 1
    sig_by_acct = {}
    for s in data["signals"] if use_signals else []:
        sig_by_acct.setdefault(s["account_id"], []).append(s)
    notes, tasks, outbox = {}, {}, {}
    cov_rows, touch_rows, sig_outcomes, maps = [], [], [], {}
    draft_stats = Counter()
    evidence_dropped = 0

    def note_writer(p):
        notes[p["id"]] = {"proposal": p["id"], "account_id": p["payload"]["account_id"], "text": p["payload"]["text"], "map_file": p["payload"]["map_file"]}
        return {"note": p["id"]}

    def task_writer(p):
        tasks[p["id"]] = {"proposal": p["id"], **p["payload"]}
        return {"task": p["id"]}

    def outbox_writer(p):
        outbox[p["id"]] = {"proposal": p["id"], **p["payload"]}
        return {"outbox": p["id"]}

    draft_proposals = []
    for acct in sorted(data["targets"], key=lambda a: a["account_id"]):
        aid = acct["account_id"]
        people = by_acct.get(aid, [])
        amap = build_account_map(aid, people, use_inference=use_inference)
        maps[aid] = amap
        cov = coverage(acct, amap, cfg)
        steps, skipped = entry_plan(acct, amap, cfg, use_inference)
        sig_touches, outcomes = signal_touches(acct, amap, steps, sig_by_acct.get(aid, []), cfg) if steps or sig_by_acct.get(aid) else ([], [])
        if not people:
            skipped = [{"role": "all", "reason": "no contacts left in the directory after cleaning"}]
        touches = steps + sig_touches
        sigs = {s["signal_id"]: s for s in sig_by_acct.get(aid, [])}
        rows = []
        manual = []
        for i, t in enumerate(touches, 1):
            row = {"touch_id": f"{aid}-T{i}", "account_id": aid, "kind": t["kind"], "seq": t["seq"] or "", "contact_id": t["contact_id"], "target_contact_id": t["target_contact_id"],
                   "target_role": t["target_role"], "via_assistant": "true" if t["via_assistant"] else "false", "planned_date": t["planned_date"], "signal_id": t["signal_id"],
                   "uses_inferred_line": "true" if t["depends_on_inferred_line"] else "false", "status": "planned", "hold_reason": "", "draft_status": "not_drafted_yet",
                   "proposal_id": "", "draft": "", "reason": t["reason"]}
            wants_draft = t["kind"] == "signal" or t["seq"] == 1
            if wants_draft:
                sig = sigs.get(t["signal_id"])
                role = "executive_assistant" if t["via_assistant"] else t["target_role"]
                if stopped:
                    res = {"status": "budget_stop", "opener": "", "reason": "run stopped at the call cap", "problems": []}
                else:
                    try:
                        res = drafter.draft(role, segs[acct["segment_id"]], sig["signal_type"] if sig else "", sig["detail_clean"] if sig else "")
                    except RunStopped as e:
                        stopped = e.reason
                        audit.append("agent", "run_stopped", "drafting", {"reason": e.reason})
                        res = {"status": "budget_stop", "opener": "", "reason": "run stopped at the call cap", "problems": []}
                row["draft_status"] = res["status"]
                draft_stats[res["status"]] += 1
                if res["status"] == "drafted":
                    row["draft"] = res["opener"]
                    title = amap["nodes"][t["contact_id"]]["title"]
                    cands = [(title, title)]
                    if sig:
                        cands.append((safe_signal(sig["detail_clean"]), sig["detail"]))
                    evidence = [q for q, src in cands if q and grounded(q, src)]
                    evidence_dropped += sum(1 for q, src in cands if q and not grounded(q, src))
                    payload = {"account_id": aid, "touch_id": row["touch_id"], "contact_id": t["contact_id"], "target_role": t["target_role"], "via_assistant": t["via_assistant"],
                               "planned_date": t["planned_date"], "signal_id": t["signal_id"], "opener": res["opener"], "built_on": note_on_backend}
                    prop = queue.propose("release_outreach_draft", f"outbox:{aid}/{row['touch_id']}", payload, t["reason"], evidence, ap["proposed_by"], "high")
                    row["proposal_id"] = prop["id"]
                    draft_proposals.append(prop["id"])
                else:
                    manual.append({"touch_id": row["touch_id"], "why": res["reason"], "status": res["status"]})
                    audit.append("agent", "routed_to_person", row["touch_id"], {"step": "draft_outreach", "why": res["status"], "reason": res["reason"][:120]})
            rows.append(row)
        for o in outcomes:
            if o["status"] in ("held", "no_contact"):
                rows.append({"touch_id": f"{aid}-{o['signal_id']}", "account_id": aid, "kind": "signal", "seq": "", "contact_id": "", "target_contact_id": "", "target_role": "", "via_assistant": "false",
                             "planned_date": "", "signal_id": o["signal_id"], "uses_inferred_line": "false", "status": "held", "hold_reason": o["reason"], "draft_status": "not_drafted",
                             "proposal_id": "", "draft": "", "reason": ""})
        touch_rows += rows
        sig_outcomes += [{"signal_id": o["signal_id"], "account_id": aid, "outcome": o["status"], "reason": o["reason"]} for o in outcomes]
        flags = [f"Contact {r['contact_id']} has instruction-like text in the title or department. It was treated as data and a person should check it."
                 for r in cls_rows if r["account_id"] == aid and r["flagged"] == "true"]
        flags += [f"Contact {r['contact_id']} needs a person to classify it ({r['status']})." for r in cls_rows if r["account_id"] == aid and r["status"] in ("budget_stop",) or
                  (r["account_id"] == aid and r["status"].startswith("failed"))]
        rc = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(removed_by_acct.get(aid, {}).items()))
        map_file = f"out/maps/{aid}.md"
        if write:
            (out / "maps").mkdir(exist_ok=True)
            (out / "maps" / f"{aid}.md").write_text(render_map(acct, amap, cov, steps, skipped, outcomes, rc, cfg, flags, note_on_backend))
        cov_rows.append({"account_id": aid, "segment_id": acct["segment_id"], "contacts": cov["contacts"], "relevant_contacts": cov["relevant_contacts"], "threads": cov["threads"], "found": ";".join(cov["found"]),
                         "missing": ";".join(cov["missing"]), "substituted": ";".join(f"{k}<-{v}" for k, v in cov["substituted"].items()),
                         "full_committee": "true" if cov["full"] else "false", "single_threaded": "true" if cov["single_threaded"] else "false",
                         "unclear_contacts": cov["unclear_contacts"], "assistants": cov["assistants"]})
        gap = ("missing " + ", ".join(r.replace("_", " ") for r in cov["missing"])) if cov["missing"] else "no gap"
        text = (f"Org map for {acct['name']}: {cov['contacts']} contacts, {cov['relevant_contacts']} in a purchase role, {gap}"
                + (", single-threaded" if cov["single_threaded"] else "") + f". {len(steps)} planned touches. Details in {map_file}." + (f" {note_on_backend}" if note_on_backend else ""))
        n = queue.propose("write_account_note", f"crm:account/{aid}/note", {"account_id": aid, "text": text, "map_file": map_file}, "map and coverage written for the account",
                          [], ap["proposed_by"], "low")
        queue.execute(n["id"], note_writer)
        task = {"account_id": aid, "title": f"Outbound plan: {len(steps)} planned touches" + (f", {len(sig_touches)} signal touches" if sig_touches else ""),
                "steps": [{"seq": s["seq"], "date": s["planned_date"], "contact_id": s["contact_id"], "role": s["target_role"]} for s in steps],
                "signal_touches": [{"date": s["planned_date"], "contact_id": s["contact_id"], "signal_id": s["signal_id"]} for s in sig_touches],
                "manual_drafts": manual, "skipped_roles": skipped, "built_on": note_on_backend}
        tk = queue.propose("create_plan_task", f"crm:account/{aid}/task", task, "plan written for the account", [], ap["proposed_by"], "low")
        queue.execute(tk["id"], task_writer)

    demo_lines = []
    if demo and draft_proposals:
        demo_lines = _approval_demo(queue, audit, draft_proposals, ap, outbox_writer, work)
    chain = verify(audit.path)
    statuses = Counter(p["status"] for p in queue.list())
    summary = {"as_of": cfg["as_of"], "backend": budget.backend, "backend_note": note_on_backend, "accounts": len(data["targets"]), "contact_rows": data["counts"]["contact_rows"], "contacts_mapped": len(data["contacts"]),
               "removed": dict(sorted(Counter(r["reason"] for r in data["removed"]).items())), "quarantined": len(data["quarantine"]),
               "model_calls": budget.calls, "cache_hits": classifier.cache_hits, "output_tokens": budget.output_tokens, "stopped": stopped or "",
               "classification_status": dict(sorted(Counter(r["status"] for r in cls_rows).items())),
               "flagged_contacts": sum(1 for r in cls_rows if r["flagged"] == "true"), "flagged_signals": sum(1 for e in data["signal_log"] if e["flagged"]),
               "ungrounded_dropped": classifier.ungrounded + evidence_dropped, "drafts": dict(sorted(draft_stats.items())),
               "proposals": dict(sorted(statuses.items())), "notes_written": len(notes), "tasks_written": len(tasks), "outbox_written": len(outbox),
               "audit_entries": chain.entries, "audit_ok": bool(chain.ok), "audit_reason": chain.reason,
               "signals": dict(sorted(Counter(e["status"] for e in data["signal_log"]).items())),
               "signal_outcomes": dict(sorted(Counter(o["outcome"] for o in sig_outcomes).items()))}
    result = {"summary": summary, "maps": maps, "coverage": cov_rows, "touches": touch_rows, "classifications": cls_rows, "data": data, "demo": demo_lines,
              "notes": notes, "tasks": tasks, "outbox": outbox, "queue": queue, "audit": audit, "sig_outcomes": sig_outcomes}
    for row in cov_rows + touch_rows:
        row["backend_status"] = "rules baseline, below declared bar, unvalidated" if note_on_backend else ""
    if write:
        write_csv(out / "coverage.csv", COVERAGE_FIELDS, cov_rows)
        write_csv(out / "touch_plan.csv", TOUCH_FIELDS, touch_rows)
        write_csv(out / "classifications.csv", CLASS_FIELDS, cls_rows)
        write_csv(out / "removed_contacts.csv", ["contact_id", "account_id", "reason", "detail"], data["removed"])
        write_csv(out / "quarantine.csv", ["file", "line", "reason", "ref"], data["quarantine"])
        write_csv(out / "signals_log.csv", ["signal_id", "account_id", "signal_type", "signal_date", "status", "reason", "flagged"], data["signal_log"])
        write_jsonl(out / "crm" / "notes.jsonl", [notes[k] for k in sorted(notes)])
        write_jsonl(out / "crm" / "tasks.jsonl", [tasks[k] for k in sorted(tasks)])
        write_jsonl(out / "crm" / "outbox.jsonl", [outbox[k] for k in sorted(outbox)])
        write_json(out / "run_summary.json", summary)
        (out / "approval_demo.md").write_text("\n".join(demo_lines) + "\n" if demo_lines else "No drafts were proposed, so there is nothing to approve.\n")
    if not write:
        shutil.rmtree(work, ignore_errors=True)
    return result


def _approval_demo(queue, audit, pids, ap, writer, work):
    """Approve one draft, reject one, edit one then approve it, and show one refused after its content changed."""
    who, editor = ap["demo_reviewer"], ap["demo_editor"]
    lines = ["# Approval demo", "", "Every outreach draft is a proposal with risk high. These four show the gate. The rest stay pending for a person.", ""]
    lines.append(f"- Self approval is refused: {_try(lambda: queue.approve(pids[0], by=ap['proposed_by']))}")
    p = queue.approve(pids[0], by=who, note="reads well, signal is real")
    done = queue.execute(pids[0], writer)
    lines.append(f"- {pids[0]} approved by {who} and written to the outbox stand-in. Status {done['status']}.")
    if len(pids) > 1:
        queue.reject(pids[1], by=who, note="contact is better reached by the account executive")
        lines.append(f"- {pids[1]} rejected by {who}. Nothing was written. Status {queue.get(pids[1])['status']}.")
    if len(pids) > 2:
        prop = queue.get(pids[2])
        sentences = re.split(r"(?<=[.!?])\s+", prop["payload"]["opener"])
        kept = sentences[:-1] if sentences[-1].endswith("?") else sentences
        new = dict(prop["payload"], opener=" ".join(kept + ["Open to a short chat next week?"]))
        queue.edit_and_approve(pids[2], by=editor, new_payload=new, note="softer close")
        done = queue.execute(pids[2], writer)
        lines.append(f"- {pids[2]} edited then approved by {editor}. The edited text was written. Status {done['status']}. The edit is on the proposal as an old and a new fingerprint.")
    if len(pids) > 3:
        queue.approve(pids[3], by=who, note="approved, then the file changed")
        path = queue._path(pids[3])
        original = path.read_text()
        doc = json.loads(original)
        doc["payload"]["opener"] = "A different text that nobody approved."
        path.write_text(json.dumps(doc, indent=2, sort_keys=True))
        refused = _try(lambda: queue.execute(pids[3], writer))
        path.write_text(original)
        lines.append(f"- {pids[3]} approved, then its file was changed. Execute refused: {refused}. The file was put back, and the proposal is still approved and unwritten.")
    pending = sum(1 for x in queue.list("pending"))
    lines += ["", f"Proposals still pending a person: {pending}.", "", "Audit lines for these steps are in `out/audit.jsonl` (events approved, rejected, edited_and_approved, executed, execute_refused)."]
    return lines


def _try(fn):
    try:
        fn()
        return "it was not refused"
    except ApprovalError as e:
        return str(e)
