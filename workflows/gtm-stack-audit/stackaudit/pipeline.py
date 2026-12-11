"""The audit: load the inputs, compute, write the out/ files. Reads nothing but the input files."""
from pathlib import Path

from . import overlap, plan, renewals, rightsize, risk, rubric, usage
from .config import AuditError, eur, fmt_eur, money_short, write_csv
from .load import load_all


def f4(x):
    return "" if x is None else f"{x:.4f}"


def analyse(inputs_dir, cfg, repo=None):
    data = load_all(Path(inputs_dir), cfg, repo)
    if not data.contracts:
        raise AuditError("No valid contract in contracts.csv: nothing to audit")
    seat_rows = usage.classify_seats(data, cfg)
    tc_rows = [r for r in usage.tool_costs(data, cfg, seat_rows) if r["tool_id"] in data.contracts]   # a tool with no valid contract is listed in the warnings, not costed
    tc = {r["tool_id"]: r for r in tc_rows}
    act = {t: r["seats_active"] for t, r in tc.items()}
    cpa = {t: r["cost_per_active_user"] for t, r in tc.items()}
    pairs = overlap.pair_table(data, cfg, act, cpa)
    cal = renewals.calendar(data, cfg)
    rs = rightsize.rightsizing_table(data, cfg, seat_rows)
    for r in rs:
        if r["over_assigned"]:
            data.warnings.append(f"Tool {r['tool_id']} has {r['over_assigned']} more seat{'s' if r['over_assigned'] != 1 else ''} assigned than bought: a true-up charge is possible")
    items, notes = plan.build_plan(data, cfg, tc_rows, seat_rows, pairs, cal, rs)
    return {"data": data, "seats": seat_rows, "tc_rows": tc_rows, "tc": tc, "pairs": pairs, "cal": cal, "rs": rs, "items": items, "notes": notes,
            "risks": risk.data_flow_risks(data, cfg), "totals": plan.totals_by_rung(items), "methods": overlap.compare_methods(pairs),
            "rubric": rubric.score_all(data, cfg, tc_rows)}


def summary_rows(res, cfg):
    d, tc, t = res["data"], res["tc"], res["totals"]
    total = sum((r["annual_cost"] for r in res["tc_rows"] if r["annual_cost"] is not None), eur(0))
    seats = res["seats"]
    n = lambda cls: sum(1 for s in seats if s["class"] == cls)
    m = res["methods"]
    cal = {r["tool_id"]: r for r in res["cal"]}
    rows = [
        ("tools", len(d.tools), str(len(d.tools))),
        ("total_annual_spend_eur", total, money_short(total)),
        ("seats_assigned", len(seats), f"{len(seats):,}"),
        ("seats_unused_never", n("unused_never"), str(n("unused_never"))),
        ("seats_unused_lapsed", n("unused_lapsed"), str(n("unused_lapsed"))),
        ("seats_quiet", n("quiet"), str(n("quiet"))),
        ("seats_leaver", n("leaver"), str(n("leaver"))),
        ("seats_underused", n("underused"), str(n("underused"))),
        ("seats_protected", n("protected"), str(n("protected"))),
        ("seats_grace", n("grace"), str(n("grace"))),
        ("seats_unassigned", sum(r["seats_unassigned"] or 0 for r in res["tc_rows"]), str(sum(r["seats_unassigned"] or 0 for r in res["tc_rows"]))),
        ("seats_bought_per_seat_contracts", sum(r["seats_bought"] or 0 for r in res["tc_rows"]), str(sum(r["seats_bought"] or 0 for r in res["tc_rows"]))),
        ("pairs_flagged_weighted", len(m["flag_weighted"]), str(len(m["flag_weighted"]))),
        ("pairs_flagged_plain", len(m["flag_plain"]), str(len(m["flag_plain"]))),
        ("pairs_flagged_plain_only", len(m["only_plain"]), str(len(m["only_plain"]))),
        ("tools_retired_weighted", len(m["retire_weighted"]), str(len(m["retire_weighted"]))),
        ("tools_retired_plain", len(m["retire_plain"]), str(len(m["retire_plain"]))),
        ("renewals_missed", sum(1 for r in res["cal"] if r["status"] == "missed"), str(sum(1 for r in res["cal"] if r["status"] == "missed"))),
        ("renewals_act_now", sum(1 for r in res["cal"] if r["status"] == "act now"), str(sum(1 for r in res["cal"] if r["status"] == "act now"))),
        ("renewals_upcoming", sum(1 for r in res["cal"] if r["status"] == "upcoming"), str(sum(1 for r in res["cal"] if r["status"] == "upcoming"))),
        ("renewals_later", sum(1 for r in res["cal"] if r["status"] == "later"), str(sum(1 for r in res["cal"] if r["status"] == "later"))),
        ("data_flow_risks", len(res["risks"]), str(len(res["risks"]))),
        ("plan_items", t["all"]["items"], str(t["all"]["items"])),
    ]
    for rung in ("quick", "medium", "large", "all"):
        for k, label in (("low", "low"), ("high", "high"), ("in_year_low", "in_year_low"), ("in_year_high", "in_year_high")):
            rows.append((f"saving_{rung}_{label}_eur", t[rung][k], money_short(t[rung][k])))
        rows.append((f"items_{rung}", t[rung]["items"], str(t[rung]["items"])))
    rows += [("quarantined_rows", len(d.quarantine), str(len(d.quarantine))),
             ("saving_share_of_spend_low_pct", f"{t['all']['low'] / total * 100:.1f}", f"{t['all']['low'] / total * 100:.1f}%"),
             ("saving_share_of_spend_high_pct", f"{t['all']['high'] / total * 100:.1f}", f"{t['all']['high'] / total * 100:.1f}%")]
    for r in res["rubric"]:
        rows.append((f"rubric_{r['request_id']}", r["total"], f"{r['total']} of {cfg['rubric']['max_points']}: {r['outcome']}"))
    return rows


def write_outputs(res, cfg, out_dir):
    out = Path(out_dir)
    d = res["data"]
    write_csv(out / "tool_costs.csv",
              ["tool_id", "name", "category", "owner_team", "price_model", "annual_cost_eur", "cost_after_uplift_eur", "seats_bought", "seats_assigned", "seats_unassigned",
               "seats_active", "seats_underused", "seats_unused_never", "seats_unused_lapsed", "seats_quiet", "seats_leaver", "seats_protected", "seats_grace", "active_share",
               "cost_per_active_user_eur", "trend_first3_avg", "trend_last3_avg", "trend_pct", "trend"],
              [(r["tool_id"], r["name"], r["category"], r["owner_team"], r["price_model"], fmt_eur(r["annual_cost"]) if r["annual_cost"] is not None else "",
                fmt_eur(usage.renewal_cost(d.contracts[r["tool_id"]])),
                r["seats_bought"], r["seats_assigned"], r["seats_unassigned"], r["seats_active"], r["seats_underused"], r["seats_unused_never"], r["seats_unused_lapsed"], r["seats_quiet"],
                r["seats_leaver"], r["seats_protected"], r["seats_grace"], f4(r["active_share"]),
                fmt_eur(r["cost_per_active_user"]) if r["cost_per_active_user"] is not None else "", f"{r['trend_first']:.2f}", f"{r['trend_last']:.2f}",
                "" if r["trend_pct"] is None else f"{r['trend_pct']:.1f}", r["trend_label"]) for r in res["tc_rows"]])
    write_csv(out / "seat_review.csv", ["tool_id", "user_id", "seat_type", "user_status", "assigned_date", "key_actions_last_2_months", "key_actions_12_months", "class"],
              [(s["tool_id"], s["user_id"], s["seat_type"], s["user_status"], s["assigned"], s["actions_window"], s["actions_total"], s["class"]) for s in res["seats"]])
    write_csv(out / "seat_rightsizing.csv",
              ["tool_id", "seats_bought", "seats_assigned", "seats_unassigned", "seats_over_assigned", "leaver", "unused_never", "unused_lapsed", "quiet", "underused", "protected", "grace",
               "seats_kept_base", "target_seats_base", "target_seats_with_underused", "seat_floor", "seats_removed_base", "seats_removed_high", "unit_price_after_renewal_eur",
               "saving_base_eur", "saving_high_eur", "saving_starts", "notice_by"],
              [(r["tool_id"], r["seats_bought"], r["assigned"], r["unassigned"], r["over_assigned"], r["counts"]["leaver"], r["counts"]["unused_never"], r["counts"]["unused_lapsed"], r["counts"]["quiet"],
                r["counts"]["underused"], r["counts"]["protected"], r["counts"]["grace"], r["keep_low"], r["target_base"], r["target_high"], r["floor_seats"], r["removed_base"],
                r["removed_high"], fmt_eur(r["unit_price_after_renewal"]), fmt_eur(r["saving_base"]), fmt_eur(r["saving_high"]), r["effective"], r["notice_by"]) for r in res["rs"]])
    write_csv(out / "overlap_pairs.csv",
              ["tool_a", "tool_b", "shared_capabilities", "cover_a_by_b", "cover_b_by_a", "weighted_score", "plain_a_by_b", "plain_b_by_a", "plain_score", "flag_weighted", "flag_plain",
               "retire_weighted", "keep_weighted", "retire_plain", "keep_plain", "rule", "active_a", "active_b", "usage_similar", "lost_if_retired", "held_but_unused"],
              [(p["tool_a"], p["tool_b"], p["shared_capabilities"], f4(p["cover_a_by_b"]), f4(p["cover_b_by_a"]), f4(p["weighted_score"]), f4(p["plain_a_by_b"]), f4(p["plain_b_by_a"]),
                f4(p["plain_score"]), str(p["flag_weighted"]).lower(), str(p["flag_plain"]).lower(), p["retire_weighted"] or "", p["keep_weighted"] or "", p["retire_plain"] or "",
                p["keep_plain"] or "", p["how"], p["active_a"], p["active_b"], str(p["usage_similar"]).lower(),
                "; ".join(f"{c} {h} {s:.2f}" for c, h, s in p["lost"]), "; ".join(p["unused_held"])) for p in res["pairs"]])
    write_csv(out / "renewal_calendar.csv",
              ["tool_id", "tool_name", "contract_id", "renewal_date", "term_months", "auto_renew", "notice_days", "notice_deadline", "act_by", "days_to_renewal", "days_to_notice_deadline",
               "status", "annual_cost_eur", "cost_after_uplift_eur", "uplift_pct", "saving_starts", "next_notice_by", "consequence"],
              [(r["tool_id"], r["name"], r["contract_id"], r["renewal_date"], r["term_months"], str(r["auto_renew"]).lower(), r["notice_days"], r["notice_deadline"], r["act_by"],
                r["days_to_renewal"], r["days_to_deadline"], r["status"], fmt_eur(r["annual_cost"]), fmt_eur(r["cost_after_uplift"]), r["uplift_pct"], r["saving_starts"],
                r["next_notice_by"], r["consequence"]) for r in res["cal"]])
    write_csv(out / "data_flow_risks.csv", ["tool_id", "tool_name", "risk", "severity", "detail", "suggested_fix"], res["risks"])
    write_csv(out / "consolidation_plan.csv",
              ["item_id", "rung", "action_type", "tool_id", "tool_name", "action", "detail", "annual_saving_low_eur", "annual_saving_high_eur", "next_12_months_low_eur",
               "next_12_months_high_eur", "saving_starts", "effort", "effort_points", "risk_to_team", "users_affected", "lost", "notice_by", "act_by", "owner_role", "renewal_status"],
              [(i["item_id"], i["rung"], i["kind"], i["tool_id"], i["tool_name"], i["action"], i["detail"], fmt_eur(i["saving_low"]), fmt_eur(i["saving_high"]), fmt_eur(i["in_year_low"]),
                fmt_eur(i["in_year_high"]), i["effective_date"], i["effort"], i["effort_points"], i["risk"], i["users_affected"], i["lost"], i["notice_by"], i["act_by"], i["owner_role"],
                i["status"]) for i in res["items"]])
    write_csv(out / "plan_notes.csv", ["tool_id", "decision", "reason"], res["notes"])
    write_csv(out / "tool_request_scores.csv", ["request_id", "title", "capability", "annual_cost_eur"] + [c[0] for c in rubric.CRITERIA] + ["total", "outcome", "reason"],
              [(r["request_id"], r["title"], r["capability"], fmt_eur(r["annual_cost"])) + tuple(r["points"][c[0]] for c in rubric.CRITERIA) + (r["total"], r["outcome"], r["reason"])
               for r in res["rubric"]])
    write_csv(out / "quarantine.csv", ["file", "line", "reason", "row"], d.quarantine)
    write_csv(out / "summary.csv", ["key", "value", "display"], [(k, v, disp) for k, v, disp in summary_rows(res, cfg)])
