"""Reports and charts: plan cost, rep summary, component value, and the headline numbers every README figure comes from."""
from decimal import Decimal

from . import charts, plancost
from .common import dec, fmt, month_of, quarter_of, write_csv
from .engine import GROUP

GROUP_LABEL = {"base": "Base rate and lower tiers", "accelerator": "Accelerators", "bonus": "Bonuses (multi-year, Qualified, ramp)",
               "sdr_share": "SDR share of sourced deals", "manager": "Manager team rate", "clawback": "Clawbacks", "dispute": "Resolved disputes"}
SHORT_LABEL = {"base": "Base and\nlower tiers", "accelerator": "Accelerators", "bonus": "Bonuses", "sdr_share": "SDR share", "manager": "Manager\nrate",
               "clawback": "Clawbacks", "dispute": "Disputes"}


def totals_by_group(lines):
    t = {}
    for x in lines:
        t[x["group"]] = t.get(x["group"], Decimal(0)) + dec(x["amount_eur"])
    return t


def rep_rows(res):
    """Per rep: role, credit in the window, quota in the window, attainment, total pay."""
    ctx = res.ctx
    pay = {}
    for x in res.ledger.lines:
        pay[x["rep_id"]] = pay.get(x["rep_id"], Decimal(0)) + dec(x["amount_eur"])
    tq = {}
    cred = {}
    from .common import add_months
    months = res.months
    for d in ctx.deals.values():
        if d.pre_window or d.ae_held:
            continue
        ae = d.plan["ae"]
        c = d.amount * (ae["short_term_factor"] if d.term < ae["short_term_months"] else 1)
        if d.sdr_id:
            c *= 1 - d.plan["sdr"]["credit_share"]
        cred[d.owner_id] = cred.get(d.owner_id, Decimal(0)) + c
    for rep in ctx.reps.values():
        if rep.role == "Account Executive" and rep.quota is not None:
            n = len(months)
            if rep.start_date:
                ff = rep.start_date if rep.start_date.day == 1 else add_months(rep.start_date.replace(day=1), 1)
                n = len([m for m in months if m >= month_of(ff)])
            tq[rep.rep_id] = rep.quota * Decimal(n) / Decimal(12)
    rows = []
    for rid in sorted(set(pay) | set(tq)):
        rep = ctx.reps[rid]
        att = (cred.get(rid, Decimal(0)) / tq[rid] * 100) if rid in tq else None
        rows.append({"rep_id": rid, "name": rep.name, "role": rep.role, "credit_eur": str(cred.get(rid, Decimal(0)).quantize(Decimal("0.01"))),
                     "quota_in_window_eur": str(tq[rid].quantize(Decimal("0.01"))) if rid in tq else "",
                     "attainment_pct": str(att.quantize(Decimal("0.1"))) if att is not None else "", "total_pay_eur": str(pay.get(rid, Decimal(0)))})
    return rows


def headline(res, cost_rows, actual_att, comps):
    lines = res.ledger.lines
    ctx = res.ctx
    total = sum((dec(x["amount_eur"]) for x in lines), Decimal(0))
    win = [d for d in ctx.deals.values() if not d.pre_window]
    book = sum((d.amount for d in win), Decimal(0))
    kinds = {}
    for x in lines:
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    adj = [x for x in lines if x["kind"] == "adjustment"]
    claw = [x for x in lines if x["kind"] == "clawback"]
    held = sum((dec(x["amount_eur"]) for x in lines if x["needs_review"] == "true" and x["deal_id"] not in ctx.approvals), Decimal(0))
    last_acc = [r for r in res.accrual if r["month_end"] == res.months[-1]]
    stm_files = len(list((res.out / "statements").glob("*/*.md")))
    q = [e for e in res.exceptions if e["severity"] == "quarantine"]
    w = [e for e in res.exceptions if e["severity"] == "warning"]
    drift = [d for d in res.drift if d["status"] != "matches"]
    s = {
        "paid_deals": len(win), "pre_window_deals_used_for_attainment": len(ctx.deals) - len(win),
        "bookings_eur": book, "commission_total_eur": total, "cost_pct_of_bookings": (total / book * 100).quantize(Decimal("0.01")),
        "team_attainment_pct": (actual_att * 100).quantize(Decimal("0.1")),
        "lines": len(lines), "earn_lines": kinds.get("earn", 0), "adjustment_lines": len(adj), "adjustment_net_eur": sum((dec(x["amount_eur"]) for x in adj), Decimal(0)),
        "clawback_lines": len(claw), "clawback_eur": sum((dec(x["amount_eur"]) for x in claw), Decimal(0)),
        "dispute_lines": kinds.get("dispute", 0), "dispute_eur": sum((dec(x["amount_eur"]) for x in lines if x["kind"] == "dispute"), Decimal(0)),
        "statements": stm_files, "closed_months": sum(1 for m in res.info.values() if m["locked"]), "months": len(res.months),
        "quarantined_rows": len(q), "warnings": len(w),
        "held_for_review_eur": held, "accrual_at_as_of_eur": sum((dec(r["accrued_total_eur"]) for r in last_acc), Decimal(0)),
        "payroll_paid_eur": sum((dec(r["net_eur"]) for r in res.payroll), Decimal(0)),
        "reconciliation_months_agreeing": sum(1 for r in res.recon if r["status"] == "agrees"),
        "locked_months_differing_on_recompute": len(drift),
        "step_to_cut": comps[0]["component"], "step_to_cut_euros": comps[0]["euros_moved"], "step_to_cut_rules": comps[0]["rules"],
        "lowest_cost_pct": min(Decimal(r["even_cost_pct"]) for r in cost_rows), "highest_cost_pct": max(Decimal(r["spread_cost_pct"]) for r in cost_rows),
    }
    return {k: str(v) for k, v in s.items()}


def write_reports(res, build):
    cfg = res.cfg
    rep_dir = build / cfg["reports_dir"]
    (rep_dir / "charts").mkdir(parents=True, exist_ok=True)
    ctx = res.ctx
    cost_rows, actual_att = plancost.curve(ctx)
    groups = totals_by_group(res.ledger.lines)
    held = sum((dec(x["amount_eur"]) for x in res.ledger.lines if x["needs_review"] == "true" and x["deal_id"] not in ctx.approvals), Decimal(0))
    comps = plancost.components(cfg, groups, held)
    s = headline(res, cost_rows, actual_att, comps)
    reps = rep_rows(res)
    write_csv(rep_dir / "summary.csv", ["metric", "value"], [{"metric": k, "value": v} for k, v in s.items()])
    write_csv(rep_dir / "cost_curve.csv", list(cost_rows[0]), cost_rows)
    write_csv(rep_dir / "rep_summary.csv", list(reps[0]), reps)
    write_csv(rep_dir / "component_value.csv", ["component", "rules", "euros_moved", "euros_per_parameter"], comps)
    write_csv(rep_dir / "payout_by_group.csv", ["group", "eur"], [{"group": k, "eur": str(v)} for k, v in sorted(groups.items())])
    ae = sorted((r for r in reps if r["attainment_pct"]), key=lambda r: dec(r["total_pay_eur"]))
    above = [r for r in ae if dec(r["attainment_pct"]) > 100]
    share = sum((dec(r["total_pay_eur"]) for r in above), Decimal(0)) / sum((dec(r["total_pay_eur"]) for r in ae), Decimal(0)) * 100
    title1 = f"{len(above)} of {len(ae)} AEs finished above quota and took {share:.0f}% of AE pay"
    charts.attainment_and_payout([(r["name"], float(r["attainment_pct"]), float(r["total_pay_eur"])) for r in ae], title1, rep_dir / "charts" / "attainment_and_payout.png")
    order = ["base", "accelerator", "bonus", "sdr_share", "manager", "dispute", "clawback"]
    tier_share = (groups.get("base", 0) + groups.get("accelerator", 0)) / sum(groups.values()) * 100
    title2 = f"{tier_share:.0f}% of the commission bill is tiered pay on new business"
    charts.payout_by_component([(SHORT_LABEL[g], float(groups.get(g, 0))) for g in order if g in groups], title2, rep_dir / "charts" / "payout_by_component.png")
    actual_pct = float(s["cost_pct_of_bookings"])
    lo = min(min(float(r["spread_cost_pct"]), float(r["even_cost_pct"])) for r in cost_rows)
    hi = max(max(float(r["spread_cost_pct"]), float(r["even_cost_pct"])) for r in cost_rows)
    title3 = f"Cost stays between {lo:.1f}% and {hi:.1f}% of bookings from {cost_rows[0]['team_attainment_pct'].split('.')[0]}% to {cost_rows[-1]['team_attainment_pct'].split('.')[0]}% attainment"
    charts.cost_curve(cost_rows, float(actual_att * 100), actual_pct, title3, rep_dir / "charts" / "cost_curve.png")
    (rep_dir / "PLAN_COST.md").write_text(plan_cost_md(s, cost_rows, comps, groups), encoding="utf-8")
    return s, cost_rows, comps


def plan_cost_md(s, rows, comps, groups):
    out = ["# What the plan costs", "",
           "The plan is an invented example, and the bookings are synthetic. The question is the one a finance leader asks before approving a plan: "
           "what share of bookings does it pay out, and how does that change if the team does better or worse?", "",
           "## The curve", "",
           "Two ways of moving attainment. In the first, every deal paid in the twelve months is scaled by the same factor, so the gaps between reps stay as they were. "
           "In the second, every AE is placed exactly on the level in every quarter. Cost is all commission lines divided by the scaled bookings. "
           "Fixed pay (Qualified payments, ramp top-ups) does not scale, which is why the cost share turns up again at the lowest levels.", "",
           "![Cost as a share of bookings by team attainment](charts/cost_curve.png)", "",
           "| Team attainment | Cost, actual spread | Cost, every rep level |", "|---:|---:|---:|"]
    for r in rows:
        out.append(f"| {Decimal(r['team_attainment_pct']):.0f}% | {r['spread_cost_pct']}% | {r['even_cost_pct']}% |")
    out += ["", "## What the twelve months actually cost", "",
            "The twelve months are the data window, December 2025 to November 2026. The company's fiscal year is the calendar year, so this is not a fiscal year.", "",
            f"- Team attainment: {s['team_attainment_pct']}% of quota on {fmt(s['bookings_eur'])} EUR of bookings from {s['paid_deals']} paid deals.",
            f"- Commission, adjustments, disputes and clawbacks together: {fmt(s['commission_total_eur'])} EUR, which is {s['cost_pct_of_bookings']}% of bookings.", "",
            "| Component | EUR |", "|---|---:|"]
    for g, v in sorted(groups.items(), key=lambda kv: -kv[1]):
        out.append(f"| {GROUP_LABEL.get(g, g)} | {fmt(v)} |")
    out += ["", "![Payout by component](charts/payout_by_component.png)", "",
            "## Which component moves the fewest euros", "",
            "Each component was switched to a neutral setting and the whole run repeated. The euros it moved are divided by the number of plan parameters it has in `plan.yaml`. "
            "Clawback and large-deal review are not re-run. The clawback euros are the clawback lines. The large-deal review euros are the lines held for approval, "
            "which is a delay in payment and not a saving, so that row is not comparable with the others.", "",
            "| Component | Plan parameters | Euros moved | Euros per parameter |", "|---|---:|---:|---:|"]
    for c in comps:
        out.append(f"| {c['component'].replace('_', ' ')} | {c['rules']} | {fmt(c['euros_moved'])} | {fmt(c['euros_per_parameter'])} |")
    out += [""]
    return "\n".join(out)
