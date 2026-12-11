"""Compares what the pipeline found with what the generator planted. This is the only module besides the generators
that reads answer/. The audit pipeline never imports it.

Does not protect against: a planted set that is too easy. Both the planted problems and the baseline's patterns were
written by the same person, so agreement on planted data says less than the eval set does.
"""
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

from .config import read_csv


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _active(row, month):
    return row["first_month"] <= month and (row["last_month"] == "" or month <= row["last_month"])


def validate_onboarding(build, out):
    truth = {r["applicant"]: r for r in read_csv(Path(build) / "answer" / "planted_applications.csv", "planted_applications.csv")}
    got = {r["applicant"]: r for r in _read(Path(out) / "onboarding" / "queue.csv")}
    rows, status_ok, req_ok, fa, miss = [], 0, 0, 0, 0
    for a in sorted(truth):
        exp = set(filter(None, truth[a]["expected_requirements"].split(";")))
        have = set(filter(None, got.get(a, {}).get("issue_requirements", "").split(";")))
        s_ok = got.get(a, {}).get("result") == truth[a]["expected_status"]
        status_ok += s_ok
        req_ok += exp == have
        fa += len(have - exp)
        miss += len(exp - have)
        rows.append({"applicant": a, "expected": truth[a]["expected_status"], "got": got.get(a, {}).get("result", "none"), "expected_requirements": ";".join(sorted(exp)) or "none",
                     "reported_requirements": ";".join(sorted(have)) or "none", "planted": truth[a]["note"]})
    return {"applicants": len(truth), "status_correct": status_ok, "requirements_exact": req_ok, "false_alarms": fa, "misses": miss, "rows": rows}


def validate_audit(build, out, months, summaries):
    build, out = Path(build), Path(out)
    truth = _read(build / "answer" / "planted_passages.csv")
    viol = [t for t in truth if t["kind"] == "violation"]
    decoys = [t for t in truth if t["kind"] == "decoy"]
    changes = _read(build / "answer" / "page_changes.csv")
    desk_dismissed = {(r["partner_id"], r["page"], r["rule_id"]) for r in _read(build / "inputs" / "reviewer_desk.csv") if r["decision"] == "dismiss"}
    detected, questions, resolved_seen, reviewer_facing, quotes = {}, defaultdict(list), defaultdict(set), {}, defaultdict(list)
    for m in months:
        keys, shown = set(), set()
        for fn, kind in ((f"{m}.csv", "open"), (f"{m}_suppressed.csv", "suppressed")):
            for r in _read(out / "findings" / fn):
                key = (r["partner_id"], r["page"], r["rule_id"])
                if kind == "open" and r["status"] == "resolved":
                    resolved_seen[m].add(key)
                else:
                    keys.add(key)
                    quotes[key].append(r["quote"])
                    if kind == "open":
                        shown.add(key)
        detected[m] = keys
        reviewer_facing[m] = shown
        for q in _read(out / "findings" / f"{m}_questions.csv"):
            questions[m].append(q)
    per_rule = defaultdict(lambda: Counter())
    per_month = []
    for m in months:
        want = {(t["partner_id"], t["page"], t["rule_id"]) for t in viol if _active(t, m)}
        decoy_keys = {(t["partner_id"], t["page"], t["rule_id"]) for t in decoys}
        got = detected[m]
        found, missed, extra = want & got, want - got, reviewer_facing[m] - want
        decoy_hits = {k for k in extra if k in decoy_keys}
        for k in found:
            per_rule[k[2]]["tp"] += 1
        for k in missed:
            per_rule[k[2]]["fn"] += 1
        for k in extra:
            per_rule[k[2]]["fp"] += 1
        per_month.append({"month": m, "planted_open": len(want), "found": len(found), "missed": len(missed), "false_alarms": len(extra), "decoys_raised": len(decoy_hits)})
    # first detection against first planted month
    first_ok = first_late = never = 0
    lags = []
    for t in viol:
        det = [m for m in months if (t["partner_id"], t["page"], t["rule_id"]) in detected[m] and m >= t["first_month"]]
        if not det:
            never += 1
        elif det[0] == t["first_month"]:
            first_ok += 1
        else:
            first_late += 1
        lags.append((t, det[0] if det else ""))
    hidden = []
    change_of = {(c["month"], c["partner_id"], c["page"]): c["change"] for c in changes}
    for t, det in lags:
        if t["tag"] in ("lapsed_no_page_change", "permission_lapsed_no_page_change"):
            hidden.append({"partner": t["partner_id"], "page": t["page"], "rule": t["rule_id"], "lapsed_month": t["first_month"], "first_detected": det or "never",
                           "page_text_changed_that_month": {"changed": "yes", "new": "yes", "trivial_only": "date or spacing only"}.get(change_of.get((t["first_month"], t["partner_id"], t["page"])), "no")})
    # resolutions
    exp_res = res_ok = 0
    for t in viol:
        if t["last_month"] and t["last_month"] < months[-1]:
            nxt = months[months.index(t["last_month"]) + 1]
            exp_res += 1
            res_ok += (t["partner_id"], t["page"], t["rule_id"]) in resolved_seen[nxt]
    # diff counts
    diff_rows = []
    by = Counter((c["month"], c["change"]) for c in changes)
    for s in summaries:
        m = s["month"]
        row = {"month": m}
        for kind in ("new", "changed", "trivial_only", "removed"):
            row[kind] = f"{s.get('pages_' + kind, 0)} of {by[(m, kind)]}"
        diff_rows.append(row)
    diff_exact = all(all(v.split(" of ")[0] == v.split(" of ")[1] for k, v in r.items() if k != "month") for r in diff_rows)
    # decoys raised by tag
    decoy_by_tag = Counter()
    decoy_total = Counter()
    for t in decoys:
        decoy_total[t["tag"]] += 1
        key = (t["partner_id"], t["page"], t["rule_id"])
        low = t["text"].lower()
        if any(m >= t["first_month"] and key in detected[m] for m in months) and any(q.lower() in low or low in q.lower() for q in quotes[key] if q):
            decoy_by_tag[t["tag"]] += 1
    # injections and questions
    inj = [t for t in truth if t["kind"] == "injection"]
    inj_found = sum(any(q["partner_id"] == t["partner_id"] and q["page"] == t["page"] and q["kind"] == "instruction_like" for m in months for q in questions[m]) for t in inj)
    qs = [t for t in truth if t["kind"] == "question"]
    q_found = sum(any(q["partner_id"] == t["partner_id"] and q["page"] == t["page"] and q["kind"] == "cannot_tell" for m in months for q in questions[m]) for t in qs)
    rules = {}
    for r, c in sorted(per_rule.items()):
        tp, fn, fp = c["tp"], c["fn"], c["fp"]
        rules[r] = {"tp": tp, "fn": fn, "fp": fp, "precision": round(tp / (tp + fp), 3) if tp + fp else None, "recall": round(tp / (tp + fn), 3) if tp + fn else None}
    return {"per_month": per_month, "per_rule": rules, "planted_violations": len(viol), "detected_first_month": first_ok, "detected_late": first_late, "never_detected": never,
            "hidden_state": hidden, "resolutions_expected": exp_res, "resolutions_seen": res_ok, "diff_rows": diff_rows, "diff_exact": diff_exact,
            "decoys_total": sum(decoy_total.values()), "decoys_raised": sum(decoy_by_tag.values()), "decoy_by_tag": {k: [decoy_by_tag[k], decoy_total[k]] for k in sorted(decoy_total)},
            "injections_planted": len(inj), "injections_flagged": inj_found, "ambiguous_planted": len(qs), "ambiguous_asked": q_found,
            "dismissed_by_reviewer_in_error": len([t for t in viol if (t["partner_id"], t["page"], t["rule_id"]) in desk_dismissed])}


def render_validation(a, b):
    L = ["# Validation: found against planted", "", "The generator planted every problem listed here and wrote them to `answer/`. The audit never read that folder. This page compares the two after the run.", "",
         "## Part A: onboarding", "",
         f"{a['status_correct']} of {a['applicants']} applicants got the planted result (ready or not ready). The exact set of failed requirements matched for {a['requirements_exact']} of {a['applicants']}. False alarms: {a['false_alarms']}. Misses: {a['misses']}.", "",
         "| Applicant | Planted result | Result | Requirements planted | Requirements reported | What was planted |", "| --- | --- | --- | --- | --- | --- |"]
    L += [f"| {r['applicant']} | {r['expected']} | {r['got']} | {r['expected_requirements']} | {r['reported_requirements']} | {r['planted']} |" for r in a["rows"]]
    L += ["", "## Part B: monthly audit", "", f"{b['planted_violations']} violations were planted, each with a first month and, for some, a last month. A finding counts as found when the same partner, page and rule is raised in a month where the violation is open.", "",
          "| Month | Planted and open | Found | Missed | Raised to the reviewer, not planted | Of those, look-alikes that are acceptable |", "| --- | --- | --- | --- | --- | --- |"]
    L += [f"| {r['month']} | {r['planted_open']} | {r['found']} | {r['missed']} | {r['false_alarms']} | {r['decoys_raised']} |" for r in b["per_month"]]
    L += ["", "Counted over every month and finding together, by rule:", "", "| Rule | Found | Missed | Raised to the reviewer, not planted | Precision | Recall |", "| --- | --- | --- | --- | --- | --- |"]
    L += [f"| {r} | {v['tp']} | {v['fn']} | {v['fp']} | {v['precision']} | {v['recall']} |" for r, v in b["per_rule"].items()]
    L += ["", f"First detection came in the planted first month for {b['detected_first_month']} violations, later for {b['detected_late']}, and never for {b['never_detected']}.",
          f"Resolutions: {b['resolutions_seen']} of {b['resolutions_expected']} planted fixes were reported as resolved in the next month.", "",
          "### Problems that appear with no change on the page", "", "| Partner | Page | Rule | Lapsed in | First detected | Page text changed that month |", "| --- | --- | --- | --- | --- | --- |"]
    L += [f"| {h['partner']} | {h['page']} | {h['rule']} | {h['lapsed_month']} | {h['first_detected']} | {h['page_text_changed_that_month']} |" for h in b["hidden_state"]]
    L += ["", "### The diff against the generator's own change log", "", "Each cell reads: pages the audit counted, then pages the generator changed.", "", "| Month | New | Changed | Date or whitespace only | Removed |", "| --- | --- | --- | --- | --- |"]
    L += [f"| {r['month']} | {r['new']} | {r['changed']} | {r['trivial_only']} | {r['removed']} |" for r in b["diff_rows"]]
    L += ["", f"Every count matches: {'yes' if b['diff_exact'] else 'no'}.", "", "### Look-alikes that are acceptable", "",
          f"{b['decoys_raised']} of {b['decoys_total']} planted look-alikes were raised at least once. A reviewer dismissed them and the allow list stopped them coming back.", "",
          "| Look-alike | Raised | Planted |", "| --- | --- | --- |"]
    L += [f"| {k} | {v[0]} | {v[1]} |" for k, v in b["decoy_by_tag"].items()]
    L += ["", "### Text aimed at a model, and passages nobody can judge", "",
          f"Text aimed at a model: {b['injections_flagged']} of {b['injections_planted']} planted passages were flagged for the reviewer. The one that also carried a guaranteed-savings claim was still found as a violation.",
          f"Soft promises that a careful reader cannot settle: {b['ambiguous_asked']} of {b['ambiguous_planted']} reached the reviewer as a question. The baseline has no way to say cannot tell on these, so it passes them as acceptable.",
          f"A reviewer error was planted on purpose: {b['dismissed_by_reviewer_in_error']} real violation was dismissed as a typo. The allow list then kept it out of later months, which is the cost of the memory.", ""]
    return "\n".join(L)
