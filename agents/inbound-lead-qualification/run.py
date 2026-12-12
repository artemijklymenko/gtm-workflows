"""Rebuilds every generated file: inputs, answer key, the run, evals, validation, reports and charts.

    python agents/inbound-lead-qualification/run.py

Needs no network and no key. The model steps run as the rules baseline. Same seed, same bytes (the PNG charts excepted).
"""
import copy
import csv
import json
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

BUILD = Path(__file__).resolve().parent
sys.path.insert(0, str(BUILD))

from leadqual import common                                                   # noqa: E402  puts the repo root on sys.path
from leadqual.common import ROOT, load_config                                 # noqa: E402
from leadqual.approval_demo import run_demo                                   # noqa: E402
from leadqual.evals_run import make_graders, run_suite                        # noqa: E402
from leadqual.gen_inputs import generate                                      # noqa: E402
from leadqual.intake import IntakeError                                       # noqa: E402
from leadqual.outputs import write_outputs                                    # noqa: E402
from leadqual.pipeline import run_pipeline                                    # noqa: E402
from leadqual import reports                                                  # noqa: E402
from leadqual.validation import validate                                      # noqa: E402


def read_messages(leads_path):
    out = {}
    for line in Path(leads_path).read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            if isinstance(r, dict) and isinstance(r.get("submission_id"), str):
                out.setdefault(r["submission_id"], str(r.get("message") or ""))
        except ValueError:
            continue
    return out


def cut_enrichment(cfg, with_run, work):
    """Re-run with enrichment skipped for leads that match a CRM account, and count what changed."""
    alt = copy.deepcopy(cfg)
    alt["enrichment"]["enrich_matched_accounts"] = False
    without = run_pipeline(alt, BUILD / "inputs", Path(work) / "cut")
    before = {d["submission_id"]: d for d in with_run.decisions}
    diffs = []
    fit_changes = 0
    for d in without.decisions:
        b = before.get(d["submission_id"])
        if not b:
            continue
        fit_changes += b["fit"] != d["fit"]
        if b["route"] != d["route"] or b["rep_id"] != d["rep_id"]:
            diffs.append({"submission_id": d["submission_id"], "route_with": b["route"], "route_without": d["route"], "rep_with": b["rep_id"], "rep_without": d["rep_id"],
                          "fit_with": b["fit"], "fit_without": d["fit"]})
    route_changes = sum(1 for x in diffs if x["route_with"] != x["route_without"])
    return {"lookups_with": with_run.enrichment_lookups, "lookups_without": without.enrichment_lookups, "route_changes": route_changes,
            "rep_changes_only": len(diffs) - route_changes, "fit_changes": fit_changes}, diffs


def main():
    cfg = load_config()
    inputs, answer, out, rep = BUILD / "inputs", BUILD / "answer", BUILD / "out", BUILD / "reports"
    (rep / "charts").mkdir(parents=True, exist_ok=True)
    generate(cfg, inputs, answer)
    with tempfile.TemporaryDirectory() as work:
        try:
            run = run_pipeline(cfg, inputs, Path(work) / "main")
        except IntakeError as exc:
            print(f"Stopped: {exc}")
            return 1
        demo = run_demo(Path(work) / "demo", datetime.fromisoformat(run.decisions[0]["submitted_at"]), [p["payload"] for p in run.proposals[:4]])
        total_discards = write_outputs(run, out, read_messages(inputs / "leads.jsonl"), demo)
        cut, diffs = cut_enrichment(cfg, run, work)
    with open(out / "cut_enrichment_diff.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["submission_id", "route_with", "route_without", "rep_with", "rep_without", "fit_with", "fit_without"], lineterminator="\n")
        w.writeheader()
        w.writerows(diffs)
    val = validate(run.decisions, run.duplicates, run.quarantine, answer, ROOT / "data" / "out", inputs, cfg)
    st = reports.compute(run, cfg, val, cut)
    reports.write_lead_flow(st, demo, rep / "LEAD_FLOW.md")
    reports.write_validation(val, BUILD / "VALIDATION.md")
    suite = run_suite(cfg=cfg)
    live = reports.write_evals(suite, rep / "EVALS.md", out / "evals_scorecard.json", BUILD, make_graders(cfg))
    reports.chart_routes(st, rep / "charts" / "where_leads_went.png")
    reports.chart_response(st, rep / "charts" / "time_to_reply.png")
    reports.chart_accuracy(val["intent_by_kind"], rep / "charts" / "baseline_accuracy_by_type.png")
    sc = suite["scorecard"]
    v = st["validation"]
    head = {"leads": st["leads"], "to_a_person": sum(st["routes"][r] for r in reports.PERSON), "discarded": st["routes"]["discard"], "buying_not_to_person": v["buying_not_to_person"],
            "wrong_discard": v["wrong_discard"], "in_hours_within": st["in_hours_within"], "in_hours_n": st["in_hours_n"], "eval_cases": sc["total"], "eval_passed": sc["passed"],
            "eval_verdict": sc["verdict"], "chains_ok": all(bool(c) for c in run.chains.values()), "calls": run.calls, "discard_digest_total": total_discards}
    head["sentence"] = (f"On {head['leads']} synthetic leads the rules baseline sent {head['to_a_person']} to a person and discarded {head['discarded']}, with {head['buying_not_to_person']} buying-intent leads "
                        f"left without a person; in the simulation, with an assumed rep delay, {head['in_hours_within']} of {head['in_hours_n']} in-hours leads reached a rep decision inside the target, and the baseline passed {sc['passed']} of {sc['total']} eval cases, verdict {sc['verdict']} against the declared bar.")
    (rep / "headline.json").write_text(json.dumps(head, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    text = (BUILD / "build.yaml").read_text(encoding="utf-8").splitlines()
    text = [f'headline_result: "{head["sentence"]}"' if ln.startswith("headline_result:") else ln for ln in text]
    (BUILD / "build.yaml").write_text("\n".join(text) + "\n", encoding="utf-8")
    print(head["sentence"])
    print(f"Evals: {sc['passed']} of {sc['total']} passed, verdict {sc['verdict']}. Audit chains verify: {head['chains_ok']}." + (" Live scorecard recorded." if live else " No live run recorded."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
