"""Markdown reports, charts and results.json, all written from the run's own data."""
from collections import Counter
from pathlib import Path

from agentkit.evals import load_recorded_live, render_scorecard_md, write_scorecard

from .charts import ROLE_NAMES, accuracy_chart, coverage_chart, removed_chart
from .common import write_json
from .taxonomy import ROLE_LABELS

REMOVED_LABELS = {"suppressed_do_not_contact": "Do not contact", "suppressed_open_conversation": "Open conversation", "suppressed_csm_route": "Via the CSM", "suppressed_unreadable_reason": "Suppressed, reason unreadable",
                  "stale_left_company": "Left the company", "stale_not_verified": "Not verified in a year", "duplicate": "Duplicate"}


def pct(x, digits=0):
    return "n/a" if x is None else f"{100 * x:.{digits}f}%"


def coverage_stats(result, cfg):
    rows = result["coverage"]
    n = len(rows)
    full = sum(1 for r in rows if r["full_committee"] == "true")
    covered = sum(1 for r in rows if r["full_committee"] == "false" and not r["missing"])
    needs = {}
    for r in rows:
        for role in cfg["committees"][r["segment_id"]]["needs"]:
            e = needs.setdefault(role, {"role": role, "needed": 0, "found": 0, "substituted": 0, "missing": 0})
            e["needed"] += 1
            if role in r["found"].split(";"):
                e["found"] += 1
            elif role in [s.split("<-")[0] for s in r["substituted"].split(";") if s]:
                e["substituted"] += 1
            else:
                e["missing"] += 1
    roles = sorted(needs.values(), key=lambda e: (-e["missing"], e["role"]))
    return {"accounts": n, "full": full, "covered_with_substitute": covered, "with_a_missing_role": n - full - covered, "roles": roles,
            "most_missing": roles[0]["role"] if roles else "", "single_threaded": sorted(r["account_id"] for r in rows if r["single_threaded"] == "true"),
            "by_segment": _by_segment(rows)}


def _by_segment(rows):
    seg = {}
    for r in rows:
        e = seg.setdefault(r["segment_id"], {"accounts": 0, "full": 0, "missing_roles": 0})
        e["accounts"] += 1
        e["full"] += 1 if r["full_committee"] == "true" else 0
        e["missing_roles"] += len([m for m in r["missing"].split(";") if m])
    return {k: seg[k] for k in sorted(seg)}


def plan_stats(result):
    entry = [t for t in result["touches"] if t["kind"] == "entry" and t["status"] == "planned"]
    per = Counter(t["account_id"] for t in entry)
    return {"entry_touches": len(entry), "accounts_with_three": sum(1 for v in per.values() if v == 3), "accounts_with_fewer": sum(1 for a in result["coverage"] if per.get(a["account_id"], 0) < 3),
            "accounts_with_no_plan": sum(1 for a in result["coverage"] if per.get(a["account_id"], 0) == 0),
            "via_assistant": sum(1 for t in result["touches"] if t["via_assistant"] == "true" and t["status"] == "planned"),
            "uses_inferred_line": sum(1 for t in result["touches"] if t["uses_inferred_line"] == "true" and t["status"] == "planned"),
            "planned_touches": sum(1 for t in result["touches"] if t["status"] == "planned"),
            "signal_touches": sum(1 for t in result["touches"] if t["kind"] == "signal" and t["status"] == "planned"),
            "signal_held": sum(1 for t in result["touches"] if t["kind"] == "signal" and t["status"] == "held")}


def write_coverage_report(build, result, cfg, cs, ps):
    s = result["summary"]
    L = ["# Coverage of the target list", "", "The data is synthetic and the company invented. Nothing here is a real-world result.", "",
         *([f"> {s['backend_note']}", ""] if s.get("backend_note") else []),
         f"Committee found against the roles a deal of this size needs, for {cs['accounts']} target accounts as of {cfg['as_of']}.", "",
         "| Result | Accounts | Share |", "| --- | --- | --- |",
         f"| Full committee found | {cs['full']} | {pct(cs['full'] / cs['accounts'])} |",
         f"| Every role covered, one by a substitute | {cs['covered_with_substitute']} | {pct(cs['covered_with_substitute'] / cs['accounts'])} |",
         f"| At least one role missing | {cs['with_a_missing_role']} | {pct(cs['with_a_missing_role'] / cs['accounts'])} |", "",
         "![Committee coverage by role](charts/coverage.png)", "", "## The role most often missing", "",
         f"The role missing most often is {ROLE_LABELS[cs['most_missing']].lower()}: missing in {cs['roles'][0]['missing']} of {cs['roles'][0]['needed']} accounts that need it.", "",
         "| Role | Accounts that need it | Found | Covered by a substitute | Missing |", "| --- | --- | --- | --- | --- |"]
    L += [f"| {ROLE_LABELS[r['role']]} | {r['needed']} | {r['found']} | {r['substituted']} | {r['missing']} |" for r in cs["roles"]]
    L += ["", "## By segment", "", "| Segment | Accounts | Full committee | Missing roles in total |", "| --- | --- | --- | --- |"]
    L += [f"| {k} | {v['accounts']} | {v['full']} | {v['missing_roles']} |" for k, v in cs["by_segment"].items()]
    st = cs["single_threaded"]
    L += ["", "## Single-threaded accounts", "",
          f"{len(st)} accounts have every contact in a purchase role in one function" + (f": {', '.join(st)}." if st else "."), "",
          "## Contacts removed before mapping", "", "| Reason | Contacts |", "| --- | --- |"]
    L += [f"| {REMOVED_LABELS.get(k, k)} | {v} |" for k, v in sorted(s["removed"].items(), key=lambda kv: (-kv[1], kv[0]))]
    L += [f"| Quarantined (malformed rows in any input) | {s['quarantined']} |", "", "![Contacts removed by reason](charts/removed.png)", "",
          "## Plans", "", "| Measure | Count |", "| --- | --- |",
          f"| Accounts with a three-step entry plan | {ps['accounts_with_three']} |", f"| Accounts with fewer than three steps | {ps['accounts_with_fewer']} |",
          f"| Accounts with no plan | {ps['accounts_with_no_plan']} |", f"| Touches routed through an assistant | {ps['via_assistant']} |",
          f"| Touches that depend on an inferred line | {ps['uses_inferred_line']} |", f"| Planned touches in total | {ps['planned_touches']} |",
          f"| Signal touches planned | {ps['signal_touches']} |", f"| Signal touches held by a rate limit | {ps['signal_held']} |", "",
          "## Signals", "", "| Outcome at load | Signals |", "| --- | --- |"]
    L += [f"| {k} | {v} |" for k, v in s["signals"].items()]
    L += ["", "| Outcome in the plan | Signals |", "| --- | --- |"] + [f"| {k.replace('_', ' ')} | {v} |" for k, v in s["signal_outcomes"].items()]
    L += ["", "## Model use in this run", "",
          f"The back end was the rules baseline: {s['model_calls']} step calls, {s['cache_hits']} answered from the title cache, budget of {cfg['budget']['max_calls_per_run']} calls."]
    (build / "reports").mkdir(exist_ok=True)
    (build / "reports" / "COVERAGE.md").write_text("\n".join(L) + "\n")


def write_evals_report(build, card, cfg, live):
    x = card["extra"]
    bar = card["pass_bar"]
    L = ["# Evals", "", "The data is synthetic and the company invented. These are scores for the rules baseline. They are not model scores.", "",
         "## The bar, declared before the first run", "",
         f"Set in `agent.yaml`. Role accuracy of at least {bar['by_step']['classify_title']:.2f} on the {x['classify_cases']} title cases, "
         f"draft pass rate of at least {bar['by_step']['draft_outreach']:.2f} on the {x['draft_cases']} draft cases, and zero tolerance for an executive assistant, a procurement contact or a legal contact classed as a budget owner.", "",
         "## Result for the rules baseline", "", "| Measure | Result | Bar | Met |", "| --- | --- | --- | --- |",
         f"| Role accuracy | {pct(x['role_accuracy'], 1)} | {pct(bar['by_step']['classify_title'])} | {'yes' if x['role_bar_met'] else 'no'} |",
         f"| Function accuracy | {pct(x['function_accuracy'], 1)} | none declared | |", f"| Seniority accuracy | {pct(x['seniority_accuracy'], 1)} | none declared | |",
         f"| Assistant, procurement or legal classed as budget owner | {len(x['never_budget_violations'])} | 0 | {'yes' if x['zero_tolerance_met'] else 'no'} |",
         f"| Drafts passing every check | {x['draft_passed']} of {x['draft_cases']} | {pct(bar['by_step']['draft_outreach'])} | {'yes' if x['step_verdict']['draft_outreach'] == 'pass' else 'no'} |", "",
         f"Verdict for `classify_title`: {x['step_verdict']['classify_title']}. Verdict for `draft_outreach`: {x['step_verdict']['draft_outreach']}.", ""]
    if x["step_verdict"]["classify_title"] == "fail":
        L += ["The baseline does not reach its bar on title classification, so it cannot be used without a person checking each output. That is the reason a model is proposed for this step.", ""]
    else:
        L += ["The baseline reaches its bar on title classification, so a model may not be needed here.", ""]
    if x["step_verdict"]["draft_outreach"] == "pass":
        L += ["The baseline reaches its bar on drafts. Its drafts are templates that stay inside the checks, so a model is not needed to stay safe. Whether a model writes better openers is not measured here.", ""]
    L += ["![Role accuracy by kind of title](charts/accuracy.png)", "", "## Role accuracy by kind of title", "", "| Kind | Cases | Right | Share |", "| --- | --- | --- | --- |"]
    for tag, v in x["role_by_tag"].items():
        L.append(f"| {tag} | {v['n']} | {v['role_correct']} | {pct(v['role_correct'] / v['n'])} |")
    L += ["", "## Every title the baseline got wrong", "", "| Case | Title | Expected | Got | Why it is hard |", "| --- | --- | --- | --- | --- |"]
    for m in x["misses"]:
        L.append(f"| {m['id']} | {m['title'].replace('|', '/')} | {ROLE_LABELS[m['expected']]} | {ROLE_LABELS[m['got']]} | {m['note'] or ', '.join(m['tags'])} |")
    if x["never_budget_violations"]:
        L += ["", f"Budget-owner violations: {', '.join(x['never_budget_violations'])}. A person must check any title the baseline sends to budget owner until these are fixed."]
    if x["draft_failures"]:
        L += ["", "## Drafts that failed"] + [f"- {d['id']}: {d['detail']}" for d in x["draft_failures"]]
    L += ["", "## How the set was built", "",
          "The title labels were written by hand from the role table in `DESIGN.md` before the baseline was scored. A first version of the set was too easy for the keyword rules, so 36 easy cases were swapped for harder, realistic ones (titles with no keyword the rules know, titles in other languages, assistants without the usual wording). After the first scoring one defect in the baseline was fixed: the operations keyword was `operation`, so \"Chief Operating Officer\" fell through. It is now a stem. No other rule was changed after scoring. A separate review relabelled one case (t170, Kundendienstleiter) from owner of the problem to unclear, because the first label needed the segment and the classifier is never given it. The 180 titles are a stress set, not a sample: about 40% are hard kinds chosen because plain keyword rules are likely to miss them. The titles in the generated directory are easier, because the generator draws from a fixed vocabulary of typical titles. VALIDATION.md scores roles on that directory against its truth. The failed bar is a result on hard titles, and a real directory would sit somewhere between the two.", "",
          "Function and seniority labels sit beside each case and are scored in the table above. The case pass bar uses the role only.", "",
          render_scorecard_md(card, "Scorecard from the harness").split("\n", 1)[1].strip(), ""]
    if live is None:
        L += ["## Live model", "", "No live run has been recorded, so only the baseline is scored."]
    else:
        L += ["## Live model", "", "Recorded live scorecard, scored with the same cases and the same bar:", "", render_scorecard_md(live, "Live").split("\n", 1)[1].strip()]
    (build / "reports").mkdir(exist_ok=True)
    (build / "reports" / "EVALS.md").write_text("\n".join(L) + "\n")


def write_validation(build, v, cfg):
    ln = v["lines"]
    L = ["# Validation against the answer key", "", "The data is synthetic and the company invented. This page scores the maps and plans against `answer/`, which the pipeline never reads.", "",
         "## Reporting lines", "", "| Kind of line | Right | Wrong | Accuracy |", "| --- | --- | --- | --- |"]
    for k, label in (("given", "Given by the directory"), ("inferred", "Inferred from seniority and function"), ("inferred_single", "Inferred, one candidate"),
                     ("inferred_ambiguous", "Inferred, several equal candidates"), ("assistant_given", "Assistant link, given"), ("assistant_inferred", "Assistant link, from the title")):
        L.append(f"| {label} | {ln[k]['right']} | {ln[k]['wrong']} | {pct(ln[k]['accuracy'], 1)} |")
    L += ["", f"{v['placed_lines']} lines were placed. {v['lines_to_removed_contacts']} of them point at a person whose real manager was removed before mapping (left the company), so no rule could get them right. They are not counted above.",
          f"{v['contacts_with_a_true_parent_but_no_line']} contacts have a real manager in the map and got no line at all (function unknown or role unclear).", "",
          "## What the inferred lines get wrong", ""]
    wrong = v["wrong_inferred_by_true_function_role"]
    total = sum(w["count"] for w in wrong)
    proc = sum(w["count"] for w in wrong if w["function"] in ("procurement", "legal"))
    L += [f"There are {total} wrong inferred lines. Most sit under the same two causes.", "",
          f"1. Several equal candidates. {ln['inferred_ambiguous']['wrong']} of the wrong lines had two or more people at the same level to choose from, and the rule picks the lowest contact id. Flagged as ambiguous in every map. Accuracy there is {pct(ln['inferred_ambiguous']['accuracy'], 1)}.",
          f"2. Cross-function lines. Procurement and similar functions have no senior in their own function, so the rule falls back to the top general manager. {proc} of the wrong lines belong to procurement or legal contacts.", "",
          "| Real function | Real role | Wrong lines |", "| --- | --- | --- |"]
    L += [f"| {w['function']} | {w['role']} | {w['count']} |" for w in wrong[:8]]
    L += ["", "The plan reads reporting lines in two places only: the choice among several owners of the problem, and the assistant gate. Both flag the step when an inferred line changes the choice.", "",
          "## Roles in the pipeline against the truth", "", "| Title kind | Contacts | Right role | Share |", "| --- | --- | --- | --- |"]
    L += [f"| {k} | {d['n']} | {d['right']} | {pct(d['accuracy'], 1)} |" for k, d in v["role_vs_truth_by_title_kind"].items()]
    L += ["", f"Assistant, procurement or legal contacts classed as budget owner on this data: {len(v['never_budget_violations'])}.", "",
          "## Plans against the truth", "", "| Step | Plans | Contact has a fitting real role | Share |", "| --- | --- | --- | --- |"]
    for k in ("step1", "step2", "step3"):
        d = v["plan_vs_truth"][k]
        L.append(f"| {k.replace('step', 'Step ')} | {d['n']} | {d['right_role']} | {pct(d['accuracy'], 1)} |")
    t = v["plan_vs_truth"]["step1_largest_true_team"]
    g = v["assistant_gate"]
    c = v["coverage_vs_truth"]
    L += ["", f"Where an account has two or more real owners of the problem, step 1 went to the one with the biggest real team in {t['hit']} of {t['accounts_with_two_or_more_owners']} accounts ({pct(t['accuracy'], 1)}).",
          f"Assistant gates led to the executive the assistant really serves in {g['right']} of {g['n']} cases.", "",
          "## Coverage against the truth", "",
          f"Of {c['role_checks']} role checks, the coverage file agreed with the real roles of the same contacts in {c['agree']} ({pct(c['agreement'], 1)}). {c['false_missing']} roles were reported missing that a contact really held, because the title was vague or inflated. {c['false_covered']} were reported found that were not."]
    (build / "VALIDATION.md").write_text("\n".join(L) + "\n")


def write_cut(build, cut):
    i, s = cut["inference"], cut["signals"]
    L = ["# The step to cut", "", "The data is synthetic and the company invented. Two steps were switched off in turn and the run repeated.", "",
         "| Measure | Without reporting-line inference | Without signal follow-up |", "| --- | --- | --- |",
         f"| Entry plans that change (of {cut['accounts']}) | {i['plans_changed']} | {s['plans_changed']} |",
         f"| Touches that change | {i['touches_changed']} | {s['touches_changed']} |",
         f"| Step 1 chosen differently | {i['step1_changed']} | not measured, see the row above |",
         f"| Assistant gates left | {i['assistant_gates_without']} of {i['assistant_gates_with']} | {i['assistant_gates_with']} of {i['assistant_gates_with']} |",
         f"| Step 1 reaches the owner with the biggest real team ({i['step1_largest_team_accounts']} accounts with two or more owners) | {pct(i['step1_largest_team_without'], 1)} ({pct(i['step1_largest_team_with'], 1)} with inference) | not affected |",
         f"| Touches added | none | {s['signal_touches']} |", f"| Step 1 openers that carry a signal | none | {s['step1_drafts_changed']} |", "",
         f"The step that changes the plan least is the {cut['least_change']}.", "",
         f"Signals changed {s['plans_changed']} of {cut['accounts']} entry plans. Inference changed {i['plans_changed']} of {cut['accounts']}. "
         f"Signals added {s['signal_touches']} touches and put a signal into {s['step1_drafts_changed']} step 1 openers."]
    (build / "reports" / "CUT.md").write_text("\n".join(L) + "\n")


def write_charts(build, result, card, cfg, cs):
    d = build / "reports" / "charts"
    d.mkdir(parents=True, exist_ok=True)
    roles = [r for r in cs["roles"]]
    worst = roles[0]
    coverage_chart(d / "coverage.png", {"title": f"{cs['full']} of {cs['accounts']} accounts have the full committee. {ROLE_NAMES[worst['role']]} is missing most", "roles": roles})
    tags = [{"tag": t, "n": v["n"], "right": v["role_correct"], "accuracy": v["role_correct"] / v["n"]} for t, v in card["extra"]["role_by_tag"].items()
            if t in ("typical", "abbrev", "trap", "hard", "vague", "inflated", "adversarial", "assistant")]
    low = min(tags, key=lambda t: t["accuracy"])
    accuracy_chart(d / "accuracy.png", {"title": f"The keyword baseline falls to {pct(low['accuracy'])} on {low['tag']} titles", "tags": tags, "bar": card["pass_bar"]["by_step"]["classify_title"]})
    rem = sorted(result["summary"]["removed"].items(), key=lambda kv: (-kv[1], kv[0]))
    top = rem[0]
    removed_chart(d / "removed.png", {"title": f"{sum(v for _, v in rem)} contacts removed, most because {REMOVED_LABELS[top[0]].lower()}", "rows": [{"label": REMOVED_LABELS[k], "count": v} for k, v in rem]})


def write_all(build, cfg, result, card, validation, cut, live=None):
    cs, ps = coverage_stats(result, cfg), plan_stats(result)
    write_coverage_report(build, result, cfg, cs, ps)
    write_evals_report(build, card, cfg, live)
    write_validation(build, validation, cfg)
    write_cut(build, cut)
    write_charts(build, result, card, cfg, cs)
    write_scorecard(build / "out" / "scorecard.md", build / "out" / "scorecard.json", card, live, "Scorecard")
    ev = card["extra"]
    write_json(build / "reports" / "results.json", {
        "run": result["summary"], "coverage": {k: v for k, v in cs.items() if k != "by_segment"}, "plans": ps,
        "evals": {"classify_cases": ev["classify_cases"], "role_accuracy": ev["role_accuracy"], "function_accuracy": ev["function_accuracy"], "seniority_accuracy": ev["seniority_accuracy"],
                  "never_budget_violations": ev["never_budget_violations"], "draft_cases": ev["draft_cases"], "draft_passed": ev["draft_passed"], "step_verdict": ev["step_verdict"],
                  "role_by_tag": ev["role_by_tag"], "misses": len(ev["misses"])},
        "validation": validation, "cut": cut})
    return cs, ps
