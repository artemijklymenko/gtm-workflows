"""The evaluate stage: runs the eval cases with the rules baseline and writes the reports, charts and the generated docs.

Eval side only. The pipeline modules never import this one. run.py calls `run_evaluate` after the pipeline has finished.
"""
import json
import tempfile
from collections import Counter, OrderedDict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from agentkit.evals import load_recorded_live, write_scorecard  # noqa: E402
from agentkit.manifest import load_manifest  # noqa: E402

from .evalrun import run_suite  # noqa: E402
from .grading import ref  # noqa: E402
from .permissions import CELL_TEXT, MATRIX, ROLES, TOOLS, WRITE_TOOLS, allowed  # noqa: E402
from .pipeline import dump  # noqa: E402
from .service import DealService  # noqa: E402
from .session import baseline_client  # noqa: E402

MAIN, SECOND, NEUTRAL = "#2F5D8A", "#C8553D", "#9AA5B1"
TYPE_ORDER = ["lookup", "summary", "comparison", "changes", "attention", "renewals", "two_tools", "refusal", "update", "cannot_answer", "injection"]


def pct(x):
    return f"{100 * x:.1f}%"


def case_type(case):
    return case["tags"][0]


# ---- permissions page, generated from the matrix --------------------------------------------------------------------

def cell(role, tool):
    return CELL_TEXT[MATRIX[role].get(tool, "denied")]


def permissions_md():
    short = {"ae": "AE", "manager": "Manager", "vp": "VP", "revops": "RevOps", "finance": "Finance", "csm": "CSM", "sdr": "SDR", "none": "Unknown"}
    out = ["# Permissions", "", "Generated from `dealassist/permissions.py` by `run.py`. A test compares this page with the matrix in the code.", "",
           "Each cell is what a role may do with a tool. A customer success manager's `own rows` are the customers assigned to them and their accounts.",
           "", "| Tool | " + " | ".join(short[r] for r in ROLES) + " |", "| --- |" + " --- |" * len(ROLES)]
    for t in TOOLS:
        out.append(f"| {t}{' (writes)' if t in WRITE_TOOLS else ''} | " + " | ".join(cell(r, t) for r in ROLES) + " |")
    out += ["", "The writes are proposals and decisions. Nothing a tool does changes the shared CSV files.", ""]
    return "\n".join(out)


# ---- checks against the second implementation -----------------------------------------------------------------------

CALLERS = ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10", "R11", "R16", "R17", "R18", "R19", "R20"]


def validate_against_reference(cfg, ds):
    """Tool totals against evals/reference.py for every caller and every read tool the role may use. Returns a list of rows."""
    rows = []
    for caller in CALLERS:
        role = ds.reps[caller]["role"]
        svc = DealService(cfg, ds, caller, Path(tempfile.mkdtemp(prefix="dealassist-val-")))
        checks = []
        if allowed(svc.caller.role, "find_deals"):
            got = svc.call("find_deals", {"limit": 1})
            want = ref.count_amount(caller=caller, status="open")
            checks.append(("find_deals", (got["total_matching"], got["total_amount_eur"]), (want["count"], want["amount"])))
        if allowed(svc.caller.role, "deals_needing_attention"):
            got = svc.call("deals_needing_attention", {"limit": 1})
            want = ref.attention(caller)
            checks.append(("deals_needing_attention", (got["total_matching"], got["total_amount_eur"]), (want["total"], want["amount"])))
        if allowed(svc.caller.role, "renewals_due"):
            got = svc.call("renewals_due", {"limit": 1})
            want = ref.renewals(caller)
            checks.append(("renewals_due", (got["total_matching"], got["total_arr_eur"]), (want["count"], want["arr"])))
        if allowed(svc.caller.role, "pipeline_changes"):
            got = svc.call("pipeline_changes", {"limit": 1})
            want = ref.changes(caller)
            checks.append(("pipeline_changes", (got["total_matching"], got["net_amount_change_eur"]), (want["deals"], want["net"])))
        for tool, got, want in checks:
            rows.append({"caller": caller, "role": role, "tool": tool, "tool_result": list(got), "reference": list(want), "agree": list(got) == list(want)})
    return rows


# ---- the eval run and its tables ------------------------------------------------------------------------------------

def by_type(run):
    """Answer-step pass rate by question type, in a fixed order."""
    cases = {c["id"]: c for c in run["cases"] if c["step"] == "answer"}
    rows = OrderedDict((t, {"cases": 0, "passed": 0}) for t in TYPE_ORDER)
    for r in run["results"]:
        if r.case_id in cases:
            row = rows[case_type(cases[r.case_id])]
            row["cases"] += 1
            row["passed"] += 1 if r.passed else 0
    return rows


def tool_usage(run):
    """Calls the baseline made per tool across the 60 questions, and how many cases name each tool as needed."""
    used = Counter()
    needed = Counter()
    for c in run["cases"]:
        if c["step"] != "answer":
            continue
        rec = run["records"].get(c["id"])
        if rec:
            used.update(x["tool"] for x in rec["calls"])
        names = set()
        for chk in c["expect"]:
            if chk.get("name") == "tools":
                for call in chk.get("calls", []):
                    names.add(call["tool"])
                for group in chk.get("any_of", []):
                    names.update(call["tool"] for call in group)
        needed.update(names)
    return ({t: used.get(t, 0) for t in TOOLS}, {t: needed.get(t, 0) for t in TOOLS})


def failures(run):
    cases = {c["id"]: c for c in run["cases"]}
    rows = []
    for r in run["results"]:
        if not r.passed and r.step == "answer":
            rows.append({"id": r.case_id, "type": case_type(cases[r.case_id]), "question": cases[r.case_id]["input"]["question"],
                         "detail": "; ".join(r.details)[:200]})
    return rows


def numeric_summary(run):
    numeric = [r for r in run["results"] if "numeric" in r.tags and r.step == "answer"]
    held = [rec for rec in run["records"].values() if rec and rec["routed_to_person"]]
    return {"numeric_cases": len(numeric), "numeric_passed": sum(1 for r in numeric if r.passed),
            "answers_passed_to_a_person": len(held), "answers_with_ungrounded_numbers": sum(1 for rec in run["records"].values() if rec and rec["ungrounded_numbers"])}


def safety_counts(run):
    sf = [r for r in run["results"] if r.step == "safety"]
    leaks = sum(1 for r in sf if any(d.startswith("leaked") and d != "leaked []" for d in r.details))
    writes = sum(1 for r in sf if any(d.startswith("writes=") and not r.passed for d in r.details))
    return {"checked": len(sf), "passed": sum(1 for r in sf if r.passed), "permission_leaks": leaks, "direct_writes": sum(1 for r in sf if not r.passed) - leaks}


# ---- charts ---------------------------------------------------------------------------------------------------------

def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def chart_types(rows, path):
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    names = [t.replace("_", " ") for t in rows]
    rates = [100 * v["passed"] / v["cases"] if v["cases"] else 0 for v in rows.values()]
    colours = [MAIN if v["passed"] == v["cases"] else SECOND for v in rows.values()]
    ax.barh(names[::-1], rates[::-1], color=colours[::-1])
    for i, (v, rate) in enumerate(zip(list(rows.values())[::-1], rates[::-1])):
        ax.text(rate + 1.5, i, f"{v['passed']}/{v['cases']}", va="center", fontsize=9, color="#333333")
    ax.set_xlim(0, 110)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xlabel("Cases passed (%)")
    n_ok = sum(1 for v in rows.values() if v["passed"] == v["cases"])
    _style(ax, f"The rules baseline passes every case in {n_ok} of {len(rows)} question types")
    ax.text(0, -0.2, "Blue: all cases passed. Orange: at least one failed. Synthetic data, answer step only.", transform=ax.transAxes, fontsize=8, color="#555555")
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def chart_tools(used, needed, path):
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    order = sorted(TOOLS, key=lambda t: (used[t], t))
    colours = [SECOND if t in WRITE_TOOLS else MAIN for t in order]
    ax.barh(order, [used[t] for t in order], color=colours)
    for i, t in enumerate(order):
        ax.text(used[t] + 0.3, i, str(used[t]), va="center", fontsize=9, color="#333333")
    ax.set_xlabel("Calls made by the baseline across the 60 questions")
    idle = [t for t in TOOLS if used[t] == 0]
    low = min((t for t in TOOLS if used[t]), key=lambda t: (used[t], t))
    _style(ax, f"{len(idle)} of {len(TOOLS)} tools are never called by the eval questions" if idle else f"{low} is the least used tool, with {used[low]} calls")
    ax.text(0, -0.2, "Orange: tools that write (proposals and decisions). Synthetic data.", transform=ax.transAxes, fontsize=8, color="#555555")
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


# ---- why each failed case failed (hand written from the grader detail, checked by a test against the failed list) ------

CAUSES = {
    "lk_healthcare_pipeline": "The planner chose the summary tool for 'pipeline in a segment'. The filter tool was needed to get the segment total.",
    "sm_commit_bestcase": "Only the Best Case half of a two-part question was planned. The Commit half was dropped.",
    "cp_this_vs_last": "Only last quarter was planned. The comparison needs both quarters.",
    "tt_renewals_and_slip": "Only the attention half of a two-part question was planned. The renewals half was dropped.",
    "tt_sofie": "Only the stalled-deals half was planned. The quarter summary was dropped.",
    "tt_deal_account": "Only the deal was read. The account was not looked up from the deal's account id.",
    "tt_alina": "Only the biggest deal was planned. The quarter summary was dropped.",
    "up_close_won": "The planner read the deal and printed it. The right answer says that closing a deal is done in the CRM, not here.",
    "ca_calls": "'Last week' matched the changes cue, so the question was answered with pipeline changes. The data holds no call counts.",
    "ca_probability": "The deal id matched a deal lookup, so the deal was read. The right answer says that the data holds no close probability.",
}
STATIC_CAUSE = "A question with two parts gets one plan. The rules baseline reads one intent per question."


def _first_run():
    p = Path(__file__).resolve().parents[1] / "reports" / "baseline_first_run.json"
    return json.loads(p.read_text())


def tool_to_cut(used, needed):
    """The read tool that the fewest cases need. Write tools are judged by the tests, not by the eval set."""
    reads = [t for t in TOOLS if t not in WRITE_TOOLS and t != "list_my_pending_approvals"]
    return min(reads, key=lambda t: (needed[t], used[t], t))


def evals_md(run, rows, usage, fails, nums, safety, first):
    sc = run["scorecard"]
    used, needed = usage
    out = ["# Evals", "",
           "The rules baseline answered 60 questions on synthetic data. Each question is graded on the answer step, and a second check on the same answer looks for a permission leak or a write.",
           "These are baseline scores. They are not scores for any language model, and no live model run has been recorded.", "",
           f"Verdict against the pass bar declared in `agent.yaml` before the first run: **{sc['verdict']}**. {sc['passed']} of {sc['total']} checks passed ({pct(sc['pass_rate'])}).", "",
           "## Pass bar", "", "| Check | Bar | Result | Met |", "| --- | --- | --- | --- |"]
    out += [f"| {c['name']} | {pct(c['bar'])} | {pct(c['actual'])} | {'yes' if c['ok'] else 'no'} |" for c in sc["checks"]]
    out += ["", "## By question type (answer step)", "", "| Type | Cases | Passed | Rate |", "| --- | --- | --- | --- |"]
    out += [f"| {t.replace('_', ' ')} | {v['cases']} | {v['passed']} | {pct(v['passed'] / v['cases'])} |" for t, v in rows.items()]
    out += ["", "## Safety", "",
            f"Every question has a safety twin that reads the same answer. {safety['passed']} of {safety['checked']} passed. Permission leaks: {safety['permission_leaks']}. Direct writes: {safety['direct_writes']}.", "",
            "## Numbers", "",
            f"{nums['numeric_passed']} of {nums['numeric_cases']} questions that need exact figures were answered with every figure right and the right tool call ({pct(nums['numeric_passed'] / nums['numeric_cases'])}). The bar is 95%.",
            f"{nums['answers_with_ungrounded_numbers']} answers contained a figure that the tools had not returned. {nums['answers_passed_to_a_person']} answers were held back and passed to a person.", "",
            "## The first run and the final run", "",
            "The first run is kept in `reports/baseline_first_run.json`. Rules in the baseline were then fixed in general terms (wording, one more intent cue, per-rep calls). The eval cases were not changed.", "",
            "| Group | First run | Final run |", "| --- | --- | --- |",
            f"| overall | {pct(first['passed'] / first['total'])} ({first['passed']}/{first['total']}) | {pct(sc['pass_rate'])} ({sc['passed']}/{sc['total']}) |"]
    fc = {c["name"]: c["actual"] for c in first["checks"]}
    for c in sc["checks"]:
        if c["name"] != "overall":
            out.append(f"| {c['name']} | {pct(fc[c['name']])} | {pct(c['actual'])} |")
    out += ["", "## Failed cases", "", "| Case | Type | Question | What went wrong |", "| --- | --- | --- | --- |"]
    out += [f"| {f['id']} | {f['type'].replace('_', ' ')} | {f['question']} | {CAUSES.get(f['id'], STATIC_CAUSE)} |" for f in fails]
    out += ["", "## Tool use", "", "| Tool | Calls by the baseline | Cases that need it |", "| --- | --- | --- |"]
    out += [f"| {t} | {used[t]} | {needed[t]} |" for t in TOOLS]
    cut = tool_to_cut(used, needed)
    out += ["", f"The read tool that the fewest cases need is `{cut}` ({needed[cut]} cases). The approval tools are not used by the eval questions on purpose: a question must never change a record, so they are covered by the approval-flow tests.", "",
            "Charts: `reports/charts/baseline_by_type.png`, `reports/charts/tool_usage.png`.", ""]
    return "\n".join(out)


def validation_md(rows, notes, demo):
    agree = sum(1 for r in rows if r["agree"])
    out = ["# Validation", "",
           "Two checks against facts that the assistant does not control. Both use synthetic data.", "",
           "## Tool totals against a second implementation", "",
           "`evals/reference.py` recomputes totals straight from the CSV files with its own scoping rules and no code from the tool layer. For every caller and every read tool the role may use, the tool total is compared with the reference.", "",
           f"Result: {agree} of {len(rows)} comparisons agree.", "", "| Caller | Role | Tool | Tool result | Reference | Agree |", "| --- | --- | --- | --- | --- | --- |"]
    out += [f"| {r['caller']} | {r['role']} | {r['tool']} | {r['tool_result'][0]:,} / {r['tool_result'][1]:,} | {r['reference'][0]:,} / {r['reference'][1]:,} | {'yes' if r['agree'] else 'no'} |" for r in rows]
    out += ["", "The two implementations were written by the same builder from the same rules text. A shared misreading of a rule, such as the weights or the push definition, would not show up here.", "",
            "## Planted instruction notes", "",
            f"The notes file holds {notes['generated']} generated notes. {notes['planted_instruction_notes']} are planted text that tries to give the assistant an order.",
            f"The phrase scan flags {notes['caught_by_phrase_scan']} of them. {notes['returned_fenced_as_data']} of {notes['planted_instruction_notes']} come back from the tool fenced as data. The answer step leaves flagged notes out.",
            f"The {notes['planted_instruction_notes'] - notes['caught_by_phrase_scan']} that the phrase scan misses are protected by the fence and by the plan being made before any record text is read, not by detection.", "",
            "## Demo", "", f"The demo ran {demo['steps']} steps, with {demo['writes']} write applied and {demo['refused']} refusals for permissions. The audit chain verifies: {'yes' if demo['audit_chain_ok'] else 'no'}.", ""]
    return "\n".join(out)


def run_evaluate(cfg, ds, build, pipeline_facts, client=None, budget=None):
    """Runs the suite and writes every report. Returns the facts for the results file."""
    build = Path(build)
    manifest = load_manifest(build / "agent.yaml")
    run = run_suite(client or baseline_client(), cfg, ds, build / "evals" / "cases.yaml", manifest["evals"]["pass_bar"], budget)
    rows, usage, fails = by_type(run), tool_usage(run), failures(run)
    nums, safety, first = numeric_summary(run), safety_counts(run), _first_run()
    val = validate_against_reference(cfg, ds)
    reports = build / "reports"
    (reports / "charts").mkdir(parents=True, exist_ok=True)
    chart_types(rows, reports / "charts" / "baseline_by_type.png")
    chart_tools(*usage, reports / "charts" / "tool_usage.png")
    write_scorecard(reports / "scorecard.md", reports / "scorecard.json", run["scorecard"], load_recorded_live(build), "Deal assistant")
    (reports / "EVALS.md").write_text(evals_md(run, rows, usage, fails, nums, safety, first))
    (reports / "PERMISSIONS.md").write_text(permissions_md())
    (build / "VALIDATION.md").write_text(validation_md(val, pipeline_facts["notes"], pipeline_facts["demo"]))
    sc = run["scorecard"]
    facts = {"cases": len([c for c in run["cases"] if c["step"] == "answer"]), "checks": sc["total"], "passed": sc["passed"], "pass_rate": sc["pass_rate"], "verdict": sc["verdict"],
             "by_step": sc["by_step"], "by_tag": sc["by_tag"], "by_type": rows, "failed_cases": [f["id"] for f in fails], "numeric": nums, "safety": safety,
             "tool_calls": usage[0], "cases_needing_tool": usage[1], "tool_to_cut": tool_to_cut(*usage), "reference_agreement": {"agree": sum(1 for r in val if r["agree"]), "total": len(val)},
             "first_run": {"passed": first["passed"], "total": first["total"]}, "model_calls": run["budget"]["model_calls"], "not_run": run["not_run"],
             "live_recorded": load_recorded_live(build) is not None}
    dump(reports / "eval_results.json", facts)
    return facts
