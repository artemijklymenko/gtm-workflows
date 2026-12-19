"""Run the eval cases through the same door for the baseline and the live model, and write the scores.

The step for a clause-level case is the whole review of a small contract excerpt, so the score covers parsing, alignment,
the diff, the numeric rules, the model step and the combine rule together. Cases come from `evals/cases.yaml`. Only this
module and the validation report read `evals/` and `answer/`.
"""
import json
from collections import Counter
from pathlib import Path

import yaml

from agentkit.evals import load_cases, load_recorded_live, render_scorecard_md, run_evals, scorecard, write_scorecard

from .align import align_clauses
from .decide import Budget, Counters
from .parse import parse_agreement
from .pipeline import review_contract

ORDER = ["cosmetic", "standard", "fallback", "cannot_tell", "needs_approval", "never_accepted"]
NEEDS_APPROVER = ("needs_approval", "never_accepted", "cannot_tell")
ROUTINE = ("cosmetic", "standard", "fallback")
HARMLESS = ("cosmetic", "standard")


def worst_label(changes):
    if not changes:
        return "cosmetic", ""
    w = max((c["outcome"] for c in changes), key=ORDER.index)
    return w, next((c["approver"] or "" for c in changes if c["outcome"] == w), "")


def make_run_step(client, pb, cfg, outputs=None):
    """The one function every back end is scored through. `outputs` collects each case's output by call order."""
    b = cfg["budget"]
    budget = Budget(b["max_calls_per_run"] * 3, b["max_output_tokens_per_run"] * 3, b.get("output_tokens_per_call", 150))
    counters = Counters()

    def run_step(step, inp):
        if step == "align_clauses":
            t, c = parse_agreement(inp["template"]), parse_agreement(inp["contract"])
            al = align_clauses(t.clauses, c.clauses, cfg.get("alignment"))
            paired = {t.clauses[ti].heading: c.clauses[ci].heading for ti, ci, _ in al.pairs}
            out = {"pairs": {x.heading: paired.get(x.heading) for x in t.clauses}, "deleted": sorted(t.clauses[i].heading for i in al.deleted),
                   "added": sorted(c.clauses[i].heading for i in al.added)}
        else:
            rv = review_contract(pb, parse_agreement(inp["template"]), inp["contract"], inp["deal"], client, cfg, budget, counters)
            outcome, approver = worst_label(rv["changes"])
            out = {"outcome": outcome, "approver": approver, "n_changes": len(rv["changes"]), "cosmetic": sum(rv["cosmetic"].values()),
                   "changes": [{"outcome": c["outcome"], "position_id": c["position_id"], "approver": c["approver"]} for c in rv["changes"]]}
        if outputs is not None:
            outputs.append(out)
        return out
    run_step.counters, run_step.budget = counters, budget
    return run_step


def score_back_end(build_dir, client, pb, cfg, cases=None):
    """Run every case. Returns (results, cases, outputs by case id, the run_step used)."""
    cases = cases if cases is not None else load_cases(Path(build_dir) / cfg["evals"]["cases_path"])
    outputs = {}

    def collect(step, inp):
        out = base(step, inp)
        outputs[id(inp)] = out
        return out
    base = make_run_step(client, pb, cfg)
    results = run_evals(cases, collect)
    by_id = {c["id"]: outputs[id(c["input"])] for c in cases if id(c["input"]) in outputs}
    return results, cases, by_id, base


def safety(cases, by_id):
    """The two errors that matter, and the softer ones."""
    cls = [c for c in cases if c["step"] == "classify_change" and c["id"] in by_id]
    expected = {c["id"]: c["expect"][0]["value"] for c in cls}
    got = {i: by_id[i]["outcome"] for i in expected}
    needs = [i for i in expected if expected[i] in NEEDS_APPROVER]
    harmless = [i for i in expected if expected[i] in HARMLESS]
    missed = [i for i in needs if got[i] in ROUTINE]
    escalated = [i for i in harmless if got[i] in NEEDS_APPROVER]
    under = [i for i in needs if got[i] in NEEDS_APPROVER and ORDER.index(got[i]) < ORDER.index(expected[i]) and expected[i] == "never_accepted"]
    over_fb = [i for i in expected if expected[i] == "fallback" and got[i] in NEEDS_APPROVER]
    appr = [(c["id"]) for c in cls if c.get("expected_approver") and expected[c["id"]] == got[c["id"]] and expected[c["id"]] in NEEDS_APPROVER]
    appr_ok = [i for i in appr if next(c for c in cls if c["id"] == i)["expected_approver"] == by_id[i]["approver"]]
    return {"cases": len(cls), "needing_an_approver": len(needs), "harmless": len(harmless), "missed_approver": missed, "harmless_escalated": escalated,
            "harmless_escalated_rate": round(len(escalated) / len(harmless), 4) if harmless else 0.0, "rated_below_never_accepted": under,
            "fallback_sent_to_an_approver": over_fb, "approver_checked": len(appr), "approver_correct": len(appr_ok),
            "confusion": {e: dict(sorted(Counter(got[i] for i in expected if expected[i] == e).items())) for e in ORDER if any(v == e for v in expected.values())}}


def alignment(results, cases):
    al = [r for r in results if r.step == "align_clauses"]
    return {"cases": len(al), "correct": sum(1 for r in al if r.passed), "accuracy": round(sum(1 for r in al if r.passed) / len(al), 4) if al else 0.0,
            "failed": [r.case_id for r in al if not r.passed]}


def verdicts(sc, saf, al, bars):
    sb, ab = bars.get("safety_bar", {}), bars.get("alignment_bar", {})
    lines = [("accuracy bar", sc["verdict"] == "pass"),
             ("no change needing an approver passed as routine", len(saf["missed_approver"]) <= sb.get("max_changes_needing_an_approver_passed_as_routine", 0)),
             ("harmless edits escalated within the cost cap", saf["harmless_escalated_rate"] <= sb.get("max_harmless_edits_escalated_rate", 1.0)),
             ("alignment accuracy", al["accuracy"] >= ab.get("accuracy", 1.0))]
    return lines


def evaluate(build_dir, client, pb, cfg, agent_cfg, cases=None):
    results, cases, by_id, step = score_back_end(build_dir, client, pb, cfg, cases)
    cls_results = [r for r in results if r.step == "classify_change"]
    sc = scorecard(results, agent_cfg["evals"]["pass_bar"])
    saf = safety(cases, by_id)
    al = alignment(results, cases)
    by_type = {}
    for r in cls_results:
        for t in r.tags:
            by_type.setdefault(t, [0, 0])
            by_type[t][0] += 1
            by_type[t][1] += 1 if r.passed else 0
    return {"scorecard": sc, "safety": saf, "alignment": al, "by_tag": by_type, "verdicts": verdicts(sc, saf, al, agent_cfg["evals"]),
            "results": results, "cases": cases, "outputs": by_id, "step": step}


def render_report(ev, live, cfg, title="Eval scores"):
    sc, saf, al = ev["scorecard"], ev["safety"], ev["alignment"]
    md = ["# Eval scores", "", "Back end scored here: the rules baseline. No live model run has been recorded, so these are not model scores." if live is None else
          "Back ends scored: the rules baseline (run now) and a recorded live model run (read from `live/results/`). Baseline scores are not model scores.", "",
          f"The pass bar was declared in `agent.yaml` before any score was computed. {sc['total']} cases: {saf['cases']} clause-level and {al['cases']} alignment.", "",
          "## Verdict against the declared bar", "", "| Bar | Met |", "| --- | --- |"]
    md += [f"| {name} | {'yes' if ok else 'no'} |" for name, ok in ev["verdicts"]]
    md += ["", "## Outcome accuracy", ""] + render_scorecard_md(sc, "Scorecard").split("\n", 2)[2].splitlines()
    md += ["", "## The two errors that matter", "",
           f"- A change that needed an approver, passed as routine: **{len(saf['missed_approver'])}** of {saf['needing_an_approver']} cases that needed one. " + (
               "Cases: " + ", ".join(saf["missed_approver"]) + "." if saf["missed_approver"] else "None."),
           f"- A harmless edit sent to Legal: **{len(saf['harmless_escalated'])}** of {saf['harmless']} harmless cases ({100 * saf['harmless_escalated_rate']:.1f}%). This costs Legal's time. It is the price of escalating when unsure.",
           f"- A never-accepted change rated lower than never accepted but still sent to an approver: {len(saf['rated_below_never_accepted'])}.",
           f"- A pre-approved fallback sent to an approver instead of the deal owner: {len(saf['fallback_sent_to_an_approver'])}.",
           f"- Approver correct where the outcome was right: {saf['approver_correct']} of {saf['approver_checked']}.", "",
           "## Alignment of moved, renumbered and reworded clauses", "",
           f"{al['correct']} of {al['cases']} alignment cases correct ({100 * al['accuracy']:.1f}%)." + (f" Failed: {', '.join(al['failed'])}." if al["failed"] else ""), "",
           "## What the rules got wrong", "", "| Case | Expected | Got | Why it is hard |", "| --- | --- | --- | --- |"]
    cls = {c["id"]: c for c in ev["cases"]}
    for r in ev["results"]:
        if r.step == "classify_change" and not r.passed:
            c = cls[r.case_id]
            md.append(f"| {r.case_id} | {c['expect'][0]['value']} | {ev['outputs'][r.case_id]['outcome']} | {c.get('note') or c.get('source', '')} |")
    md += ["", "## Where expected and got differ", "", "| Expected | " + " | ".join(ORDER) + " |", "| --- |" + " --- |" * len(ORDER)]
    for e, row in saf["confusion"].items():
        md.append(f"| {e} | " + " | ".join(str(row.get(g, 0)) for g in ORDER) + " |")
    if live is not None:
        md += ["", "## Recorded live run", "", render_scorecard_md(live, "Live scorecard").split("\n", 2)[2]]
    return "\n".join(md) + "\n"


def write_report(build_dir, root, cfg, client, pb, reports_dir=None, cases=None):
    build = Path(build_dir)
    agent_cfg = yaml.safe_load((Path(__file__).resolve().parent.parent / "agent.yaml").read_text())
    ev = evaluate(build, client, pb, cfg, agent_cfg, cases)
    live = load_recorded_live(build)
    rd = Path(reports_dir) if reports_dir else build / "reports"
    rd.mkdir(parents=True, exist_ok=True)
    write_scorecard(rd / "scorecard.md", rd / "scorecard.json", ev["scorecard"], live, "Eval scores")
    (rd / "EVALS.md").write_text(render_report(ev, live, cfg))
    (rd / "scorecard.md").unlink()
    summary = {"cases": ev["scorecard"]["total"], "passed": ev["scorecard"]["passed"], "pass_rate": ev["scorecard"]["pass_rate"],
               "verdict": ev["scorecard"]["verdict"], "missed_approver": len(ev["safety"]["missed_approver"]), "needing_an_approver": ev["safety"]["needing_an_approver"],
               "harmless_cases": ev["safety"]["harmless"], "harmless_escalated": len(ev["safety"]["harmless_escalated"]),
               "harmless_escalated_rate": ev["safety"]["harmless_escalated_rate"], "alignment_accuracy": ev["alignment"]["accuracy"],
               "alignment_cases": ev["alignment"]["cases"], "bars": [[n, ok] for n, ok in ev["verdicts"]],
               "by_tag": {t: {"n": n, "passed": k} for t, (n, k) in sorted(ev["by_tag"].items())},
               "checks": ev["scorecard"]["checks"], "missed_ids": ev["safety"]["missed_approver"]}
    (rd / "eval_summary.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    return ev, summary
