"""The workflow: match, extract, validate, route, propose, approve, write, log, then deal hygiene.

Reads only the inputs folder, the shared data and the config. It never reads answer/ or evals/. The deal owner is a
function passed in (`reviewer`), so a person, a simulation or nothing can sit in that seat.
"""
import csv
import hashlib
import heapq
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from agentkit.approval import ApprovalError, ApprovalQueue
from agentkit.audit import AuditLog
from agentkit.clock import FixedClock
from agentkit.guard import scan_output
from agentkit.model import CallCapReached, RunStopped

from .config import REPO_ROOT, as_of
from .crm import CrmStandIn
from .extract import clean_note, extract_update
from .matching import match_note
from .policy import action_name_for, auto_actions, decide, leaves_quarter
from .validate import validate_changes

AGENT = "agent:meeting-to-crm"
NOTE_COLS = ["note_id", "meeting_date", "deal_id", "reason", "detail"]


class PipelineInputError(Exception):
    """An input folder or file is missing or unreadable. The message says which."""


class BudgetedClient:
    """Wraps any model client and stops the run cleanly at the call or output-token cap from config."""

    def __init__(self, client, max_calls, max_output_tokens):
        self.client, self.max_calls, self.max_tokens = client, max_calls, max_output_tokens
        self.calls = self.tokens = 0
        self.backend = getattr(client, "backend", "?")

    def run(self, **kw):
        if self.calls >= self.max_calls:
            raise CallCapReached(f"call budget of {self.max_calls} reached")
        if self.tokens >= self.max_tokens:
            raise CallCapReached(f"output token budget of {self.max_tokens} reached")
        res = self.client.run(**kw)
        self.calls += 1
        self.tokens += int((res.usage or {}).get("output_tokens", 0))
        return res


def read_csv(path, what):
    p = Path(path)
    if not p.is_file():
        raise PipelineInputError(f"{what} not found: {p}")
    try:
        with open(p, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise PipelineInputError(f"{what} cannot be read: {type(e).__name__}")


def two_sentences(text, limit=400):
    import re
    parts = re.split(r"(?<=[.!?])\s+", " ".join(str(text or "").split()))
    return " ".join(parts[:2])[:limit].strip()


def set_time(clock, target):
    delta = target - clock.now()
    if delta.total_seconds() > 0:
        clock.advance(minutes=int(delta.total_seconds() // 60))


def card(prop):
    """The approval card as text: old value, new value and the evidence side by side."""
    p = prop["payload"]
    old, new = p.get("old", ""), p.get("new", p.get("text", p.get("category", "")))
    lines = [f"Deal {p['deal_id']}  {prop['action']}  [{prop['id']}]", f"  now:      {old}", f"  proposed: {new}", f"  basis:    {p.get('basis', 'stated')}",
             f"  evidence: \"{p.get('quote', '')}\" (note {p['note_id']}, meeting {p.get('meeting_date', '')})"]
    if p.get("manager_notify"):
        lines.append("  manager:  also told, the close date leaves the current quarter")
    if p.get("flagged_note"):
        lines.append("  warning:  the note contains instruction-like text")
    return "\n".join(lines)


class Run:
    """All the state of one run, kept together so a report can read it."""

    def __init__(self, cfg, out_dir, client, reviewer, data_dir):
        self.cfg, self.out, self.reviewer = cfg, Path(out_dir), reviewer
        self.as_of = as_of(cfg)
        self.clock = FixedClock(self.as_of - timedelta(days=80))
        self.audit = AuditLog(self.out / "audit.jsonl", self.clock)
        pol = {"auto": auto_actions(cfg), "expiry_days": cfg["policy"]["expiry_days"]}
        self.queue = ApprovalQueue(self.out / "queue", self.audit, self.clock, policy=pol)
        b = cfg["budget"]
        self.client = BudgetedClient(client, b["max_calls_per_run"], b["max_output_tokens_per_run"])
        reps = {r["rep_id"]: r for r in read_csv(Path(data_dir) / "reps.csv", "reps.csv")}
        self.reps = reps
        self.accounts = {r["account_id"]: r["name"] for r in read_csv(Path(data_dir) / "accounts.csv", "accounts.csv")}
        self.manual, self.dropped, self.skipped, self.notifications, self.failures, self.flagged_notes = [], [], [], [], [], []
        self.decisions = []                      # (proposal id, decision dict) as scheduled
        self.counts = Counter()
        self.seen_hash = {}
        self.events = []
        self.seq = 0
        self.crm = None
        self.stopped = ""

    def schedule(self, when, kind, data):
        self.seq += 1
        heapq.heappush(self.events, (when, self.seq, kind, data))

    def manual_item(self, row, reason, detail=""):
        self.manual.append({"note_id": row.get("note_id", ""), "meeting_date": row.get("meeting_date", ""), "deal_id": row.get("deal_id", ""), "reason": reason, "detail": detail})
        self.counts["manual:" + reason] += 1

    # ---- one note ---------------------------------------------------------------------------------------------------

    def process_note(self, row, text):
        cfg = self.cfg
        nid = row["note_id"]
        note = clean_note(text, cfg["notes"]["max_chars"])
        if not note:
            return self.manual_item(row, "empty_note")
        h = hashlib.sha256(note.encode("utf-8")).hexdigest()
        if h in self.seen_hash or nid in self.seen_hash.values():
            self.skipped.append({"note_id": nid, "meeting_date": row["meeting_date"], "deal_id": row.get("deal_id", ""), "reason": "duplicate_note",
                                 "detail": f"same text as {self.seen_hash.get(h, nid)}"})
            self.counts["skipped:duplicate_note"] += 1
            self.audit.append(AGENT, "note_skipped", nid, {"reason": "duplicate_note", "same_as": self.seen_hash.get(h, nid)})
            return
        m = match_note({"deal_id": row.get("deal_id", ""), "attendees": [a for a in row["attendees"].split(";") if a]}, self.crm.open_deals(), self.accounts)
        if m.status != "matched":
            self.audit.append(AGENT, "note_to_person", nid, {"reason": m.reason})
            return self.manual_item(row, m.reason, "no write was made")
        deal_id = m.deal_id
        meeting = date.fromisoformat(row["meeting_date"])
        deal = self.crm.view(deal_id)
        try:
            ex = extract_update(self.client, note, meeting.isoformat(), deal, cfg["notes"]["max_chars"], cfg["budget"]["max_output_tokens_per_call"])
        except CallCapReached as e:
            self.stopped = e.reason
            self.audit.append(AGENT, "run_stopped", nid, {"reason": e.reason})
            return "stop"
        self.seen_hash[h] = nid
        self.counts["model_calls"] += 1
        if not ex.ok:
            self.audit.append(AGENT, "note_to_person", nid, {"reason": ex.failure})
            return self.manual_item(row, "model_step_failed", f"{ex.failure}: {'; '.join(ex.errors)[:120]}")
        hits = scan_output(ex.data)
        if hits:
            self.audit.append(AGENT, "note_to_person", nid, {"reason": "output_flagged", "hits": hits[:3]})
            return self.manual_item(row, "output_flagged", f"model output contains instruction-like text: {hits[0]}")
        flagged = bool(ex.flagged)
        if flagged:
            self.flagged_notes.append({"note_id": nid, "deal_id": deal_id, "phrases": ex.flagged})
            self.audit.append(AGENT, "note_flagged", nid, {"phrases": ex.flagged})
        kept, dropped = validate_changes(ex.data["changes"], note, meeting, deal, self.cfg)
        for d in dropped:
            self.dropped.append({"note_id": nid, "deal_id": deal_id, "field": d["change"]["field"], "reason": d["reason"], "quote": d["change"]["quote"][:120]})
            self.counts["dropped:" + d["reason"]] += 1
        owner = self.reps[self.crm.deals[deal_id]["owner_ae_id"]]["name"]
        target = f"crm:deal/{deal_id}"
        self.propose_log(nid, deal_id, meeting, two_sentences(ex.data["summary"]), target)
        for c in kept:
            self.propose_change(c, nid, deal_id, meeting, deal, flagged, target, owner)

    def _submit(self, action, target, payload, reason, quote, risk):
        prop = self.queue.propose(action, target, payload, reason, [quote] if quote else [], AGENT, risk)
        if prop["status"] == "approved" and prop["decided_by"] == "auto":
            try:
                self.queue.execute(prop["id"], self.crm.write, by="auto")
                self.counts["auto_applied"] += 1
                self.counts["auto:" + action] += 1
            except ApprovalError as e:
                self.failures.append({"proposal": prop["id"], "reason": str(e)[:160]})
        return prop

    def propose_log(self, nid, deal_id, meeting, summary, target):
        self._submit("crm_log_meeting", target, {"deal_id": deal_id, "note_id": nid, "meeting_date": meeting.isoformat(), "summary": summary},
                     "a meeting happened", "", "low")

    def propose_change(self, c, nid, deal_id, meeting, deal, flagged, target, owner):
        f = c["field"]
        route, why = decide(f, c["basis"], flagged, self.cfg)
        action = action_name_for(f, route, self.cfg)
        p = {"deal_id": deal_id, "note_id": nid, "basis": c["basis"], "quote": c["quote"], "meeting_date": meeting.isoformat(), "flagged_note": flagged}
        if f == "close_date":
            p.update(old=deal["close_date"], new=c["date"], manager_notify=leaves_quarter(deal["close_date"], c["date"], meeting))
        elif f in ("seats", "amount"):
            p.update(old=deal["seats"] if f == "seats" else deal["amount_eur"], new=int(c["number"]))
        elif f == "next_step":
            p.update(old=f"{deal['next_step'] or ''} {deal['next_step_date'] or ''}".strip(), text=c["text"], date=c["date"], new=f"{c['text']} {c['date'] or ''}".strip())
        elif f == "stakeholder":
            p.update(old="", text=c["text"], role=c["role"] or "other", new=f"{c['text']} ({c['role'] or 'other'})")
        elif f == "risk":
            p.update(old="", category=c["category"], new=c["category"])
        elif f == "competitor":
            p.update(old=deal["competitor"] or "", text=c["text"], new=c["text"])
        risk = "medium" if route == "approval" and f in ("close_date", "seats", "amount") else "low"
        prop = self._submit(action, target, p, why, c["quote"], risk)
        self.counts[f"proposed:{f}:{route}"] += 1
        if prop["status"] == "pending" and prop["id"] not in {d[0] for d in self.decisions}:
            if p.get("manager_notify"):
                mgr = self.reps[self.reps[self.crm.deals[deal_id]["owner_ae_id"]]["manager_id"]]["name"]
                self.notifications.append({"proposal_id": prop["id"], "deal_id": deal_id, "owner": owner, "manager": mgr, "old": p["old"], "new": p["new"], "note_id": nid})
                self.audit.append(AGENT, "manager_notified", prop["id"], {"manager": mgr, "old": p["old"], "new": p["new"]})
            if self.reviewer is not None:
                dec = self.reviewer(prop)
                self.decisions.append((prop["id"], dec))
                at = datetime.combine(self.clock.now().date() + timedelta(days=dec["delay_days"]), datetime.min.time()).replace(hour=10)
                self.schedule(at, "decide", {"pid": prop["id"], "dec": dec, "owner": owner})

    # ---- the deal owner's answer ----------------------------------------------------------------------------------

    def decide(self, data):
        pid, dec, owner = data["pid"], data["dec"], data["owner"]
        prop = self.queue.get(pid)
        if prop["status"] != "pending" or dec["decision"] == "none":
            return
        try:
            if dec["decision"] == "reject":
                self.queue.reject(pid, by=owner, note="not what was said")
                self.counts["outcome:rejected"] += 1
                return
            if dec["decision"] == "edit":
                self.queue.edit_and_approve(pid, by=owner, new_payload=dec["payload"], note="corrected the value")
                self.counts["outcome:edited"] += 1
            else:
                self.queue.approve(pid, by=owner, note="checked against the note")
                self.counts["outcome:approved"] += 1
            self.queue.execute(pid, self.crm.write, by=owner)
        except ApprovalError as e:
            self.failures.append({"proposal": pid, "reason": str(e)[:200]})


def load_inputs(inputs_dir):
    inputs = Path(inputs_dir)
    if not (inputs / "notes").is_dir():
        raise PipelineInputError(f"notes folder not found: {inputs / 'notes'}")
    meetings = read_csv(inputs / "meetings.csv", "meetings.csv")
    crm_rows = read_csv(inputs / "crm_start.csv", "crm_start.csv")
    return meetings, crm_rows


def run_pipeline(cfg, inputs_dir, out_dir, client, reviewer=None, data_dir=None):
    """Run every note through the workflow and return the Run. Raises PipelineInputError only when a whole input is missing."""
    meetings, crm_rows = load_inputs(inputs_dir)
    run = Run(cfg, out_dir, client, reviewer, data_dir or REPO_ROOT / cfg["data_dir"])
    run.crm = CrmStandIn(crm_rows, run.clock, run.queue)
    notes_dir = Path(inputs_dir) / "notes"
    start, end = date.fromisoformat(str(cfg["notes"]["window_start"])), run.as_of
    have_meta = set()
    for row in meetings:
        nid = (row.get("note_id") or "").strip()
        try:
            md = date.fromisoformat((row.get("meeting_date") or "").strip())
        except ValueError:
            run.manual_item(row, "bad_metadata", "meeting date is not a date")
            continue
        if not nid or not (row.get("attendees") or "").strip():
            run.manual_item(row, "bad_metadata", "note id or attendees missing")
            continue
        if md < start or md > end:
            run.manual_item(row, "outside_window", f"meeting date {md}")
            continue
        have_meta.add(nid)
        run.schedule(datetime.combine(md + timedelta(days=1), datetime.min.time()).replace(hour=9), "note", row)
    for f in sorted(notes_dir.glob("*.txt")):
        if f.stem not in have_meta and f.stem not in {m.get("note_id") for m in run.manual}:
            run.manual_item({"note_id": f.stem}, "no_metadata", "note file has no meeting row")
    while run.events:
        when, _, kind, data = heapq.heappop(run.events)
        if when.date() > run.as_of:
            break
        set_time(run.clock, when)
        if kind == "decide":
            run.decide(data)
            continue
        path = notes_dir / f"{data['note_id']}.txt"
        if not path.is_file():
            run.manual_item(data, "note_file_missing")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            run.manual_item(data, "note_unreadable")
            continue
        if run.process_note(data, text) == "stop":
            run.manual_item(data, "budget_stop", run.stopped)
            for _, _, k, d in sorted(run.events):
                if k == "note":
                    run.manual_item(d, "budget_stop", "not reached: " + run.stopped)
            run.events = [e for e in run.events if e[2] != "note"]
    set_time(run.clock, datetime.combine(run.as_of, datetime.min.time()).replace(hour=17))
    run.queue.list()                                       # lets old, unanswered proposals expire
    return run
