"""Write every report and chart after a run. Returns the numbers the README and build.yaml quote."""
from pathlib import Path

from . import charts, evalrun, patterns, validate
from .pipeline import default_client


def write_all(target, root, cfg, result):
    target = Path(target)
    rd = target / "reports"
    (rd / "charts").mkdir(parents=True, exist_ok=True)
    pb = result["playbook"]
    ev, esum = evalrun.write_report(target, root, cfg, default_client(), pb, rd)
    rows, fa, vsum = validate.write_report(target, result["reviews"], rd)
    from .pipeline import summarise
    summary = summarise(result)
    patterns.write_report(result["reviews"], pb, summary, rd)
    charts.outcomes_by_type(vsum, rd / "charts" / "baseline_outcomes_by_change_type.png")
    charts.escalations(vsum, rd / "charts" / "escalations_avoided_and_missed.png")
    _, ranked, _, _ = patterns.build(result["reviews"], pb)
    charts.most_changed(ranked, len(result["reviews"]), rd / "charts" / "most_changed_clauses.png")
    import json
    (rd / "validation_summary.json").write_text(json.dumps(vsum, sort_keys=True, indent=2) + "\n")
    return {"eval": {k: esum[k] for k in ("cases", "passed", "missed_approver", "harmless_escalated_rate", "alignment_accuracy", "verdict")},
            "validation": {k: vsum[k] for k in ("substantive_planted", "found", "needing_an_approver", "needing_an_approver_reached_one", "routine_planted",
                                                 "routine_handled_without_an_approver", "routine_escalated", "false_alarms")}}
