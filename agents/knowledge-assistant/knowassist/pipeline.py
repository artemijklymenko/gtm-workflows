"""The pipeline: documents and questions in, answers, gaps, weekly notes, approvals and the audit log out.

It reads inputs/ and the shared data only.
"""
import csv
import json
import shutil
from copy import deepcopy
from pathlib import Path

from agentkit.approval import ApprovalError, ApprovalQueue
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock
from agentkit.model import BaselineClient

from . import answer as ans
from . import notes as nt
from .assistant import Assistant, Budget
from .config import data_path
from .corpus import DocError, load_corpus
from .gaps import cluster_gaps
from .index import Index
from .match import Matcher, SharedDataError, load_shared
from .render import render_note

ANSWER_FIELDS = ["q_id", "asked_on", "question", "flagged", "status", "gap_kind", "n_sentences", "cited", "retrieved", "dropped", "reason"]


def baseline_client():
    return BaselineClient({"answer": ans.baseline_answer, "write_note": nt.baseline_write_note})


def read_questions(path):
    """Rows of the question log. Malformed rows and duplicate ids are skipped and listed with a reason."""
    path = Path(path)
    if not path.is_file():
        raise DocError(f"question log not found: {path}")
    rows, skipped, seen = [], [], set()
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "q_id" not in reader.fieldnames or "question" not in reader.fieldnames:
            raise DocError("question log needs the columns q_id and question")
        for line, row in enumerate(reader, start=2):
            qid = (row.get("q_id") or "").strip()
            if not qid or row.get("question") is None:
                skipped.append((line, "missing q_id or question"))
            elif qid in seen:
                skipped.append((line, f"duplicate q_id {qid}"))
            else:
                seen.add(qid)
                rows.append({"q_id": qid, "asked_on": (row.get("asked_on") or "").strip(), "question": row["question"]})
    return rows, skipped


def _write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields)
        w.writerows(rows)


def _clean_out(out):
    for name in ("audit.jsonl", "notes", "queue", "sent"):
        p = out / name
        shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
    out.mkdir(parents=True, exist_ok=True)


def editor_edit(payload):
    """The stand-in editor: keep the two best deals per rep for each change, and say so."""
    new = deepcopy(payload)
    for item in new["items"]:
        for m in item["owners"].values():
            m["deals"] = m["deals"][:2]
    new["editor_note"] = "Trimmed to two deals per rep by the editor."
    new["body_md"] = render_note(new)
    return new


def build_week(week, index, matcher, client, cfg, budget, reps):
    lo, hi = nt.week_bounds(week)
    items = []
    for ch in nt.week_changes(index, week):
        passages = [index.by_id[pid] for pid in ch["allowed"]]
        problems, note = [], None
        if not budget.can_call():
            problems.append(f"not drafted: {budget.reason()}")
        else:
            res = client.run(step="write_note", system=nt.system_prompt(), user=nt.build_user(ch, passages), schema=nt.NOTE_SCHEMA,
                             max_output_tokens=700, payload={"change": ch, "passages": passages})
            budget.charge(res)
            if res.ok:
                note, problems = res.data, nt.check_note(res.data, ch, index.by_id)
            else:
                problems.append(f"model step failed: {res.failure}")
        if note is None:
            note = {p: {"text": "Not drafted.", "cite": ch["id"], "quote": ""} for p in nt.PARTS}
            note["change_id"] = ch["id"]
        owners = matcher.match(ch, hi) if matcher else {}
        items.append({"change": {k: ch[k] for k in ("id", "kind", "date", "title", "capability", "tiers", "requirement", "segments", "guide")},
                      "note": note, "problems": problems, "owners": owners})
    return items


def run_pipeline(cfg, build_dir, out_dir, client=None, budget=None, say=print):
    """Run everything. Returns a summary dict. Raises DocError only when the inputs cannot be read at all."""
    build_dir, out = Path(build_dir), Path(out_dir)
    client = client or baseline_client()
    budget = budget or Budget(cfg["budget"]["max_model_calls_per_run"], cfg["budget"]["max_output_tokens_per_run"], cfg["budget"]["tokens_per_char_estimate"])
    _clean_out(out)
    docs, bad = load_corpus(build_dir / "inputs" / "docs")
    index = Index(docs, cfg)
    _write_csv(out / "quarantine.csv", ["file", "reason"], bad)
    _write_csv(out / "passages.csv", ["passage_id", "doc_id", "status", "superseded_by", "effective_date", "area", "words"],
               [[p["id"], p["doc_id"], p["status"], p["superseded_by"], p["effective_date"], p["area"], len(p["text"].split())] for p in index.passages])
    _write_csv(out / "flags.csv", ["passage_id", "removed_line"], index.flags)
    questions, skipped = read_questions(build_dir / "inputs" / "questions_log.csv")
    clock = FixedClock(cfg["as_of"])
    audit = AuditLog(out / "audit.jsonl", clock)
    bot = Assistant(index, client, cfg, audit, budget)
    records = []
    for q in questions:
        records.append(bot.ask(q["q_id"], q["question"], q["asked_on"]))
        clock.advance(minutes=1)
    _write_csv(out / "answers.csv", ANSWER_FIELDS,
               [[r["q_id"], r["asked_on"], r["question"], str(bool(r["flagged"])).lower(), r["status"], r["gap_kind"], len(r["sentences"]),
                 ";".join(sorted({s["cite"] for s in r["sentences"]})), ";".join(c["id"] for c in r["retrieved"]), r["dropped"], r["reason"]] for r in records])
    gaps = cluster_gaps(records, index)
    _write_csv(out / "doc_gaps.csv", ["gap_id", "label", "questions", "first_asked", "last_asked", "examples"],
               [[g["gap_id"], g["label"], g["count"], g["first_asked"], g["last_asked"], " | ".join(g["examples"])] for g in gaps])
    summary = {"documents": len(docs), "quarantined_documents": len(bad), "passages": len(index.passages), "flagged_lines": len(index.flags),
               "questions": len(records), "skipped_question_rows": len(skipped), "gaps": gaps}
    for status in ("answered", "not_in_documents", "withheld", "routed_to_person", "not_run", "empty"):
        summary[status] = sum(1 for r in records if r["status"] == status)
    summary["flagged_questions"] = sum(1 for r in records if r["flagged"])
    summary["dropped_sentences"] = sum(r["dropped"] for r in records)
    summary["off_topic"] = sum(1 for r in records if r["status"] == "not_in_documents" and r["gap_kind"] == "off_topic")
    summary["gap_questions"] = sum(1 for r in records if r["status"] == "not_in_documents" and r["gap_kind"] == "gap")
    summary["records"] = records

    # ---- Part B ----
    queue = ApprovalQueue(out / "queue", audit, clock, policy={"expiry_days": cfg["approvals"]["expiry_days"]})
    try:
        matcher = Matcher(load_shared(data_path(cfg, "")), cfg)
        names = {r["rep_id"]: r["name"] for r in matcher.reps.values()}
        skipped_matching = ""
    except SharedDataError as e:
        matcher, names, skipped_matching = None, {}, str(e)
    notes_out = []
    for week in cfg["notes"]["weeks"]:
        items = build_week(week, index, matcher, client, cfg, budget, names)
        if not items:
            say(f"no changes in the week of {week}, no note written")
            continue
        payload = {"week": week, "title": f"What shipped: week of {week}", "status": "draft, waiting for the editor", "items": items, "owner_names": names,
                   "skipped": skipped_matching}
        payload["body_md"] = render_note(payload)
        stem = f"weekly-note-{week}"
        (out / "notes").mkdir(parents=True, exist_ok=True)
        (out / "notes" / f"{stem}.md").write_text(payload["body_md"], encoding="utf-8")
        (out / "notes" / f"{stem}.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        notes_out.append(payload)
    summary["notes"] = notes_out
    summary["approvals"] = run_approvals(notes_out, gaps, queue, audit, out, cfg)
    chain = verify(audit.path)
    summary["audit"] = {"ok": chain.ok, "entries": chain.entries, "reason": chain.reason}
    summary["budget"] = {"calls": budget.calls, "tokens": budget.tokens, "max_calls": budget.max_calls, "max_tokens": budget.max_tokens}
    return summary


def run_approvals(notes_out, gaps, queue, audit, out, cfg):
    """One proposal per note, plus a gap digest. The stand-in editor approves, edits, lets one go stale and rejects one."""
    ap = cfg["approvals"]
    rows = []

    def write(prop):
        p = prop["payload"]
        path = out / "sent" / f"{p['file']}"
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = f"Status: approved by {prop['decided_by']} on {str(prop['decided_at'])[:10]}, sent"
        body = p["body_md"].replace("Status: draft, waiting for the editor", stamp, 1)
        path.write_text(body, encoding="utf-8")
        return {"sent_file": f"sent/{p['file']}"}

    def row(prop, outcome):
        rows.append([prop["id"], prop["action"], prop["target"], prop["payload"].get("week", ""), prop["status"], prop["decided_by"] or "", prop["note"], outcome])

    for i, note in enumerate(notes_out):
        payload = {"week": note["week"], "file": f"weekly-note-{note['week']}.md", "title": note["title"], "items": note["items"], "owner_names": note["owner_names"],
                   "status": note["status"], "skipped": note["skipped"], "body_md": note["body_md"]}
        evidence = sorted({n["cite"] for it in note["items"] for n in (it["note"][p] for p in nt.PARTS)})
        prop = queue.propose("send_weekly_note", "team:sales (internal send)", payload, f"weekly note for the week of {note['week']}, {len(note['items'])} changes",
                             evidence, ap["proposer"], "medium")
        if i == 1:
            queue.edit_and_approve(prop["id"], ap["editor"], editor_edit(payload) | {"file": payload["file"]}, "trimmed the matched deals before sending")
            done = queue.execute(prop["id"], write)
            row(done, "sent after edit")
        elif i == 2:
            queue.approve(prop["id"], ap["editor"], "approved as drafted")
            path = queue._path(prop["id"])
            data = json.loads(path.read_text())
            data["payload"]["title"] += " (edited by hand after approval)"
            path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
            try:
                queue.execute(prop["id"], write)
                outcome = "sent"
            except ApprovalError as e:
                outcome = "refused: " + str(e).split(": ", 1)[1]
            row(queue.get(prop["id"]), outcome)
        else:
            queue.approve(prop["id"], ap["editor"], "read the note, agree")
            done = queue.execute(prop["id"], write)
            row(done, "sent")
    top = gaps[:5]
    digest = {"subject": "Documentation gaps from the question log", "file": "doc-gaps-digest.md",
              "body_md": "\n".join(["# Documentation gaps", ""] + [f"- {g['label']}: {g['count']} questions" for g in top]) + "\n",
              "week": ""}
    prop = queue.propose("send_gap_digest", "docs_owner (internal send)", digest, "top documentation gaps from the question log",
                         [g["label"] for g in top], ap["proposer"], "low")
    row(queue.reject(prop["id"], ap["docs_owner"], "gaps go into the monthly docs review instead of a separate send"), "not sent")
    _write_csv(out / "approvals.csv", ["proposal", "action", "target", "week", "status", "decided_by", "note", "outcome"], rows)
    return rows
