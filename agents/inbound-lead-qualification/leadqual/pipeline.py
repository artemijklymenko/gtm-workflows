"""The whole flow, one lead at a time, on a simulated clock.

untrusted form -> intake -> match -> enrich -> read (model step) -> fit -> route -> assign -> draft (model step)
-> CRM writes (auto, logged) and the first reply (a person approves) -> audit log.

The pipeline never reads answer/ or evals/. Rep behaviour (how long a rep takes, whether the draft is approved,
edited or rejected) is simulated from the seed and the settings in config.yaml.
"""
import heapq
import json
import math
import random
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from agentkit.approval import ApprovalError
from agentkit.audit import verify
from agentkit.clock import FixedClock
from agentkit.guard import redact_contact_details
from agentkit.model import BaselineClient, RunStopped

from .assign import Assigner
from .budget import CappedClient
from .common import BUILD, ROOT, as_dt
from .crm import Crm
from .draft import REPLY_KINDS, baseline_draft_reply, draft_reply, load_brief
from .enrich import Enrichment
from .fastaudit import ArchivingQueue, FastAuditLog
from .fit import assess
from .intake import read_leads
from .match import Matcher
from .read_message import baseline_read_message, read_message
from .routing import decide
from .worktime import WorkCalendar

AUTO_ACTIONS = ["create_lead", "attach_to_account", "create_task"]
PERSON_ROUTES = ("ae_handoff", "sdr_qualify", "account_owner", "support_redirect")
EDIT_LINE = {"en": "A time that suits your calendar can be arranged.", "es": "Es posible adaptarse a su agenda.", "de": "Ein Termin nach Ihrem Kalender ist möglich.", "it": "È possibile concordare un orario secondo la sua agenda."}


def default_client(cfg):
    """The rules baseline for both model steps, with the declared call and token caps around it."""
    b = cfg["budget"]
    inner = BaselineClient({"read_message": lambda p: baseline_read_message({**p, "competitor_domains": cfg["routing"]["competitor_domains"]}), "draft_reply": baseline_draft_reply})
    return CappedClient(inner, b["max_calls_per_run"], b["max_output_tokens_per_run"], b.get("token_estimate_baseline", 0))


class Run:
    """The finished run: every row the outputs are written from."""

    def __init__(self):
        self.decisions, self.drafts, self.crm_writes, self.sent = [], [], [], []
        self.duplicates, self.quarantine, self.proposals = [], [], []
        self.audit_paths = {}
        self.chains = {}
        self.audit_heads = {}
        self.calls = 0
        self.output_tokens = 0
        self.budget_stopped = False
        self.enrichment_lookups = 0
        self.enrichment_skipped = 0
        self.backend = ""


class Pipeline:
    def __init__(self, cfg, inputs_dir, work_dir, client=None, data_dir=None, leads_path=None):
        self.cfg = cfg
        self.inputs = Path(inputs_dir)
        self.work = Path(work_dir)
        self.leads_path = Path(leads_path) if leads_path else self.inputs / "leads.jsonl"
        self.client = client or default_client(cfg)
        self.crm = Crm(data_dir, self.inputs)
        self.cal = WorkCalendar(cfg, self.crm)
        self.matcher = Matcher(self.crm, cfg)
        self.enrich = Enrichment(self.inputs)
        self.assigner = Assigner(self.crm, self.cal, cfg)
        self.brief, self.claims = load_brief(self.inputs / "company_brief.md")
        self.run = Run()
        self.decided = {}                      # submission_id -> decision row, for repeats
        self.events = []                       # heap of rep decisions: (time, seq, proposal id, outcome, row)
        self.seq = 0
        self.lead_no = 0
        self.expiry = cfg["clock"]["proposal_expiry_days"]

    # ---- simulated clock ---------------------------------------------------------------------------------------------

    def _advance(self, t):
        if t > self.clock.now():
            self.clock.advance(minutes=(t - self.clock.now()).total_seconds() / 60)

    def _flush(self, until):
        while self.events and self.events[0][0] <= until:
            t, _, pid, outcome, row = heapq.heappop(self.events)
            self._advance(t)
            self._decide(pid, outcome, row)

    # ---- one rep decision ---------------------------------------------------------------------------------------------

    def _decide(self, pid, outcome, row):
        rep = self.crm.reps[row["rep_id"]]
        try:
            if outcome == "approve":
                self.queue.approve(pid, by=rep.name, note="read the draft, fine to send")
            elif outcome == "edit":
                prop = self.queue.get(pid)
                body = prop["payload"]["body"]
                lang = prop["payload"]["language"]
                head, _, tail = body.partition("\n\n")
                edited = dict(prop["payload"], body=f"{head}\n\n{EDIT_LINE.get(lang, EDIT_LINE['en'])}\n{tail}")
                self.queue.edit_and_approve(pid, by=rep.name, new_payload=edited, note="added a line before sending")
            else:
                self.queue.reject(pid, by=rep.name, note="draft not suitable, the rep writes an own reply")
                row.update(decision="rejected", decided_at=self.clock.iso())
                return
        except ApprovalError as exc:
            row.update(decision="expired" if "expired" in str(exc) else "refused", decided_at=self.clock.iso(), decision_note=str(exc)[:120])
            return
        done = self.queue.execute(pid, lambda p: self._send(p, rep), by=rep.name)
        row.update(decision="edited" if outcome == "edit" else "approved", decided_at=done["executed_at"])

    def _send(self, prop, rep):
        """The writer. It is only called by `queue.execute`, and it checks again that the queue holds this exact content as approved."""
        held = self.queue.get(prop["id"])
        if held["status"] != "approved" or held["payload"] != prop["payload"] or held["fingerprint"] != held["approved_fingerprint"]:
            raise ApprovalError(f"cannot send {prop['id']}: the queue does not hold this content as approved")
        if any(s["proposal_id"] == prop["id"] for s in self.run.sent):
            return {"already_sent": True}
        p = prop["payload"]
        rec = {"proposal_id": prop["id"], "lead_id": p["lead_id"], "to": p["to"], "subject": p["subject"], "body": p["body"], "language": p["language"], "sent_by": rep.name, "sent_at": self.clock.iso()}
        self.run.sent.append(rec)
        return {"sent": True}

    # ---- CRM writes (auto-applied, logged) ----------------------------------------------------------------------------

    def _crm_write(self, action, target, payload):
        self.run.crm_writes.append({"seq": len(self.run.crm_writes) + 1, "at": self.clock.iso(), "action": action, "target": target, "payload": payload, "applied_by": "auto"})
        self.raudit.append("leadqual-agent", "crm_write", target, {"action": action, "auto": True})

    # ---- response clock -----------------------------------------------------------------------------------------------

    def _target(self, route, intent):
        t = self.cfg["clock"]["targets_working_minutes"]
        if route == "sdr_qualify":
            return t["sdr_buying"] if intent == "buying" else t["sdr_other"]
        return t.get(route)

    def _schedule(self, lead, row, rep_id, ready_at, pid):
        c = self.cfg["clock"]
        rng = random.Random(f"{self.cfg['seed']}|{lead['lead_key']}|rep")
        delay = rng.lognormvariate(math.log(c["approval_delay"]["median_minutes"]), c["approval_delay"]["sigma"])
        r = rng.random()
        d = c["rep_decisions"]
        outcome = "approve" if r < d["approve"] else "edit" if r < d["approve"] + d["edit"] else "reject"
        in_hours = self.cal.in_hours(rep_id, lead["submitted_at"])
        start = self.cal.next_open(rep_id, ready_at)
        when = self.cal.add_working_minutes(rep_id, start, delay) if start else None
        row["out_of_hours"] = "no" if in_hours else "yes"
        row["delay_minutes"] = round(delay, 2)
        if when is None:
            row["decision"] = "none_rep_gone"
            return
        origin = lead["submitted_at"] if in_hours else start
        row["first_touch_working_min"] = round(self.cal.working_minutes(rep_id, origin, when), 2)
        row["decision_due_at"] = when.isoformat(timespec="seconds")
        self.seq += 1
        heapq.heappush(self.events, (when, self.seq, pid, outcome, row))

    # ---- the lead ------------------------------------------------------------------------------------------------------

    def _read(self, lead):
        if self.client.stopped if hasattr(self.client, "stopped") else False:
            self.run.budget_stopped = True
            return {"facts": None, "failure": "budget_reached", "dropped": [], "blocked": [], "called": False}
        try:
            return read_message(self.client, lead)
        except RunStopped:
            self.run.budget_stopped = True
            return {"facts": None, "failure": "budget_reached", "dropped": [], "blocked": [], "called": False}

    def process(self, lead):
        cfg, run = self.cfg, self.run
        t = lead["submitted_at"]
        self._flush(t)
        self._advance(t)
        self.lead_no += 1
        lid = f"L-{self.lead_no:04d}"
        sid = lead["submission_id"]
        m = self.matcher.match(lead)
        head = self.decided.get(lead["repeat_of"]) if lead["repeat_of"] else None
        row = {"lead_id": lid, "submission_id": sid, "lead_key": lead["lead_key"], "submitted_at": t.isoformat(timespec="seconds"), "company": lead["company"], "match_how": m["how"],
               "match_confidence": m["confidence"], "account_id": m["account_id"], "account_status": m["status"], "repeat_of": lead["repeat_of"] or "", "flags": ";".join(lead["flags"] + m["flags"]),
               "injection_flag": "yes" if lead["injection_hits"] else "no", "decision": "", "draft_status": "", "intent": "", "sender_kind": "", "language": "", "fit": "", "segment_id": "",
               "enrichment_status": "", "gaps": "", "dropped_facts": "", "route": "", "rep_id": "", "rep_rule": "", "assign_reason": "", "reasons": "", "overrides": "", "proposal_id": "",
               "draft_ready_at": "", "out_of_hours": "", "target_working_min": "", "first_touch_working_min": "", "delay_minutes": "", "decided_at": "", "read_called": "no"}
        gaps = [g for g in ("no_message", "company_blank", "country_unknown", "band_invalid") if g in lead["flags"]]
        # step 3: enrichment. Skipped for CRM matches when the config says so.
        if m["account_id"] and not cfg["enrichment"]["enrich_matched_accounts"]:
            enrichment = {"status": "skipped_matched", "data": {}, "gaps": []}
            run.enrichment_skipped += 1
        else:
            enrichment = self.enrich.lookup(lead)
            if enrichment["status"] not in ("personal_email",):
                run.enrichment_lookups += 1
        row["enrichment_status"] = enrichment["status"]
        gaps += enrichment["gaps"] if enrichment["status"] != "skipped_matched" else []
        # repeats of a lead that went to a person join it: same route, same rep, no model call, no new draft
        if head and head["route"] in PERSON_ROUTES:
            row.update(route=head["route"], intent="(not read)", reasons=f"repeat of {head['submission_id']}: same route and rep, message attached")
            asg = self.assigner.assign(head["route"], t, self.cal.next_company_day(t), m, head["segment_id"], sticky=head["rep_id"])
            row.update(rep_id=asg["rep_id"], rep_rule=asg["rule"], assign_reason=asg["reason"], draft_status="none: repeat, the rep already has the first draft", gaps=";".join(gaps), segment_id=head["segment_id"])
            self._crm_write("attach_to_account" if m["account_id"] else "create_task", f"crm:lead/{head['lead_id']}", {"lead_id": head["lead_id"], "message_of": sid, "note": "follow-up from the same person"})
            if asg["rep_id"]:
                self._crm_write("create_task", f"crm:rep/{asg['rep_id']}", {"lead_id": head["lead_id"], "title": "follow-up from the same lead", "rep_id": asg["rep_id"]})
            self.raudit.append("leadqual-agent", "routed", sid, {"route": row["route"], "rep": row["rep_id"], "repeat_of": head["submission_id"]})
            run.decisions.append(row)
            self.decided[sid] = row
            return
        # step 4: the model step
        out = self._read(lead)
        facts = out["facts"]
        row["read_called"] = "yes" if out.get("called") else "no"
        row["dropped_facts"] = "|".join(out["dropped"])
        if facts:
            row.update(intent=facts["intent"], sender_kind=facts["sender_kind"], language=facts["language"])
        else:
            row["intent"] = f"(failed: {out['failure']})"
        fit = assess(lead, m, enrichment, facts, self.crm, cfg)
        row.update(fit=fit["fit"], segment_id=fit["segment_id"])
        if m["account_id"] and not fit["segment_id"]:
            row["segment_id"] = m["segment_id"]
        gaps += [f"fit_{k}_{v or 'unknown'}" for k, v in fit["basis"].items() if v in (None, "message", "form")]
        verdict = decide(lead, m, fit, facts, out["failure"], cfg)
        route = verdict["route"]
        row.update(route=route, reasons=" | ".join(verdict["reasons"]), overrides=";".join(verdict["overrides"]))
        asg = self.assigner.assign(route, t, self.cal.next_company_day(t), m, row["segment_id"])
        row.update(rep_id=asg["rep_id"], rep_rule=asg["rule"], assign_reason=asg["reason"], gaps=";".join(sorted(set(gaps))))
        self.raudit.append("leadqual-agent", "routed", sid, {"route": route, "rep": asg["rep_id"], "intent": row["intent"], "fit": fit["fit"], "overrides": verdict["overrides"]})
        # step 7: the draft
        pid = ""
        if route in cfg["routing"]["draft_routes"] and asg["rep_id"] and facts and not row["injection_flag"] == "yes" and not facts["instruction_like"] and facts["intent"] not in ("spam", "not_a_buyer"):
            lang = facts["language"]
            if lang not in ("en", "es", "de", "it"):
                row["draft_status"] = "none: language not supported, the rep writes it"
            else:
                ctx = {"message": lead["message"], "company": lead["company"], "job_title": lead["job_title"], "country": lead["country"], "team_size_band": lead["team_size_band"],
                       "language": lang, "reply_kind": REPLY_KINDS[route], "rep": self.crm.reps[asg["rep_id"]].name.split()[0], "first_name": lead["name"].split()[0] if lead["name"] else "", "facts": facts}
                try:
                    d = draft_reply(self.client, ctx, cfg, self.claims, self.brief)
                except RunStopped:
                    run.budget_stopped = True
                    d = {"draft": None, "failure": "budget_reached", "fails": []}
                if d["draft"]:
                    pid = self._propose(lead, lid, row, d["draft"], facts, m)
                else:
                    row["draft_status"] = f"none: {d['failure']}" + (f" ({','.join(d['fails'])})" if d["fails"] else "")
                    run.drafts.append({"submission_id": sid, "status": "withheld", "reason": row["draft_status"], "rejected_draft": (d.get("rejected") or {}).get("body", "")})
        elif route in PERSON_ROUTES:
            row["draft_status"] = "none: " + ("instruction-like text, a person writes the reply" if row["injection_flag"] == "yes" or (facts and facts["instruction_like"]) else
                                              "no usable read" if not facts else "intent is not a buyer: a person decides" if facts["intent"] in ("spam", "not_a_buyer") else "no rep in work" if not asg["rep_id"] else "route has no draft")
        # step 8: CRM writes
        status = {"discard": "discarded", "nurture": "nurture"}.get(route, "open")
        self._crm_write("create_lead", f"crm:lead/{lid}", {"lead_id": lid, "submission_id": sid, "company": lead["company"], "status": status, "route": route, "owner": asg["rep_id"], "reasons": row["reasons"]})
        if m["account_id"]:
            self._crm_write("attach_to_account", f"crm:account/{m['account_id']}", {"lead_id": lid, "account_id": m["account_id"], "matched_by": m["how"], "confidence": m["confidence"], "message_attached": True})
        if asg["rep_id"]:
            self._crm_write("create_task", f"crm:rep/{asg['rep_id']}", {"lead_id": lid, "rep_id": asg["rep_id"], "title": f"{route}: first reply" if pid else f"{route}: write the first reply"})
        # step 9: the response clock
        tgt = self._target(route, facts["intent"] if facts else "")
        row["target_working_min"] = tgt if (tgt is not None and asg["rep_id"]) else ""
        if pid:
            secs = sum(cfg["clock"]["stage_seconds"][k] for k in ("intake", "match", "enrich", "read_message", "draft_reply"))
            ready = t + timedelta(seconds=secs)
            row["draft_ready_at"] = ready.isoformat(timespec="seconds")
            self._schedule(lead, row, asg["rep_id"], ready, pid)
        run.decisions.append(row)
        self.decided[sid] = {**row, "lead_id": lid}

    def _propose(self, lead, lid, row, draft, facts, m):
        evidence = [q for q in (facts.get("intent_quote"), facts.get("need_quote"), facts.get("timeline_quote"), facts.get("team_size_quote")) if q]
        payload = {"lead_id": lid, "to": lead["email"], "subject": draft["subject"], "body": draft["body"], "language": draft["language"]}
        prop = self.queue.propose("send_first_reply", f"email:lead/{lid}", payload, f"first reply for {row['route']}", evidence, "leadqual-agent", "high")
        row.update(proposal_id=prop["id"], draft_status="proposed")
        self.run.drafts.append({"submission_id": lead["submission_id"], "status": "proposed", "proposal_id": prop["id"], "language": draft["language"], "words": len(draft["body"].split()), "facts_used": draft["facts_used"]})
        return prop["id"]

    # ---- the whole run -----------------------------------------------------------------------------------------------

    def execute(self):
        run = self.run
        leads, run.duplicates, run.quarantine = read_leads(self.leads_path, self.cfg)
        first = leads[0]["submitted_at"] if leads else as_dt(f"{self.cfg['window']['start']}T08:00:00")
        self.clock = FixedClock(first)
        self.work.mkdir(parents=True, exist_ok=True)
        for name in ("audit_approvals.jsonl", "audit_routing.jsonl"):
            (self.work / name).unlink(missing_ok=True)
        qdir = self.work / "queue"
        for folder in (qdir, qdir / "closed"):
            for f in folder.glob("P-*.json") if folder.is_dir() else []:
                f.unlink()
        self.audit = FastAuditLog(self.work / "audit_approvals.jsonl", self.clock)       # proposals, decisions, sends
        self.raudit = FastAuditLog(self.work / "audit_routing.jsonl", self.clock)       # routing decisions, CRM writes, duplicates, quarantine
        self.queue = ArchivingQueue(qdir, self.audit, self.clock, policy={"auto": [], "expiry_days": self.expiry, "allow_self_approval": False})
        for d in run.duplicates:
            self.raudit.append("leadqual-agent", "duplicate_dropped", d["submission_id"], {"duplicate_of": d["duplicate_of"]})
        for q in run.quarantine:
            self.raudit.append("leadqual-agent", "quarantined", q["submission_id"] or f"line {q['line_no']}", {"reason": q["reason"]})
        for lead in leads:
            self.process(lead)
        self._flush(datetime.max)
        run.calls = getattr(self.client, "calls", 0)
        run.output_tokens = getattr(self.client, "output_tokens", 0)
        run.backend = getattr(self.client, "backend", "")
        run.enrichment_total = self.enrich.lookups
        run.proposals = self.queue.all_proposals()
        run.audit_paths = {"approvals": self.audit.path, "routing": self.raudit.path}
        run.chains = {k: verify(p) for k, p in run.audit_paths.items()}
        run.audit_heads = {"approvals": self.audit.head(), "routing": self.raudit.head()}
        return run


def run_pipeline(cfg, inputs_dir, work_dir, client=None, data_dir=None, leads_path=None):
    return Pipeline(cfg, inputs_dir, work_dir, client, data_dir, leads_path).execute()
