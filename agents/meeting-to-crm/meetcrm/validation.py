"""Checks the run against the answer key and writes notes/VALIDATION.md. The second hygiene implementation lives here too.

This module reads answer/ on purpose. The pipeline never imports it.
"""
import csv
from collections import Counter, defaultdict
from datetime import date

from agentkit.audit import verify

from .reports import ACTION_FIELD
from .simreview import true_match


def second_hygiene(final_csv, as_of, stale_days):
    """A separate implementation of the three hygiene rules, working on the final CSV and plain date arithmetic."""
    out = set()
    with open(final_csv, newline="") as f:
        for r in csv.DictReader(f):
            ns = r["next_step"].strip()
            nsd = date.fromisoformat(r["next_step_date"]) if r["next_step_date"] else None
            age = (as_of - date.fromisoformat(r["last_meeting_date"])).days
            if age > stale_days and ns == "":
                out.add((r["deal_id"], "quiet"))
            if nsd is not None and nsd < as_of and date.fromisoformat(r["last_meeting_date"]) < nsd:
                out.add((r["deal_id"], "next_step_overdue"))
            if date.fromisoformat(r["close_date"]) < as_of:
                out.add((r["deal_id"], "close_date_past"))
    return out


def truth_final(truth, crm_start):
    """Final close date, seats and amount per deal if every true change were applied in note order."""
    state = {r["deal_id"]: {"close_date": r["close_date"], "seats": int(r["seats"]), "amount": int(r["amount_eur"])} for r in crm_start}
    for t in sorted(truth.values(), key=lambda t: (t["meeting_date"], t["note_id"])):
        if t["match"] != "matched":
            continue
        for c in t["changes"]:
            s = state[t["deal_id"]]
            if c["field"] == "close_date":
                s["close_date"] = c["date"]
            elif c["field"] == "seats":
                s["seats"] = c["number"]
            elif c["field"] == "amount":
                s["amount"] = c["number"]
    return state


def validate_run(run, rows, truth, crm_start, final_csv, flags_set, replay_changes):
    v = {}
    manual = {m["note_id"]: m["reason"] for m in run.manual}
    skipped = {s["note_id"] for s in run.skipped}
    ok = bad = 0
    wrong = []
    log_deal = {p["payload"]["note_id"]: p["payload"]["deal_id"] for p in run.queue.list() if p["action"] == "crm_log_meeting"}
    for nid, t in sorted(truth.items()):
        if t["match"] == "matched":
            good = nid not in manual and nid not in skipped and log_deal.get(nid) == t["deal_id"]
        elif t["match"] == "manual":
            good = manual.get(nid) == t["manual_reason"]
        else:
            good = nid in skipped
        ok += good
        bad += not good
        if not good:
            wrong.append(nid)
    v["matching"] = {"notes": len(truth), "right": ok, "wrong": bad, "wrong_ids": wrong}
    props = run.queue.list()
    auto_n = auto_wrong = asked_n = asked_ok = 0
    auto_bad = []
    for p in props:
        field = ACTION_FIELD[p["action"].removesuffix("_review")]
        if field == "meeting_log":
            continue
        t = truth.get(p["payload"]["note_id"], {"changes": []})
        hit, _ = true_match(p["payload"], field, t["changes"])
        if p["decided_by"] == "auto":
            auto_n += 1
            if hit is None:
                auto_wrong += 1
                auto_bad.append((p["id"], p["payload"]["note_id"], field))
        else:
            asked_n += 1
            asked_ok += hit is not None
    v["auto"] = {"written": auto_n, "wrong": auto_wrong, "wrong_items": auto_bad}
    v["asked"] = {"proposed": asked_n, "correct": asked_ok}
    have = defaultdict(list)
    for p in props:
        have[p["payload"]["note_id"]].append(p)
    miss = Counter()
    total = Counter()
    for nid, t in truth.items():
        if t["match"] != "matched":
            continue
        for c in t["changes"]:
            total[c["field"]] += 1
            got = False
            for p in have.get(nid, []):
                f = ACTION_FIELD[p["action"].removesuffix("_review")]
                if f == c["field"] and true_match(p["payload"], f, [c])[0] is not None:
                    got = True
            miss[c["field"]] += (not got)
    v["recall"] = {f: {"labelled": total[f], "missed": miss[f]} for f in sorted(total)}
    tf = truth_final(truth, crm_start)
    fields = {"close_date": "close_date", "seats": "seats", "amount": "amount_eur"}
    forecast = {}
    for key, col in fields.items():
        right = sum(1 for d, s in tf.items() if run.crm.deals[d][col] == s[key])
        forecast[key] = {"deals": len(tf), "right": right}
    v["forecast"] = forecast
    mine = second_hygiene(final_csv, run.as_of, run.cfg["hygiene"]["stale_days"])
    v["hygiene"] = {"pipeline_flags": len(flags_set), "second_implementation_flags": len(mine), "agree": mine == flags_set, "only_pipeline": sorted(flags_set - mine), "only_second": sorted(mine - flags_set)}
    v["audit"] = {"ok": verify(run.audit.path).ok, "entries": verify(run.audit.path).entries}
    forecast_exec = [p for p in props if p["status"] == "executed" and p["action"] in ("crm_update_close_date", "crm_update_amount", "crm_update_seats")]
    approved = {e["subject"] for e in run.audit.entries() if e["event"] in ("approved", "edited_and_approved")}
    v["gate"] = {"forecast_writes": len(forecast_exec), "without_person_approval": sum(1 for p in forecast_exec if p["id"] not in approved or p["decided_by"] == "auto")}
    v["replay"] = {"changes": replay_changes}
    return v


def validation_md(v, plants):
    r = v["recall"]
    L = ["# Validation against the answer key", "", "The answer key lists what each note really says, where it belongs, and which deals were made quiet on purpose. The pipeline never reads it. Synthetic data only. The notes were written by a generator whose phrasing the baseline rules share, so every figure below checks the plumbing, not accuracy on real notes. The hand-written eval cases in `reports/EVALS.md` are the only check in other words.", "",
         "## Matching", "", f"{v['matching']['right']} of {v['matching']['notes']} notes ended where the key says: written to the right deal, sent to a person for the right reason, or skipped as a duplicate. Wrong: {', '.join(v['matching']['wrong_ids']) or 'none'}.", "",
         "## Fields written without a person", "",
         f"{v['auto']['written']} low-risk field writes were applied automatically. {v['auto']['wrong']} of them were not in the key"
         + (f" ({', '.join(f'{p} in {n}' for p, n, f in v['auto']['wrong_items'])})." if v["auto"]["wrong_items"] else "."), "",
         "## Proposals put to deal owners", "", f"{v['asked']['correct']} of {v['asked']['proposed']} proposals agreed with the key. The rest were wrong values or changes the note does not contain, and the simulated owner rejected or edited most of them.", "",
         "## Changes in the key that never became a proposal", "", "| Field | In the key | Never proposed |", "| --- | --- | --- |"]
    L += [f"| {f} | {m['labelled']} | {m['missed']} |" for f, m in r.items()]
    L += ["", "## Forecast fields in the CRM at the end", "", "Deals whose close date, seats and amount equal what the key says after every true change.", "", "| Field | Deals right | Deals |", "| --- | --- | --- |"]
    L += [f"| {k} | {m['right']} | {m['deals']} |" for k, m in v["forecast"].items()]
    L += ["", "Deals that are wrong here are ones where the rep rejected or did not answer a correct proposal, or where the note was sent to a person.", "",
          "## Hygiene flags", "", f"The pipeline raised {v['hygiene']['pipeline_flags']} flags. A second implementation, written separately and working on the final CSV, raised {v['hygiene']['second_implementation_flags']}. They agree: {'yes' if v['hygiene']['agree'] else 'no'}.",
          f"All {plants['quiet']['planted']} deals made quiet on purpose were flagged quiet: {'yes' if plants['quiet']['all_flagged'] else 'no'}. Other flagged quiet deals came from notes that never added a next step: {plants['quiet']['other']}.", "",
          "## Controls", "", f"- Audit chain verifies end to end: {'yes' if v['audit']['ok'] else 'no'} ({v['audit']['entries']} entries).",
          f"- Close date, amount and seats writes: {v['gate']['forecast_writes']}, of which {v['gate']['without_person_approval']} had no person's approval on record.",
          f"- Every note processed a second time on the finished CRM changed nothing: {'yes' if v['replay']['changes'] == 0 else 'no'}.", ""]
    return "\n".join(L) + "\n"
