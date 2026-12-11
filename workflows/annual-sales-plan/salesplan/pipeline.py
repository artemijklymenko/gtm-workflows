"""Run the whole plan and return every table."""
import os

from . import baseline as B
from . import capacity as C
from . import config as K
from . import dataio
from . import quota as Q
from . import scenarios as S
from . import territory as T


def month_label(cfg, m):
    return "%d-%02d" % (cfg["plan_year"], m)


def run(cfg, data_dir=None):
    """Build the plan from cfg and the shared data. Pure: no files are written here."""
    data_dir = data_dir or os.path.join(K.find_root(), "data", "out")
    data = dataio.load(data_dir, cfg)
    if not B.booked(data, cfg):
        raise K.PlanError("No won deal closed inside the window remains after validation, so there is no baseline to plan from. "
                          "Check the outcome and close date columns of deals.csv.")
    base = B.build(data, cfg)
    season = B.seasonality(data, cfg)
    existing = C.existing_slots(data, cfg)
    p = C.params(cfg)
    tgt = C.targets(cfg, base)
    factors = T.size_factors(data, cfg, base)
    scored = T.score_accounts(data, cfg, base, factors)
    support, seg_pot, avg_pot = T.hire_support(base, scored, cfg, base["slots"])
    hires, hire_summary = C.plan_hires(cfg, base, season, existing, tgt, p, support)
    ev = C.evaluate(base, season, existing, hires, tgt, p)
    ev0 = C.evaluate(base, season, existing, [], tgt, p)
    terr = T.rebalance(data, cfg, scored, hires)
    for i, m in enumerate(terr["moves"], start=1):
        m["move_no"] = i
        m["reason"] = T.move_reason(m, data, cfg, terr)
    quotas = Q.build(data, cfg, terr, hires, tgt, p["ramp"])
    scen = S.scenario_table(cfg, base, season, existing, hires, tgt)
    sens, sens_base = S.sensitivity(cfg, data, base, season, existing, hires)
    floors = S.support_floor_table(cfg, base, season, existing, tgt, scored, p)
    refine, least = S.refinements(cfg, data, base, season, existing, hires, tgt, scored, terr, quotas, factors)
    # hire value by start month, for the first planned hire's segment (or the largest gap)
    seg_for_curve = max(hire_summary, key=lambda r: r["gap"])["segment"]
    curve = [(m, C.hire_contribution(base, season, seg_for_curve, m, p)) for m in C.MONTHS]
    res = {"cfg": cfg, "data": data, "base": base, "season": season, "existing": existing, "params": p,
            "target": tgt, "factors": factors, "scored": scored, "support": support, "seg_potential": seg_pot,
            "avg_potential_per_slot": avg_pot, "hires": hires, "hire_summary": hire_summary, "eval": ev,
            "eval_no_hires": ev0, "territory": terr, "quotas": quotas, "scenarios": scen, "sensitivity": sens,
            "sensitivity_base": sens_base, "support_floors": floors, "refinements": refine, "least_refinement": least,
            "curve": curve, "curve_segment": seg_for_curve,
            "monthly": C.monthly_table(base, season, tgt, ev["detail"], p)}
    res["quota_sheet"] = quota_sheet(res)
    res["quota_sheet_managers"] = [r for r in res["quota_sheet"] if r["role"] in ("Sales Manager", "VP Sales")]
    return res


def quota_sheet(res):
    """One row per AE, hire, manager and the VP, with quota, last year and notes."""
    data, terr, q, base = res["data"], res["territory"], res["quotas"], res["base"]
    bookings = {r["rep_id"]: r["bookings"] for r in base["reps"]}
    rows = []
    hires = {h["hire_id"]: h for h in res["hires"]}
    for r in q["rows"]:
        k = r["rep_id"]
        if k in hires:
            h = hires[k]
            ident = {"name": "New AE %s" % k, "role": "Account Executive (new hire)", "segments": h["segment"],
                     "start": "%d-%02d" % (res["cfg"]["plan_year"], h["planned_start"])}
        else:
            a = data["aes"][k]
            ident = {"name": a["name"], "role": "Account Executive", "segments": ";".join(a["segments"]),
                     "start": a["start_date"].isoformat()}
        rows.append({"rep_id": k, "name": ident["name"], "role": ident["role"], "manager_id": r["manager_id"],
                     "segments": ident["segments"], "start": ident["start"],
                     "accounts_before": terr["n_accounts_before"][k], "accounts_after": terr["n_accounts"][k],
                     "potential_before": terr["before"][k], "potential_after": terr["after"][k],
                     "fy2026_bookings": bookings.get(k, 0.0), "last_year_quota": r["last_year"],
                     "unclamped_quota": r["raw"], "quota": r["quota"], "change_pct": r["change_pct"],
                     "productive_share": r["productive_share"], "note": r["note"]})
    team = {}
    for r in rows:
        team.setdefault(r["manager_id"], []).append(r)
    for rep in data["reps"]:
        if rep["role"] == "Sales Manager":
            t = team.get(rep["rep_id"], [])
            ly = sum(x["last_year_quota"] or 0 for x in t)
            rows.append({"rep_id": rep["rep_id"], "name": rep["name"], "role": "Sales Manager", "manager_id": rep["manager_id"],
                         "segments": "", "start": rep["start_date"].isoformat(),
                         "accounts_before": sum(x["accounts_before"] for x in t), "accounts_after": sum(x["accounts_after"] for x in t),
                         "potential_before": sum(x["potential_before"] for x in t), "potential_after": sum(x["potential_after"] for x in t),
                         "fy2026_bookings": sum(x["fy2026_bookings"] for x in t), "last_year_quota": ly or None,
                         "unclamped_quota": sum(x["unclamped_quota"] for x in t), "quota": sum(x["quota"] for x in t),
                         "change_pct": None, "productive_share": None, "note": "sum of %d AEs including new hires" % len(t)})
    vp = [x for x in data["reps"] if x["role"] == "VP Sales"]
    if vp:
        mrows = [r for r in rows if r["role"] == "Sales Manager"]
        rows.append({"rep_id": vp[0]["rep_id"], "name": vp[0]["name"], "role": "VP Sales", "manager_id": "", "segments": "",
                     "start": vp[0]["start_date"].isoformat(),
                     "accounts_before": sum(x["accounts_before"] for x in mrows), "accounts_after": sum(x["accounts_after"] for x in mrows),
                     "potential_before": sum(x["potential_before"] for x in mrows), "potential_after": sum(x["potential_after"] for x in mrows),
                     "fy2026_bookings": sum(x["fy2026_bookings"] for x in mrows), "last_year_quota": sum(x["last_year_quota"] or 0 for x in mrows) or None,
                     "unclamped_quota": sum(x["unclamped_quota"] for x in mrows), "quota": sum(x["quota"] for x in mrows),
                     "change_pct": None, "productive_share": None, "note": "sum of both teams"})
    order = {"VP Sales": 0, "Sales Manager": 1}
    rows.sort(key=lambda r: (order.get(r["role"], 2), r["manager_id"], r["rep_id"]) if r["role"] not in order else (order[r["role"]], "", r["rep_id"]))
    return rows
