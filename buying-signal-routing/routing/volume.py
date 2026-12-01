"""Volume: alerts per rep per calendar day at each stage, and the cap at several values."""
import copy
from collections import Counter, defaultdict

from .common import daterange
from .pipeline import run_pipeline

STAGE_ROWS = [
    ("matched", "Matched to an account (what reps get today)"),
    ("deduped", "After dedupe"),
    ("suppressed", "After suppression"),
    ("scored", "After scoring (alert decided)"),
    ("instant", "After the cap: individual alerts"),
    ("digest", "After the cap: digest items"),
]


def ae_ids(ctx):
    return sorted(r for r, v in ctx.reps.items() if v["role"] == "Account Executive")


def per_rep_day(result, ctx):
    """For each stage: Counter of (rep, date) -> items. Before routing the rep is the account owner on record."""
    owner = {a: v["owner"] for a, v in ctx.accounts.items()}
    out = {k: Counter() for k, _ in STAGE_ROWS}
    from datetime import datetime
    for d in result["decisions"]:
        if not d["account_id"]:
            continue
        day = datetime.fromisoformat(d["arrived_at"]).date()
        key = (owner[d["account_id"]], day)
        out["matched"][key] += 1
        if d["final_stage"] not in ("dedupe",):
            out["deduped"][key] += 1
        if d["final_stage"] in ("scoring", "routing", "alert"):
            out["suppressed"][key] += 1
        if d["final_stage"] in ("routing", "alert"):
            out["scored"][key] += 1
    for a in result["alerts"]:
        out["instant" if a["delivery"] == "instant" else "digest"][(a["receiver"], a["arrived_at"].date())] += 1
    return out


def percentile(values, q):
    v = sorted(values)
    if not v:
        return 0
    return v[min(len(v) - 1, int(q * len(v)))]


def stage_table(result, ctx, cfg):
    """One row per stage: total, mean, 95th percentile and maximum per rep-day (all AE-days, zeros included), share above the cap."""
    reps = ae_ids(ctx)
    days = list(daterange(cfg["window"]["start"], cfg["window"]["end"]))
    cap = cfg["routing"]["daily_cap"]
    loads = per_rep_day(result, ctx)
    rows = []
    for key, label in STAGE_ROWS:
        c = loads[key]
        vals = [c.get((r, d), 0) for r in reps for d in days]
        rows.append({"stage": key, "label": label, "total": sum(vals), "mean": sum(vals) / len(vals), "p95": percentile(vals, 0.95),
                     "max": max(vals), "share_over_cap": sum(1 for v in vals if v > cap) / len(vals),
                     "share_any": sum(1 for v in vals if v > 0) / len(vals), "dist": Counter(min(v, 6) for v in vals)})
    return {"rows": rows, "rep_days": len(reps) * len(days), "reps": len(reps), "days": len(days), "cap": cap}


def stage_reasons(result):
    """What each stage removed, and the reason codes."""
    return result["stages"]["rows"]


def cap_sensitivity(ctx, raw_rows, cfg):
    """Re-run the pipeline at several cap values. Reports instant alerts, digest items and rep-days at the cap."""
    out = []
    for cap in cfg["routing"]["cap_sensitivity"]:
        c = copy.deepcopy(cfg)
        c["routing"]["daily_cap"] = cap
        r = run_pipeline(ctx, raw_rows, c, simulate=False)
        load = Counter((a["receiver"], a["arrived_at"].date()) for a in r["alerts"] if a["delivery"] == "instant")
        over = {(a["receiver"], a["arrived_at"].date()) for a in r["alerts"] if a["delivery"] == "digest"}
        reps, days = len(ae_ids(ctx)), len(list(daterange(cfg["window"]["start"], cfg["window"]["end"])))
        out.append({"cap": cap, "alerts": len(r["alerts"]), "instant": r["stages"]["instant"], "digest": r["stages"]["digest"],
                    "rep_days_over": len(over), "share_rep_days_over": len(over) / (reps * days),
                    "digest_share": r["stages"]["digest"] / max(1, len(r["alerts"]))})
    return out
