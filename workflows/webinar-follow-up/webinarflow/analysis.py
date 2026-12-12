"""Assembles every figure the reports and the README use. Reads the answer key through validation and outcomes only."""
import collections
import copy
import statistics

from . import outcomes, validation
from .generate import load_generator_config
from .pipeline import run_all, timing_rows

ROUTE_OF_KIND = {"ae_task": "Task for the deal's AE", "csm_task": "Task for the CSM", "csm_note": "Note for the CSM", "ae_note": "Note for the AE", "sdr_task": "Task for the SDR",
                 "nurture_attended": "Nurture, attended", "nurture_no_show": "Nurture, no-show"}
CATS = ["open_deal", "customer", "target_account", "new_company_in_profile", "outside_profile", "competitor", "student_or_job_seeker", "unknown"]
CAT_LABEL = {"open_deal": "Contact on an open deal", "customer": "Customer", "target_account": "Target account", "new_company_in_profile": "New company in profile", "outside_profile": "Outside profile",
             "competitor": "Competitor", "student_or_job_seeker": "Student or job seeker", "unknown": "Unknown, held for a person"}
ROUTE_ORDER = ["Task for the deal's AE", "Task for the SDR", "Task for the CSM", "Note only (AE or CSM)", "Nurture, attended", "Nurture, no-show", "No sales follow-up", "Held for a person", "Suppressed"]


def route_of(rec):
    f = rec["follow_up"]
    if f.startswith("suppressed") or f.startswith("recent_touch"):
        return "Suppressed"
    if f.startswith("no_follow_up"):
        return "No sales follow-up"
    if f.startswith("held_for_review"):
        return "Held for a person"
    kinds = [a["kind"] for a in rec["actions"]]
    for k, label in (("ae_task", "Task for the deal's AE"), ("sdr_task", "Task for the SDR"), ("csm_task", "Task for the CSM")):
        if k in kinds:
            return label
    if "nurture_attended" in kinds:
        return "Nurture, attended"
    if "nurture_no_show" in kinds and not any(k in kinds for k in ("ae_note",)):
        return "Nurture, no-show"
    if kinds:
        return "Note only (AE or CSM)"
    return "Suppressed"


def event_metrics(wid, result):
    ctx = result["ctx"]
    w = ctx.webinars[wid]
    built = result["webinars"][wid]
    recs = built["recs"]
    ic = built["intake"]["counts"]
    m = {"webinar": w, "rows_in": ic["rows_in"], "rejected": ic["rejected"], "internal": ic["internal"], "registrants": len(recs), "attended": sum(1 for r in recs if r["reg"]["attended"]),
         "merged_away": ic["kept_rows"] - ic["registrants"]}
    by = {c: collections.Counter() for c in CATS}
    for r in recs:
        c = r["cls"]["category"]
        by[c]["registered"] += 1
        by[c]["attended"] += int(r["reg"]["attended"])
        by[c]["engaged"] += int(r["reg"]["attended"] and r["eng"]["band"] in ("high", "medium"))
        by[c][route_of(r)] += 1
    m["by_category"] = by
    topics = collections.Counter()
    ex = {}
    for r in sorted(recs, key=lambda r: r["person_key"]):
        if r["reg"]["attended"] and r["reg"]["question"]:
            topics[r["topic"]] += 1
            pri = 0 if r["cls"]["category"] in ("open_deal", "customer") else 1
            if r["topic"] not in ex or pri < ex[r["topic"]][0]:
                ex[r["topic"]] = (pri, r["reg"]["question"], r["cls"]["category"])
    m["topics"] = sorted(topics.items(), key=lambda x: (-x[1], x[0]))
    m["topic_examples"] = {k: (v[1], v[2]) for k, v in ex.items()}
    deals = {}
    for r in recs:
        d = r["cls"]["deal"]
        if r["cls"]["category"] == "open_deal" and d:
            e = deals.setdefault(d["deal_id"], {"deal": d, "account_id": r["cls"]["account_id"], "attended": 0, "registered": 0, "asked": 0, "asked_pricing": 0})
            e["registered"] += 1
            e["attended"] += int(r["reg"]["attended"])
            e["asked"] += int(bool(r["reg"]["attended"] and r["reg"]["question"]))
            e["asked_pricing"] += int(r["topic"] == "pricing" and r["reg"]["attended"])
    touched = sorted((e for e in deals.values() if e["attended"]), key=lambda e: (-e["deal"]["amount_eur"], e["deal"]["deal_id"]))
    m["deals_touched"] = touched
    m["deals_registered_only"] = sorted((e for e in deals.values() if not e["attended"]), key=lambda e: e["deal"]["deal_id"])
    m["review"] = [r for r in recs if r["follow_up"].startswith("held_for_review")]
    m["review_high"] = sum(1 for r in m["review"] if (ctx.crm.open_deal(r["match"]["guess_account_id"], w["end"]) if r["match"]["guess_account_id"] else None) and r["eng"]["band"] in ("high", "medium"))
    return m


def timing_summary(rows, target_hours=4.0, last_hour_from="16:30"):
    """Besides the working-hours count, two plainer views: clock hours from the event end to the queue time, and tasks that count as fast although they were queued in the last hour of the working day."""
    grp = [r for r in rows if r["target_group"] == "yes"]
    ok = [r for r in grp if r["within_target"] == "yes"]
    clock_ok = [r for r in grp if float(r["clock_hours"]) <= target_hours]
    last_hour = [r for r in ok if r["queued_at"][11:16] >= last_hour_from]
    wh = [float(r["working_hours"]) for r in grp]
    by_kind = {}
    for k in ("ae_task", "sdr_task"):
        g = [r for r in grp if r["kind"] == k]
        by_kind[k] = {"n": len(g), "within": sum(1 for r in g if r["within_target"] == "yes")}
    nur = [r for r in rows if r["kind"].startswith("nurture")]
    return {"n": len(grp), "within": len(ok), "median_wh": statistics.median(wh) if wh else 0.0, "max_wh": max(wh) if wh else 0.0, "clock_within": len(clock_ok), "last_hour_within": len(last_hour), "last_hour_from": last_hour_from, "by_kind": by_kind, "n_nurture": len(nur)}


def counterfactual(result, cfg, inputs_dir=None, only=None):
    """The same run with 'engaged' meaning attended. Returns how many registrants would be routed differently."""
    c2 = copy.deepcopy(cfg)
    c2["score"]["engaged_rule"] = "attended"
    alt = run_all(c2, inputs_dir=inputs_dir, only=only)
    base = {rec["person_key"]: rec for b in result["webinars"].values() for rec in b["recs"]}
    changed, to_sdr, _outcomes_changed = [], 0, []
    for b in alt["webinars"].values():
        for rec in b["recs"]:
            o = base[rec["person_key"]]
            if route_of(o) != route_of(rec):
                changed.append((o["person_key"], route_of(o), route_of(rec)))
                to_sdr += int(route_of(rec) == "Task for the SDR")
    return {"changed": len(changed), "moved_into_sdr": to_sdr, "keys": [c[0] for c in changed], "sdr_tasks_base": sum(1 for t in result["store"].data["task"].values() if t["kind"] == "sdr_task" and t["status"] == "open"),
            "sdr_tasks_alt": sum(1 for t in alt["store"].data["task"].values() if t["kind"] == "sdr_task" and t["status"] == "open")}


def build_all(result, answer_dir, cfg, with_counterfactual=True, inputs_dir=None):
    gcfg = load_generator_config()
    R = {"cfg": cfg, "result": result}
    R["validation"] = validation.validate(result, answer_dir)
    R["timing_rows"] = timing_rows(result["ctx"], result["store"], result["webinars"])
    cl = cfg["clock"]
    wend = int(cl["work_end"][:2]) * 60 + int(cl["work_end"][3:]) - 60
    R["timing"] = timing_summary(R["timing_rows"], float(cl["target_working_hours"]), f"{wend // 60:02d}:{wend % 60:02d}")
    R["events"] = {wid: event_metrics(wid, result) for wid in result["webinars"]}
    R["sim_rows"] = outcomes.simulate(result, answer_dir, gcfg, cfg)
    R["outcomes"] = outcomes.analyse(R["sim_rows"], cfg)
    R["counterfactual"] = counterfactual(result, cfg, inputs_dir) if with_counterfactual else None
    allrecs = [rec for b in result["webinars"].values() for rec in b["recs"]]
    R["routes"] = collections.Counter(route_of(r) for r in allrecs)
    R["by_category_all"] = collections.Counter(r["cls"]["category"] for r in allrecs)
    R["totals"] = {"rows_in": sum(e["rows_in"] for e in R["events"].values()), "registrants": len(allrecs), "attended": sum(1 for r in allrecs if r["reg"]["attended"]),
                   "rejected": sum(e["rejected"] for e in R["events"].values()), "internal": sum(e["internal"] for e in R["events"].values())}
    lookups = sum(b["enrich_lookups"] for b in result["webinars"].values())
    avoided = sum(b["enrich_avoided"] for b in result["webinars"].values())
    R["enrichment"] = {"lookups": lookups, "avoided": avoided}
    return R
