"""Simulated meetings and the backtest. Reads the answer key (the latent draw), so it belongs with validation and never with the pipeline.

The meeting draw is planted by the generator. Nothing here is an observation of real people.
"""
import math
import random
from pathlib import Path

from .common import read_csv
from .pipeline import timing_rows

HUMAN_KINDS = ("ae_task", "sdr_task", "csm_task")


def simulate(result, answer_dir, gcfg, cfg):
    """One row per registrant: the follow-up it got, the planted probability and the simulated meeting."""
    truth = {r["reg_id"]: r for r in read_csv(Path(answer_dir) / "registrant_truth.csv")}
    up = gcfg["follow_up_uplift"]
    ctx = result["ctx"]
    times = {}
    for r in timing_rows(ctx, result["store"], result["webinars"]):
        if r["kind"] in HUMAN_KINDS:
            times[r["person_key"]] = (r["kind"], float(r["working_hours"]), r["within_target"])
    rows = []
    for wid, built in result["webinars"].items():
        for rec in built["recs"]:
            reg, eng = rec["reg"], rec["eng"]
            t = truth[[i for i in reg["reg_ids"] if i in truth][0]]
            engaged = reg["attended"] and eng["band"] in ("high", "medium")
            kind, wh, within = times.get(rec["person_key"], ("", None, ""))
            relevant = bool(reg["question"] or reg["poll_replacing"] or reg["poll_timeline"])
            uplift = 1.0
            if engaged and kind:
                uplift = 1.0 + up["max"] * math.exp(-wh / up["decay_hours"]) * (1.0 if relevant else up["relevance_half"])
            p = min(0.95, float(t["p_meeting_base"]) * uplift)
            rows.append({"webinar_id": wid, "person_key": rec["person_key"], "category": rec["cls"]["category"], "truth_category": t["truth_category"], "band": eng["band"], "score": eng["score"],
                         "attended": int(reg["attended"]), "share_watched": round(rec["share"], 3), "asked_question": int(bool(reg["question"])), "follow_up_kind": kind,
                         "working_hours_to_visible": "" if wh is None else f"{wh:.2f}", "within_target": within, "relevant": int(relevant), "p_base": t["p_meeting_base"],
                         "uplift": f"{uplift:.3f}", "p_meeting": f"{p:.4f}", "simulated_meeting": int(float(t["draw_u"]) < p)})
    return rows


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, round((c - h) / d, 12)), min(1.0, round((c + h) / d, 12)))


def rate_row(label, rows, min_cell):
    n = len(rows)
    k = sum(r["simulated_meeting"] for r in rows)
    lo, hi = wilson(k, n)
    return {"label": label, "n": n, "meetings": k, "rate": k / n if n else 0.0, "lo": lo, "hi": hi, "too_small": n < min_cell}


def auc(scores, labels):
    """Probability that a random positive outranks a random negative. Ties count one half."""
    pairs = sorted(zip(scores, labels), key=lambda x: x[0])
    ranks, i = [0.0] * len(pairs), 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        for k in range(i, j + 1):
            ranks[k] = (i + j) / 2 + 1
        i = j + 1
    pos = sum(1 for _, l in pairs if l)
    neg = len(pairs) - pos
    if not pos or not neg:
        return float("nan")
    rsum = sum(r for r, (_, l) in zip(ranks, pairs) if l)
    return (rsum - pos * (pos + 1) / 2) / (pos * neg)


def bootstrap_diff(rows, cfg, key_a, key_b):
    """AUC(key_a) minus AUC(key_b) on the same rows, with a 95 percent interval from resampling people."""
    rng = random.Random(cfg["outcomes"]["bootstrap_seed"])
    labs = [r["simulated_meeting"] for r in rows]
    a = [float(r[key_a]) for r in rows]
    b = [float(r[key_b]) for r in rows]
    point = auc(a, labs) - auc(b, labs)
    diffs = []
    n = len(rows)
    for _ in range(cfg["outcomes"]["bootstrap_resamples"]):
        idx = [rng.randrange(n) for _ in range(n)]
        l = [labs[i] for i in idx]
        if not any(l) or all(l):
            continue
        diffs.append(auc([a[i] for i in idx], l) - auc([b[i] for i in idx], l))
    diffs.sort()
    lo, hi = (diffs[int(0.025 * len(diffs))], diffs[int(0.975 * len(diffs)) - 1]) if len(diffs) > 20 else (float("nan"), float("nan"))
    return point, lo, hi


def analyse(rows, cfg):
    mc = cfg["outcomes"]["min_cell"]
    A = {"base": rate_row("all registrants", rows, mc)}
    A["by_category"] = [rate_row(c, [r for r in rows if r["category"] == c], mc) for c in ("open_deal", "customer", "target_account", "new_company_in_profile", "unknown", "outside_profile", "competitor", "student_or_job_seeker")]
    A["by_band"] = [rate_row(b, [r for r in rows if r["band"] == b], mc) for b in ("high", "medium", "low", "none")]
    routable = [r for r in rows if r["category"] in ("open_deal", "customer", "target_account", "new_company_in_profile")]
    attendees = [r for r in routable if r["attended"]]
    A["populations"] = {"all": len(rows), "routable": len(routable), "routable_attendees": len(attendees)}
    for name, pop in (("all", rows), ("routable", routable), ("routable_attendees", attendees)):
        d = {"n": len(pop), "meetings": sum(r["simulated_meeting"] for r in pop)}
        for key in ("score", "attended", "share_watched", "asked_question"):
            vals = [float(r[key]) for r in pop]
            d["auc_" + key] = auc(vals, [r["simulated_meeting"] for r in pop]) if pop else float("nan")
        if name != "routable_attendees":
            d["diff_score_minus_attended"] = bootstrap_diff(pop, cfg, "score", "attended")
        else:
            d["diff_score_minus_share_watched"] = bootstrap_diff(pop, cfg, "score", "share_watched")
        A["auc_" + name] = d
    engaged = [r for r in rows if r["attended"] and r["band"] in ("high", "medium")]
    human = [r for r in engaged if r["follow_up_kind"]]
    A["engaged_human"] = {"fast": rate_row("queued within the target", [r for r in human if r["within_target"] == "yes"], mc),
                          "slow": rate_row("queued later", [r for r in human if r["within_target"] == "no"], mc),
                          "none": rate_row("no human follow-up", [r for r in engaged if not r["follow_up_kind"]], mc),
                          "csm_or_other": rate_row("target group not applicable", [r for r in human if r["within_target"] == ""], mc)}
    return A
