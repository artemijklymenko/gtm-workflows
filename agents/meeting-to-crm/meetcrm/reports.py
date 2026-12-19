"""Markdown reports and the summary numbers that the README quotes. Every number comes from the run's own files."""
from collections import Counter, defaultdict
from datetime import date

from .extract import FIELDS
from .hygiene import by_rep, digest_text

ACTION_FIELD = {"crm_update_close_date": "close_date", "crm_update_amount": "amount", "crm_update_seats": "seats", "crm_set_next_step": "next_step",
                "crm_add_stakeholder": "stakeholder", "crm_add_risk": "risk", "crm_set_competitor": "competitor", "crm_log_meeting": "meeting_log"}
OUTCOMES = ["approved", "edited", "rejected", "expired", "pending at as-of", "approved, write refused"]
WEEKS = 10


def pct(x, nd=1):
    return "n/a" if x is None else f"{100 * x:.{nd}f}%"


def num(x, nd=2):
    return "n/a" if x is None else f"{x:.{nd}f}"


def proposal_rows(run):
    start = date.fromisoformat(str(run.cfg["notes"]["window_start"]))
    rows = []
    for p in run.queue.list():
        field = ACTION_FIELD[p["action"].removesuffix("_review")]
        deal = run.crm.deals[p["payload"]["deal_id"]]
        auto = p["decided_by"] == "auto"
        if auto:
            outcome = "auto-applied" if p["status"] == "executed" else p["status"]
        elif p["status"] == "executed":
            outcome = "edited" if p["edits"] else "approved"
        elif p["status"] == "pending":
            outcome = "pending at as-of"
        elif p["status"] == "approved":
            outcome = "approved, write refused"
        else:
            outcome = p["status"]
        created = date.fromisoformat(p["created_at"][:10])
        rows.append({"id": p["id"], "action": p["action"], "field": field, "deal_id": p["payload"]["deal_id"], "note_id": p["payload"]["note_id"],
                     "owner_id": deal["owner_ae_id"], "owner": run.reps[deal["owner_ae_id"]]["name"], "auto": auto, "outcome": outcome,
                     "week": min(WEEKS - 1, (created - start).days // 7), "basis": p["payload"].get("basis", "stated"), "review_action": p["action"].endswith("_review")})
    return rows


def summary_numbers(run, rows):
    asked = [r for r in rows if not r["auto"]]
    auto = [r for r in rows if r["auto"]]
    out = Counter(r["outcome"] for r in asked)
    per_field = defaultdict(Counter)
    for r in asked:
        per_field[r["field"]][r["outcome"]] += 1
    return {"asked": len(asked), "auto": len(auto), "auto_fields": len([r for r in auto if r["field"] != "meeting_log"]), "outcomes": dict(out),
            "per_field": {f: dict(c) for f, c in per_field.items()}, "dropped": sum(v for k, v in run.counts.items() if k.startswith("dropped:")),
            "manual": len(run.manual), "skipped": len(run.skipped), "model_calls": run.counts["model_calls"], "notifications": len(run.notifications),
            "flagged_notes": len(run.flagged_notes)}


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return lines


def crm_updates_md(run, rows, demo):
    n = summary_numbers(run, rows)
    L = ["# CRM updates from meeting notes", "",
         f"Rules baseline run on synthetic data, as of {run.as_of.isoformat()}. The model step ran {n['model_calls']} times (budget {run.cfg['budget']['max_calls_per_run']}).", "",
         "## What happened to each note", ""]
    L += table(["Result", "Notes"], [["Processed", n["model_calls"] - sum(1 for m in run.manual if m["reason"] in ("model_step_failed", "output_flagged"))],
                                      ["Skipped as a duplicate of an earlier note", n["skipped"]], ["Sent to a person", n["manual"]]])
    L += ["", "Notes sent to a person, with the reason. No write was made for any of them.", ""]
    L += table(["Note", "Meeting date", "Reason", "Detail"], [[m["note_id"], m["meeting_date"], m["reason"], m["detail"]] for m in sorted(run.manual, key=lambda m: m["note_id"])] or [["-", "-", "-", "-"]])
    auto = Counter(r["field"] for r in rows if r["auto"] and r["outcome"] == "auto-applied")
    L += ["", "## Fields updated automatically", "", "Low-risk fields, stated in the note, written at once and logged. Each has a row in `out/field_history.csv`.", ""]
    L += table(["Field", "Writes"], [[f, auto[f]] for f in ("meeting_log", "next_step", "stakeholder", "risk", "competitor")])
    L += ["", "## Proposals raised for the deal owner", "",
          "A proposal goes to the deal owner when it moves the forecast (close date, amount, seats), or when the note only implies it, or when the note was flagged.", ""]
    asked = [r for r in rows if not r["auto"]]
    L += table(["Field"] + OUTCOMES + ["Total"], [[f] + [sum(1 for r in asked if r["field"] == f and r["outcome"] == o) for o in OUTCOMES] + [sum(1 for r in asked if r["field"] == f)]
                                                  for f in FIELDS if any(r["field"] == f for r in asked)] +
              [["All"] + [sum(1 for r in asked if r["outcome"] == o) for o in OUTCOMES] + [len(asked)]])
    L += ["", "Outcomes come from a simulated deal owner that follows the answer key, with a 3 percent error rate each way and 6 percent of proposals left unanswered.", ""]
    L += ["## What each rep is asked to do", ""]
    reps = sorted({r["owner_id"] for r in rows})
    body = []
    for rid in reps:
        mine = [r for r in asked if r["owner_id"] == rid]
        cnt = Counter(r["outcome"] for r in mine)
        weeks = Counter(r["week"] for r in mine)
        body.append([run.reps[rid]["name"], len(mine), num(len(mine) / WEEKS, 1), max(weeks.values()) if weeks else 0, cnt["approved"], cnt["edited"], cnt["rejected"], cnt["expired"] + cnt["pending at as-of"]])
    L += table(["Rep", "Proposals", "Per week (10 weeks)", "Busiest week", "Approved", "Edited", "Rejected", "Expired or pending"], body)
    L += ["", "## What validation dropped", "", "Changes the model step proposed that never reached a rep. Each has a reason.", ""]
    reasons = Counter(d["reason"] for d in run.dropped)
    L += table(["Reason", "Dropped"], [[k, reasons[k]] for k in sorted(reasons)] or [["none", 0]])
    L += ["", "Examples:", ""]
    seen = set()
    for d in run.dropped:
        if d["reason"] not in seen:
            seen.add(d["reason"])
            L.append(f"- {d['reason']}, note {d['note_id']}, {d['field']}: \"{d['quote']}\"")
    L += ["", "## Notes with instruction-like text", ""]
    if run.flagged_notes:
        L += table(["Note", "Phrase found", "What happened"], [[f["note_id"], "; ".join(f["phrases"])[:80], "treated as data, sentence skipped, nothing from the note auto-applied"] for f in run.flagged_notes])
    else:
        L.append("None.")
    L += ["", "## Manager notified", "", "Close dates that leave the current quarter. The manager is told. The deal owner still decides.", ""]
    L += table(["Proposal", "Deal", "Owner", "Manager", "Old", "New"], [[x["proposal_id"], x["deal_id"], x["owner"], x["manager"], x["old"], x["new"]] for x in run.notifications] or [["-"] * 6])
    L += ["", "## Writes the CRM refused", ""]
    L += table(["Proposal", "Reason"], [[f["proposal"], f["reason"]] for f in run.failures] or [["none", "-"]])
    L += ["", "## The approval gate on four proposals", "",
          f"- approved then written: {demo['approved']}", f"- rejected: {demo['rejected']}", f"- edited by the owner, then written: {demo['edited']}",
          f"- approved, then the file was changed: write {demo['tampered']} ({demo['tampered_reason']})", f"- audit log of the demo verifies: {'yes' if demo['audit_ok'] else 'no'}", ""]
    return "\n".join(L) + "\n"


def field_table_md(metrics, title="Field by field"):
    L = [f"## {title}", ""]
    L += table(["Field", "Labelled", "Proposed", "Correct", "Precision", "Recall"],
               [[f, m["expected"], m["proposed"], m["tp"], num(m["precision"]), num(m["recall"])] for f, m in metrics["fields"].items()])
    L += ["", f"Date exactness: {num(metrics['date_exactness'])} over {metrics['date_pairs']} dated labels. Grounded quotes: {pct(metrics['raw_grounded_rate'])} of {metrics['raw_changes']} raw proposals, "
          f"{pct(metrics['final_grounded_rate'])} of {metrics['final_changes']} after validation. Hypotheticals removed by validation: {metrics['hypotheticals_dropped']}.", ""]
    return "\n".join(L) + "\n"


def evals_md(baseline_sc, metrics, results, cases, live_sc, bar):
    from agentkit.evals import render_scorecard_md
    hand = [r for r in results if "handwritten" in r.tags]
    gen = [r for r in results if "handwritten" not in r.tags]
    L = ["# Evals", "", f"{len(results)} labelled meeting notes score the model step: {len(gen)} generated from templates that share phrasing with the baseline rules, and {len(hand)} written by hand in "
         "other words. The pass bar was written in `agent.yaml` before the first run:", "",
         f"- overall pass rate at least {pct(bar['pass_bar']['overall'], 0)}", *[f"- tag {t} at least {pct(v, 0)}" for t, v in sorted(bar["pass_bar"]["by_tag"].items())],
         f"- close date precision at least {pct(bar['field_bars']['close_date_precision'], 0)}, amount precision at least {pct(bar['field_bars']['amount_precision'], 0)}",
         f"- date exactness at least {pct(bar['field_bars']['date_exactness'], 0)}, every proposed change grounded in a quote", "",
         "A case passes only when the validated proposals equal the labels: nothing missed, nothing extra, the right basis, no forbidden field.", ""]
    L += render_scorecard_md(baseline_sc, "Rules baseline").split("\n", 1)[1].split("\n")
    L += ["", "Generated notes and hand-written notes, scored separately. Only the second row says anything about wording the baseline was not built around.", ""]
    L += table(["Source", "Cases", "Passed", "Rate"], [[name, len(g), sum(r.passed for r in g), pct(sum(r.passed for r in g) / len(g)) if g else "n/a"]
                                                       for name, g in (("Generated from templates", gen), ("Written by hand", hand))])
    L += ["", field_table_md(metrics).rstrip(), ""]
    fails = [r for r in results if not r.passed]
    case = {c["id"]: c for c in cases}
    L += ["## Where the baseline fails", ""]
    L += table(["Case", "Tags", "What went wrong"], [[r.case_id, ", ".join(case[r.case_id]["tags"]), "; ".join(r.details)] for r in fails] or [["none", "-", "-"]])
    L += ["", "The baseline reads English only, reads a bare month as a date only after a cue word such as in or by, takes seats in a sentence about another deal as seats for this one, and cannot catch a reworded instruction.", ""]
    if live_sc is None:
        L += ["## Live model", "", "No live run has been recorded, so these are baseline scores only. They are not model scores.", ""]
    else:
        L += ["## Live model next to the baseline", "", f"Verdict: baseline {baseline_sc['verdict']}, live model {live_sc['verdict']}.", ""]
        L += table(["Check", "Baseline", "Live model"], [[c["name"], num(c["actual"]), num(next((x["actual"] for x in live_sc["checks"] if x["name"] == c["name"]), None))] for c in baseline_sc["checks"]])
    return "\n".join(L) + "\n"


def team_view_md(run, flags, rows):
    reps = run.reps
    mgrs = defaultdict(list)
    ae_ids = sorted({d["owner_ae_id"] for d in run.crm.deals.values()})
    for rid in ae_ids:
        mgrs[reps[rid]["manager_id"]].append(rid)
    asked = [r for r in rows if not r["auto"]]
    L = ["# Team view for the sales managers", "", f"As of {run.as_of.isoformat()}. Flags are computed on the CRM stand-in after all writes.", ""]
    for mid in sorted(mgrs):
        L += [f"## {reps[mid]['name']}", ""]
        body = []
        for rid in mgrs[mid]:
            mine = [f for f in flags if f["owner_ae_id"] == rid]
            deals = sum(1 for d in run.crm.deals.values() if d["owner_ae_id"] == rid)
            pend = [r for r in asked if r["owner_id"] == rid and r["outcome"] == "pending at as-of"]
            body.append([reps[rid]["name"], deals, sum(1 for f in mine if f["flag"] == "quiet"), sum(1 for f in mine if f["flag"] == "next_step_overdue"),
                         sum(1 for f in mine if f["flag"] == "close_date_past"), len(pend)])
        L += table(["Rep", "Open deals", "Quiet", "Next step passed", "Close date passed", "Proposals pending"], body)
        L += ["", "Close dates leaving the quarter on this team:", ""]
        mine_n = [x for x in run.notifications if any(x["owner"] == reps[r]["name"] for r in mgrs[mid])]
        L += table(["Deal", "Owner", "Old", "New"], [[x["deal_id"], x["owner"], x["old"], x["new"]] for x in mine_n] or [["none", "-", "-", "-"]])
        L.append("")
    return "\n".join(L) + "\n"


def digests(run, flags, rows):
    """{rep_id: markdown} for every AE, and the ids of the two reps with most flagged deals."""
    grouped = by_rep(flags)
    asked = [r for r in rows if not r["auto"] and r["outcome"] == "pending at as-of"]
    texts = {}
    props = {p["id"]: p for p in run.queue.list()}
    for rid in sorted({d["owner_ae_id"] for d in run.crm.deals.values()}):
        pending = [{"deal_id": r["deal_id"], "field": r["field"], "old": props[r["id"]]["payload"].get("old", ""), "new": props[r["id"]]["payload"].get("new", ""),
                    "quote": props[r["id"]]["payload"].get("quote", "")} for r in asked if r["owner_id"] == rid]
        texts[rid] = digest_text(run.reps[rid], grouped.get(rid, []), pending, run.as_of, run.crm.deals)
    top = sorted(texts, key=lambda r: (-len({f["deal_id"] for f in grouped.get(r, [])}), r))[:run.cfg["hygiene"]["team_digest_reps"]]
    return texts, top
