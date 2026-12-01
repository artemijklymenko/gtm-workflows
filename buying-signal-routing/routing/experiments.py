"""One rule changed at a time, each alone against the unchanged baseline, with the hypothesis fixed before the run.

DESIGN.md section 7 gives the method. Each experiment here changes one switch in the config copy (never in `config.yaml`),
re-runs the pipeline on the same signals and compares with the baseline. The hypotheses below, with the ranges that would
make each one hold, were written and committed before any experiment was run (CHANGELOG 26). They are in-sample on
synthetic data, not applied, and for the owner to decide.

This module never reads the answer file. The planted-signal counts need it, so they are added by the validation step
(`validation.experiments_md`), which writes `reports/EXPERIMENTS.md`.
"""
from collections import Counter

from .common import daterange
from .pipeline import run_pipeline
from .volume import ae_ids
from .whatif import change_config, compare_rules

BASE_DAYS = 14   # the recently-alerted window, for the repeat-alert count

# Each check: (metric, low, high, plain words). A check holds when low <= value <= high.
EXPERIMENTS = [
    {
        "id": "a",
        "title": "A website visit cannot alert on its own",
        "change": (["scoring", "solo_blocked_types"], ["web_visit"]),
        "plain": "`scoring.solo_blocked_types` set to `web_visit`: a website visit alerts only if another signal type is already on the account within the stacking window of 30 days.",
        "hypothesis": [
            "Most website alerts are alone on their account, so removing them cuts the alerts by about half.",
            "Most of the wrong-account alerts are website visits, so they fall by most of the 66 that sit on website alerts.",
            "Fewer website alerts block later signals as recently alerted, so more planted signals reach an alert.",
            "Alerts per rep per day fall to between 0.15 and 0.30, against 0.430 at baseline.",
            "The hit rate of the alerts that are left rises. This is circular, because the removed alerts are the noise type.",
        ],
        "checks": [
            ("alerts_change_pct", -65.0, -35.0, "alerts fall by 35% to 65%"),
            ("wrong_account_change", -67, -40, "wrong-account alerts fall by 40 or more"),
            ("tied_reach_change", 5, 56, "planted signals that reach an alert rise by 5 to 56"),
            ("mean_per_rep_day", 0.15, 0.30, "alerts per rep per day fall to 0.15 to 0.30"),
            ("kept_rate_minus_base", 0.0, 100.0, "the hit rate of the kept alerts is above the baseline hit rate (circular: removing the noise type raises the hit rate of what is kept, whichever way the data fall)"),
        ],
        "worse_to_watch": "A real buyer's first visible sign may be a visit, and a rule that waits for a second signal delays or loses it. This data cannot show that, because website visits were planted with no tie to deals.",
    },
    {
        "id": "b",
        "title": "A new hire or a job advert may break through the 14-day recently-alerted window",
        "change": (["suppression", "breakthrough_types"], ["new_hire", "job_advert"]),
        "plain": "`suppression.breakthrough_types` set to `new_hire` and `job_advert`: these two types skip the recently-alerted rule, and the other types do not.",
        "hypothesis": [
            "Alerts rise by 100 to 300, because the two types are the ones the window blocks most often.",
            "Planted signals that reach an alert rise by 10 to 40, because the window blocks 89 of them.",
            "Alerts per rep per day rise to 0.47 to 0.56, and the digest grows from 10 to between 15 and 60 items.",
            "Repeat alerts (an alert within 14 days of an earlier one on the same account) go from none to between 80 and 300.",
            "The alerts that are added hit at about the base rate (25% to 45%), because most of them are not tied to a deal.",
            "Wrong-account alerts change by fewer than 10.",
        ],
        "checks": [
            ("alerts_change", 100, 300, "alerts rise by 100 to 300"),
            ("tied_reach_change", 10, 40, "planted signals that reach an alert rise by 10 to 40"),
            ("mean_per_rep_day", 0.47, 0.56, "alerts per rep per day rise to 0.47 to 0.56"),
            ("digest_items", 15, 60, "the digest grows to 15 to 60 items"),
            ("repeat_alerts", 80, 300, "repeat alerts rise to 80 to 300"),
            ("added_rate", 25.0, 45.0, "the added alerts hit at 25% to 45%"),
            ("wrong_account_change", -9, 9, "wrong-account alerts change by fewer than 10"),
        ],
        "worse_to_watch": "A second alert on an account within 14 days is the repeat that the window was built to stop. Whether reps would read it is not in this data.",
    },
]


def repeat_alerts(alerts, days=BASE_DAYS):
    """Alerts that follow an earlier alert on the same account by at most `days` days."""
    last, n = {}, 0
    for a in sorted(alerts, key=lambda a: (a["arrived_at"], a["row"])):
        d = a["arrived_at"].date()
        if a["account_id"] in last and (d - last[a["account_id"]]).days <= days:
            n += 1
        last[a["account_id"]] = d
    return n


def volume_metrics(result, ctx, cfg):
    reps, days = ae_ids(ctx), list(daterange(cfg["window"]["start"], cfg["window"]["end"]))
    got = Counter((a["receiver"], a["arrived_at"].date()) for a in result["alerts"])
    return {"alerts": len(result["alerts"]), "mean_per_rep_day": len(result["alerts"]) / (len(reps) * len(days)),
            "max_pre_cap": max(got.values()) if got else 0, "digest_items": result["stages"]["digest"],
            "repeat_alerts": repeat_alerts(result["alerts"])}


def run_experiments(ctx, raw_rows, cfg, base):
    """Run each experiment alone. Returns a list of dicts with the spec, the new result and the pipeline-side numbers."""
    out = []
    for spec in EXPERIMENTS:
        path, value = spec["change"]
        new = run_pipeline(ctx, raw_rows, change_config(cfg, path, value), simulate=False)
        out.append({"spec": spec, "result": new, "cmp": compare_rules(base, new, ctx, cfg), "volume": volume_metrics(new, ctx, cfg)})
    return out
