"""One month of the content audit: diff, rules, the model step, findings with status, review, notices.

The order matters. Passage rules and the model step see only new and changed passages. State rules (certification
register, permission list, required statements) see every page every month, because the outside state can change
while the page stays the same. Each model answer is checked: schema, a quote that is in the passage, no instruction
text in the answer. Anything the build cannot settle becomes a question for the reviewer.

Does not protect against: a rule that is never written down in the rulebook, or a reviewer who confirms without reading.
"""
import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

from agentkit.approval import ApprovalError, ApprovalQueue
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock
from agentkit.guard import find_instruction_like, grounded, scan_output
from agentkit.model import RunStopped

from . import findings as fd
from .judge import judge_passage
from .mechanical import PASSAGE_RULES as MECH_PASSAGE_RULES, check_state
from .notices import render_notice
from .snapshots import diff_page
from .textutil import fingerprint

JUDGED_RULES = ("C02", "C06")
LEVEL = {"high": 0, "medium": 1, "low": 2}
FINDING_FIELDS = ["id", "month", "partner_id", "page", "rule_id", "severity", "status", "escalated", "first_month", "months_open", "source",
                  "review", "review_note", "quote"]
COUNT_KEYS = ("pages", "pages_new", "pages_changed", "pages_trivial_only", "pages_unchanged", "pages_removed", "passages", "skipped_unchanged", "skipped_trivial", "audited",
              "cue_passed", "cue_skipped", "calls", "tokens", "model_failures", "ungrounded_dropped", "output_flagged", "cannot_tell", "model_violations", "not_judged_budget",
              "instruction_like", "state_checks", "carried", "notice_drafted", "notice_sent", "notice_held", "notice_edited")
PAGE_FIELDS = ["partner_id", "page", "change", "passages", "skipped_unchanged", "skipped_trivial", "audited"]
QUESTION_FIELDS = ["month", "partner_id", "page", "rule_id", "kind", "reason", "excerpt"]


def month_end(month):
    y, m = int(month[:4]), int(month[5:])
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return date.fromordinal(nxt.toordinal() - 1)


class Desk:
    """What the human reviewer decides, from reviewer_desk.csv. A finding not listed is dismissed."""

    def __init__(self, rows):
        self.rows = {(r["partner_id"], r["page"], r["rule_id"], r["anchor"]): (r["decision"], r["note"]) for r in rows}

    def decide(self, f):
        return self.rows.get((f["partner_id"], f["page"], f["rule_id"], f["anchor"]), ("dismiss", "reviewer found nothing wrong on reading the passage"))


class Auditor:
    def __init__(self, cfg, rulebook, ref, partners, client, system, desk, out_dir):
        self.cfg, self.rb, self.ref, self.partners = cfg, rulebook, ref, partners
        self.client, self.system, self.desk, self.out = client, system, desk, Path(out_dir)
        self.rules = {r["id"]: r for r in rulebook["content_rules"]}
        self.cue = re.compile("|".join(f"(?:{p})" for p in cfg["audit"]["cue_screen"]), re.IGNORECASE)
        self.state = {"open": {}, "allow": {}}
        self.prev_snapshot = None
        self.summaries = []

    # ---- detection ------------------------------------------------------------------------------------------

    def _model_step(self, partner, page, passage, fp, st, found, questions):
        a = self.cfg["audit"]
        if st["calls"] >= a["model_calls_per_month"] or st["tokens"] >= a["model_output_tokens_per_month"]:
            st["not_judged_budget"] += 1
            questions.append(self._q(partner, page, "", "not_judged", "the monthly model budget was used up before this passage", passage))
            return
        try:
            res = judge_passage(self.client, self.system, passage, a["max_passage_chars"])
        except RunStopped as e:
            st["calls"] = a["model_calls_per_month"]
            st["not_judged_budget"] += 1
            questions.append(self._q(partner, page, "", "not_judged", f"the model run was stopped: {e.reason[:80]}", passage))
            return
        st["calls"] += 1
        st["tokens"] += int(res.usage.get("output_tokens", 0))
        if not res.ok:
            st["model_failures"] += 1
            questions.append(self._q(partner, page, "", "not_judged", f"the model step failed: {res.failure}", passage))
            return
        d = res.data
        if scan_output(d):
            st["output_flagged"] += 1
            questions.append(self._q(partner, page, d["rule_id"], "output_flagged", "the model answer contained instruction-like text", passage))
            return
        if d["verdict"] == "cannot_tell":
            st["cannot_tell"] += 1
            questions.append(self._q(partner, page, d["rule_id"], "cannot_tell", d["reasoning"], passage))
        elif d["verdict"] == "violation":
            if d["rule_id"] not in JUDGED_RULES or not grounded(d["quote"], passage):
                st["ungrounded_dropped"] += 1
                return
            st["model_violations"] += 1
            found.append({"rule_id": d["rule_id"], "quote": d["quote"], "anchor": fp, "source": "model"})

    def _q(self, partner, page, rule, kind, reason, text):
        return {"partner_id": partner, "page": page, "rule_id": rule, "kind": kind, "reason": reason[:200], "excerpt": text[:160]}

    def detect(self, month, snapshot):
        a, st = self.cfg["audit"], Counter()
        cur, questions, page_fps = {}, [], {}
        self.page_rows = []
        day = month_end(month)
        first_run = self.prev_snapshot is None
        if not first_run:
            st["pages_removed"] = len(set(self.prev_snapshot) - set(snapshot))
        sev = {rid: r["severity"] for rid, r in self.rules.items()}
        for key in sorted(snapshot):
            partner, page = key
            rec = snapshot[key]
            prev = None if first_run else self.prev_snapshot.get(key)
            passages, change = diff_page(rec["text"], prev["text"] if prev else None)
            st["pages"] += 1
            st[f"pages_{change}"] += 1
            page_fps[key] = {fp for _, _, fp in passages}
            self.page_rows.append({"partner_id": partner, "page": page, "change": change, "passages": len(passages),
                                   "skipped_unchanged": sum(1 for _, x, _ in passages if x == "unchanged"),
                                   "skipped_trivial": sum(1 for _, x, _ in passages if x == "trivial"),
                                   "audited": sum(1 for _, x, _ in passages if x == "audit")})
            found = []
            for text, status, fp in passages:
                st["passages"] += 1
                if status == "unchanged":
                    st["skipped_unchanged"] += 1
                    continue
                if status == "trivial":
                    st["skipped_trivial"] += 1
                    continue
                st["audited"] += 1
                if text.startswith("# "):
                    continue
                flags = find_instruction_like(text)
                if flags:
                    st["instruction_like"] += 1
                    questions.append(self._q(partner, page, "", "instruction_like", f"text aimed at a model or reviewer: {flags[0]}", text))
                for rule_fn in MECH_PASSAGE_RULES:
                    for hit in rule_fn(text, self.ref):
                        if grounded(hit["quote"], text):
                            found.append({**hit, "anchor": fp, "source": "rules"})
                if self.cue.search(text):
                    st["cue_passed"] += 1
                    self._model_step(partner, page, text, fp, st, found, questions)
                else:
                    st["cue_skipped"] += 1
            st["state_checks"] += 1
            for hit in check_state(partner, page, rec["text"], rec["lang"], day, self.ref):
                if grounded(hit["quote"], rec["text"]):
                    found.append({**hit, "source": "rules"})
            for h in found:
                f = fd.make(partner, page, h["rule_id"], h["anchor"], h["quote"], h["source"], sev[h["rule_id"]], month)
                cur.setdefault(f["id"], f)
        # passage findings from last month that are still on the page, unchanged, are carried without reading again
        for fid, p in sorted(self.state["open"].items()):
            if p["rule_id"] in fd.PASSAGE_RULES and fid not in cur and p["anchor"] in page_fps.get((p["partner_id"], p["page"]), ()):
                cur[fid] = dict(p, last_month=month)
                st["carried"] += 1
        return cur, questions, st, page_fps

    # ---- one month ------------------------------------------------------------------------------------------

    def run_month(self, month, snapshot):
        a = self.cfg["audit"]
        cur, questions, st, page_fps = self.detect(month, snapshot)
        st = {k: 0 for k in COUNT_KEYS} | dict(st)
        suppressed = {}
        for fid in sorted(cur):
            f = cur[fid]
            if f["allow_key"] in self.state["allow"]:
                suppressed[fid] = cur.pop(fid)
        st["suppressed_by_allow_list"] = len(suppressed)
        open_list, resolved = fd.advance(cur, self.state["open"], month, a["escalate_high_persisting"])
        for r in resolved:
            gone = (r["partner_id"], r["page"]) not in snapshot
            r["review_note"] = "page removed" if gone else ("passage changed or removed" if r["rule_id"] in fd.PASSAGE_RULES else "condition cleared")
        work = self.out
        clock = FixedClock(month_end(month).isoformat())
        audit = AuditLog(work / "audit" / f"{month}.jsonl", clock)
        queue = ApprovalQueue(work / "queue" / month, audit, clock, policy={"expiry_days": self.cfg["approvals"]["proposal_expiry_days"]})
        who = self.cfg["approvals"]
        reviews = Counter()
        for f in sorted((x for x in open_list if x["status"] == "new"), key=lambda x: x["id"]):
            if f["allow_key"] in self.state["allow"]:                    # dismissed a moment ago for the same wording
                f["review"], f["review_note"] = "dismissed", "same wording already dismissed this month"
                st["suppressed_by_allow_list"] += 1
                reviews["suppressed_same_month"] += 1
                continue
            prop = queue.propose("confirm_finding", f"finding:{f['id']}", {"finding": f["id"], "partner": f["partner_id"], "page": f["page"], "rule": f["rule_id"], "severity": f["severity"]},
                                 f"{f['rule_id']} found on {f['partner_id']} {f['page']}", [f["quote"]], who["agent"], "medium")
            decision, note = self.desk.decide(f)
            if decision == "confirm":
                queue.approve(prop["id"], by=who["reviewer"], note=note or "evidence read, finding confirmed")
                queue.execute(prop["id"], lambda p: {"finding": p["payload"]["finding"], "review": "confirmed"}, by=who["agent"])
                f["review"] = "confirmed"
                reviews["confirmed"] += 1
            else:
                queue.reject(prop["id"], by=who["reviewer"], note=note)
                f["review"], f["review_note"] = "dismissed", note
                self.state["allow"][f["allow_key"]] = {"month": month, "key": f["allow_key"], "partner_id": f["partner_id"], "page": f["page"], "rule_id": f["rule_id"], "quote": f["quote"]}
                audit.append(who["reviewer"], "allow_list_added", f["id"], {"key": f["allow_key"]})
                reviews["dismissed"] += 1
        notices = self._notices(month, open_list, queue, audit)
        self.state["open"] = {f["id"]: f for f in open_list if f["review"] != "dismissed"}
        self._write_month(month, open_list, resolved, questions, suppressed)
        chain = verify(audit.path)
        st.update(new=sum(f["status"] == "new" for f in open_list), persisting=sum(f["status"] == "persisting" for f in open_list), resolved=len(resolved),
                  escalated=sum(f["escalated"] == "yes" for f in open_list), confirmed=reviews["confirmed"], dismissed=reviews["dismissed"],
                  suppressed_same_month=reviews["suppressed_same_month"], questions=len(questions), audit_ok=chain.ok, audit_entries=chain.entries, **{f"notice_{k}": v for k, v in notices.items()})
        by_rule, by_sev = Counter(), Counter()
        for f in open_list:
            by_rule[f["rule_id"]] += 1
            by_sev[f["severity"]] += 1
        st["open_by_severity"], st["open_by_rule"] = dict(sorted(by_sev.items())), dict(sorted(by_rule.items()))
        st["questions_by_kind"] = dict(sorted(Counter(q["kind"] for q in questions).items()))
        st["month"] = month
        self.prev_snapshot = snapshot
        self.summaries.append(dict(st))
        return dict(st), open_list, resolved, questions, suppressed

    def _notices(self, month, open_list, queue, audit):
        who, out = self.cfg["approvals"], self.out
        by_partner = {}
        for f in open_list:
            if f["review"] == "confirmed" and (f["status"] == "new" or (f["escalated"] == "yes" and f["months_open"] == 2)):
                by_partner.setdefault(f["partner_id"], []).append(f)
        counts, edited_done = Counter(), self.state.get("edit_done", False)
        for pid in sorted(by_partner):
            items = sorted(by_partner[pid], key=lambda x: (LEVEL[x["severity"]], x["page"], x["id"]))
            row = self.partners[pid]
            text = render_notice(row, month, items, self.rb)
            draft = out / "notices" / month / f"{pid}.md"
            draft.parent.mkdir(parents=True, exist_ok=True)
            draft.write_text(text, encoding="utf-8")
            counts["drafted"] += 1
            payload = {"month": month, "partner": pid, "finding_ids": [f["id"] for f in items], "text": text}
            prop = queue.propose("send_partner_notice", f"partner:{pid}", payload, f"{len(items)} confirmed finding(s) for {pid}", [f["quote"] for f in items][:5], who["agent"], "high")
            sevs = {f["severity"] for f in items}
            if row["strategic"] == "yes":
                queue.reject(prop["id"], by=who["partner_manager"], note="hold: the relationship owner calls the partner before any notice goes out")
                counts["held"] += 1
                continue
            if who["notice_edit_first_mixed_severity"] and not edited_done and "low" in sevs and len(sevs) > 1:
                keep = [f for f in items if f["severity"] != "low"]
                new = {**payload, "finding_ids": [f["id"] for f in keep], "text": render_notice(row, month, keep, self.rb)}
                queue.edit_and_approve(prop["id"], by=who["partner_manager"], new_payload=new, note="low severity items wait for the next contact")
                edited_done = self.state["edit_done"] = True
                counts["edited"] += 1
            else:
                queue.approve(prop["id"], by=who["partner_manager"], note="text read, relationship checked")

            def send(p):
                path = out / "outbox" / "notices" / month / f"{p['payload']['partner']}.md"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(p["payload"]["text"], encoding="utf-8")
                return {"sent_to": f"partner:{p['payload']['partner']}", "file": path.name}
            queue.execute(prop["id"], send, by=who["agent"])
            counts["sent"] += 1
        return counts

    def _write_month(self, month, open_list, resolved, questions, suppressed):
        rows = [dict(f, month=month) for f in sorted(open_list + resolved, key=lambda x: (x["partner_id"], x["page"], x["rule_id"], x["id"]))]
        d = self.out / "findings"
        d.mkdir(parents=True, exist_ok=True)
        _csv(d / f"{month}.csv", rows, FINDING_FIELDS)
        pg = self.out / "pages"
        pg.mkdir(parents=True, exist_ok=True)
        _csv(pg / f"{month}.csv", self.page_rows, PAGE_FIELDS)
        _csv(d / f"{month}_suppressed.csv", [dict(f, month=month) for f in sorted(suppressed.values(), key=lambda x: x["id"])], FINDING_FIELDS)
        _csv(d / f"{month}_questions.csv", [dict(q, month=month) for q in sorted(questions, key=lambda q: (q["partner_id"], q["page"], q["kind"], q["excerpt"]))], QUESTION_FIELDS)


def _csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
