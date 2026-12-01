"""Volume: alerts per rep per calendar day at each stage, and the cap at several values."""
import copy
from collections import Counter, defaultdict
from datetime import datetime, timedelta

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


BURST_MIN = 10   # items of one type on one account in one day that count as a burst in the volume tables


def _share(a, b):
    return a / b if b else 0.0


def extras(result, ctx, cfg):
    """What sits behind the headline volume numbers: the pre-cap maximum, bursts, reps, weekdays and weekends, shares of the reduction."""
    reps = ae_ids(ctx)
    days = list(daterange(cfg["window"]["start"], cfg["window"]["end"]))
    cap = cfg["routing"]["daily_cap"]
    loads = per_rep_day(result, ctx)
    weekdays = [d for d in days if d.weekday() < 5]
    out = {"weekdays": len(weekdays), "weekend_days": len(days) - len(weekdays), "reps": len(reps), "days": len(days), "cap": cap}
    # pre-cap and post-cap maxima, by receiving rep
    got = Counter()
    for a in result["alerts"]:
        got[(a["receiver"], a["arrived_at"].date())] += 1
    out["pre_cap_max_receiver"] = max(got.values()) if got else 0
    out["pre_cap_rep_days_over_cap"] = sum(1 for v in got.values() if v > cap)
    out["pre_cap_max_owner"] = max(loads["scored"].values()) if loads["scored"] else 0
    # bursts: items of one type on one account on one day, as the pipeline sees them
    groups = Counter()
    owner_of = {a: v["owner"] for a, v in ctx.accounts.items()}
    removed_by_dedupe = Counter()
    for d in result["decisions"]:
        if not d["account_id"]:
            continue
        key = (d["account_id"], d["type"], datetime.fromisoformat(d["arrived_at"]).date())
        groups[key] += 1
        if d["final_stage"] == "dedupe":
            removed_by_dedupe[key] += 1
    big = {k for k, v in groups.items() if v >= BURST_MIN}
    matched_total = sum(groups.values())
    burst_items = sum(groups[k] for k in big)
    out["burst"] = {"min": BURST_MIN, "groups": len(big), "items": burst_items, "share": _share(burst_items, matched_total),
                    "kept": len(big), "largest": max(groups.values()) if groups else 0,
                    "mean_without": (matched_total - burst_items + len(big)) / (len(reps) * len(days)),
                    "mean_with": matched_total / (len(reps) * len(days))}
    # the busiest rep-day at the matched stage, and what it is made of
    m = loads["matched"]
    top_key = max(sorted(m), key=lambda k: m[k])
    on_day = Counter()
    for k, v in groups.items():
        if owner_of[k[0]] == top_key[0] and k[2] == top_key[1]:
            on_day[k] = v
    out["busiest"] = {"rep": top_key[0], "day": top_key[1], "items": m[top_key], "largest_group": max(on_day.values()),
                      "largest_type": max(on_day, key=lambda k: on_day[k])[1], "after_dedupe": loads["deduped"][top_key],
                      "after_dedupe_max": max(loads["deduped"].values()), "groups_on_day": len(on_day)}
    # per rep
    rows = []
    owned = Counter(owner_of.values())
    matched_by_rep = Counter()
    for (r, _), v in loads["matched"].items():
        matched_by_rep[r] += v
    alerts_by_rep = Counter(a["receiver"] for a in result["alerts"])
    owned_alerts = Counter(owner_of[a["account_id"]] for a in result["alerts"])
    for r in sorted(set(reps) | set(alerts_by_rep)):
        mx = max([v for (rr, _), v in got.items() if rr == r], default=0)
        at_cap = sum(1 for (rr, _), v in got.items() if rr == r and v >= cap)
        rows.append({"rep": r, "accounts": owned[r], "matched": matched_by_rep[r], "alerts": alerts_by_rep[r], "owned_alerts": owned_alerts[r],
                     "mean": alerts_by_rep[r] / len(days), "max": mx, "days_at_cap": at_cap})
    out["per_rep"] = rows
    # weekdays and weekends, by arrival date, AE rep-days only
    wk = []
    for key, label in STAGE_ROWS[:4]:
        c = loads[key]
        wd = sum(v for (r, d), v in c.items() if r in reps and d.weekday() < 5)
        we = sum(v for (r, d), v in c.items() if r in reps and d.weekday() >= 5)
        wk.append({"label": label, "weekday": wd, "weekend": we, "share_weekend": _share(we, wd + we),
                   "mean_calendar": (wd + we) / (len(reps) * len(days)), "mean_weekday_equivalent": (wd + we) / (len(reps) * len(weekdays))})
    out["weekday_rows"] = wk
    # alerts decided: if weekend alerts wait for Monday, how many rep-days exceed the cap
    rolled = Counter()
    for a in result["alerts"]:
        d = a["arrived_at"].date()
        while d.weekday() >= 5:
            d = d + timedelta(days=1)
        rolled[(a["receiver"], d)] += 1
    out["rolled_max"] = max(rolled.values()) if rolled else 0
    out["rolled_over_cap"] = sum(1 for v in rolled.values() if v > cap)
    out["rolled_rep_days"] = len(reps) * len(weekdays)
    # share of the reduction
    rows_by_stage = {r["stage"]: r for r in result["stages"]["rows"]}
    removed = {s: sum(r["removed"].values()) for s, r in rows_by_stage.items()}
    from_matched = removed["dedupe"] + removed["suppression"] + removed["scoring"] + removed["routing"]
    from_all = sum(removed.values())
    out["reduction"] = {"from_matched": from_matched, "from_all": from_all, "removed": removed, "digest": result["stages"]["digest"], "alerts": len(result["alerts"])}
    return out
