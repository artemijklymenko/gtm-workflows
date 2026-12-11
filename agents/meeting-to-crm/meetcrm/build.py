"""One command's worth of work: rebuild the inputs, run the workflow, score the evals, write every report.

Stage 1 writes the synthetic inputs, the answer key and the eval cases. Stage 2 runs the pipeline, which never reads
the answer key or the evals. The simulated deal owner (a stand-in for a person) and the accuracy reports read them.
"""
import csv
import re
import shutil
from datetime import date
from pathlib import Path

from agentkit.evals import load_cases
from agentkit.evals import write_scorecard as write_card  # noqa: F401  (side by side table when a live run exists)
from agentkit.model import BaselineClient

from . import charts, evals_run, hygiene, reports, validation
from .config import HERE, load_config
from .controls import run_controls_demo
from .extract import baseline_extract
from .gen_inputs import generate
from .pipeline import PipelineInputError, card, run_pipeline
from .simreview import load_truth, make_reviewer

RESULTS_START, RESULTS_END = "<!-- results:start -->", "<!-- results:end -->"


def live_scorecard(build):
    from agentkit.evals import load_recorded_live
    return load_recorded_live(build)


def results_block(cfg, run, rows, n, ev, hy, v, live, build):
    sc, met = ev["scorecard"], ev["metrics"]
    f = met["fields"]
    oc = n["outcomes"]
    notes = sum(1 for _ in (build / "inputs" / "notes").glob("*.txt"))
    reasons = {}
    for m in run.manual:
        reasons[m["reason"]] = reasons.get(m["reason"], 0) + 1
    drop = {}
    for d in run.dropped:
        drop[d["reason"]] = drop.get(d["reason"], 0) + 1
    L = [RESULTS_START,
         f"- **Notes.** {notes} notes in. {n['model_calls']} went through the model step, {n['skipped']} were skipped as duplicates and {n['manual']} went to a person "
         f"({', '.join(f'{k.replace(chr(95), chr(32))} {c}' for k, c in sorted(reasons.items()))}). Nothing was guessed or written for those {n['manual']}.",
         f"- **Written without a person.** {n['auto_fields']} low-risk field updates and {n['model_calls']} meeting logs, all in `out/field_history.csv`. Against the answer key, {v['auto']['wrong']} of {v['auto']['written']} were wrong.",
         f"- **Put to deal owners.** {n['asked']} proposals: {oc.get('approved', 0)} approved, {oc.get('edited', 0)} edited, {oc.get('rejected', 0)} rejected, "
         f"{oc.get('expired', 0) + oc.get('pending at as-of', 0)} expired or still waiting. {v['gate']['forecast_writes']} close date, amount and seats writes, {v['gate']['without_person_approval']} without a person's approval.",
         f"- **Dropped by validation.** {n['dropped']} proposed changes: " + ", ".join(f"{k.replace(chr(95), chr(32))} {c}" for k, c in sorted(drop.items())) + ".",
         f"- **Quiet deals.** Of {len(run.crm.deals)} open deals, {hy['quiet']} are quiet, {hy['next_step_overdue']} have a next step date in the past and {hy['close_date_past']} have a close date in the past. "
         f"A second implementation of the rules gives the same flags: {'yes' if v['hygiene']['agree'] else 'no'}.",
         f"- **Baseline on the evals.** {sc['passed']} of {sc['total']} cases pass ({reports.pct(sc['pass_rate'])}). Close date precision {reports.num(f['close_date']['precision'])}, recall {reports.num(f['close_date']['recall'])}. "
         f"Date exactness {reports.num(met['date_exactness'])}. Adversarial cases {sc['by_tag']['adversarial']['passed']} of {sc['by_tag']['adversarial']['n']}. Verdict against the declared bar: **{sc['verdict']}**.",
         ""]
    if live:
        L += [f"Recorded live run: {live['passed']} of {live['total']} cases pass ({reports.pct(live['pass_rate'])}), verdict {live['verdict']}. See `reports/EVALS.md` for the side-by-side table.", ""]
    L += ["![Baseline precision and recall by field](reports/charts/baseline_pr_by_field.png)", "",
          "![Proposals by outcome](reports/charts/proposals_by_outcome.png)", RESULTS_END]
    return "\n".join(L)


def main(build_dir=None, quiet=False, regenerate=True):
    build = Path(build_dir) if build_dir else HERE
    cfg = load_config(build / "config.yaml")
    if regenerate:
        generate(cfg, build)
    out, rep = build / "out", build / "reports"
    for p in (out / "queue",):
        shutil.rmtree(p, ignore_errors=True)
    (out / "audit.jsonl").unlink(missing_ok=True)
    (rep / "charts").mkdir(parents=True, exist_ok=True)
    reviewer = make_reviewer(load_truth(build / "answer"), cfg)
    run = run_pipeline(cfg, build / "inputs", out, BaselineClient({"extract_update": baseline_extract}), reviewer)
    run.crm.write_files(out)
    flags = hygiene.compute_flags(run.crm.deals, run.as_of, cfg)
    hygiene.write_flags(out / "hygiene_flags.csv", flags)
    write_rows(out / "manual_queue.csv", ["note_id", "meeting_date", "deal_id", "reason", "detail"], sorted(run.manual + run.skipped, key=lambda m: m["note_id"]))
    write_rows(out / "dropped.csv", ["note_id", "deal_id", "field", "reason", "quote"], run.dropped)
    write_rows(out / "manager_notifications.csv", ["proposal_id", "deal_id", "owner", "manager", "old", "new", "note_id"], run.notifications)
    rows = reports.proposal_rows(run)
    n = reports.summary_numbers(run, rows)
    cards = [f"```\n{card(p)}\n```\nOutcome: {r['outcome']}\n" for r in rows if not r["auto"] for p in [run.queue.get(r["id"])]]
    (out / "approval_cards.md").write_text("# Approval cards\n\nWhat the deal owner sees for each proposal, and what happened next.\n\n" + "\n".join(cards))
    demo = run_controls_demo(out / "demo", run.as_of)
    (rep / "CRM_UPDATES.md").write_text(reports.crm_updates_md(run, rows, demo))
    texts, top = reports.digests(run, flags, rows)
    (out / "digests").mkdir(exist_ok=True)
    for rid, text in texts.items():
        (out / "digests" / f"HYGIENE_DIGEST_{rid}.md").write_text(text)
    for old in rep.glob("HYGIENE_DIGEST_*.md"):
        old.unlink()
    for rid in top:
        (rep / f"HYGIENE_DIGEST_{rid}.md").write_text(texts[rid])
    (rep / "TEAM_VIEW.md").write_text(reports.team_view_md(run, flags, rows))
    # evals
    cases = load_cases(build / "evals" / "cases.yaml")
    results, outputs = evals_run.evaluate(BaselineClient({"extract_update": baseline_extract}), cases, cfg)
    metrics = evals_run.field_metrics(cases, outputs)
    bar = evals_run.declared_bar()
    sc = evals_run.full_scorecard(results, metrics, bar)
    live = live_scorecard(build)
    (rep / "EVALS.md").write_text(reports.evals_md(sc, metrics, results, cases, live, bar))
    charts.baseline_by_field(metrics, rep / "charts" / "baseline_pr_by_field.png")
    charts.proposals_by_outcome(rows, rep / "charts" / "proposals_by_outcome.png")
    charts.stale_by_rep(flags, run.reps, rep / "charts" / "stale_by_rep.png")
    # validation against the key
    truth = load_truth(build / "answer")
    crm_start = list(csv.DictReader(open(build / "inputs" / "crm_start.csv")))
    flag_set = {(f["deal_id"], f["flag"]) for f in flags}
    v = validation.validate_run(run, rows, truth, crm_start, out / "crm_deals_final.csv", flag_set, 0)
    v["replay"]["changes"] = replay_changes(run, build)             # after the checks: it feeds every note in again
    plants = plant_check(build, flags)
    (build / "VALIDATION.md").write_text(validation.validation_md(v, plants))
    hy = {k: sum(1 for f in flags if f["flag"] == k) for k in ("quiet", "next_step_overdue", "close_date_past")}
    summary = {"notes": n, "evals": {"scorecard": sc, "metrics": metrics}, "validation": v, "hygiene": hy, "plants": plants, "proposal_rows": rows}
    readme = build / "README.md"
    if readme.is_file():
        text = readme.read_text()
        if RESULTS_START in text and RESULTS_END in text:
            block = results_block(cfg, run, rows, n, summary["evals"], hy, v, live, build)
            text = re.sub(re.escape(RESULTS_START) + r".*?" + re.escape(RESULTS_END), lambda m: block, text, flags=re.S)
            readme.write_text(text)
    if not quiet:
        print(f"{n['model_calls']} notes processed, {n['manual']} to a person, {n['skipped']} skipped; {n['asked']} proposals for deal owners, {n['auto']} auto writes.")
        print(f"baseline evals: {sc['passed']} of {sc['total']} pass, verdict {sc['verdict']}. Validation: {v['matching']['right']} of {v['matching']['notes']} notes handled as the key says.")
    summary["run"] = run
    return summary


def write_rows(path, cols, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def replay_changes(run, build):
    """Feed every note to the finished run again. Returns how many new CRM rows or proposals appeared (it should be none)."""
    before = (len(run.crm.history), len(run.queue.list()))
    for row in csv.DictReader(open(build / "inputs" / "meetings.csv")):
        p = build / "inputs" / "notes" / f"{row['note_id']}.txt"
        if p.is_file() and not any(m["note_id"] == row["note_id"] for m in run.manual):
            run.process_note(row, p.read_text())
    after = (len(run.crm.history), len(run.queue.list()))
    return (after[0] - before[0]) + (after[1] - before[1])


def plant_check(build, flags):
    rows = list(csv.DictReader(open(build / "answer" / "hygiene_plants.csv")))
    quiet = {r["deal_id"] for r in rows if r["plant"] == "quiet"}
    flagged = {f["deal_id"] for f in flags if f["flag"] == "quiet"}
    return {"quiet": {"planted": len(quiet), "all_flagged": quiet <= flagged, "other": len(flagged - quiet)}}
