"""Turn a plan result into CSV text. No files are written here."""
import csv
import io

from . import capacity as C


def _csv(header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def f0(x):
    return "" if x is None else "%d" % round(x)


def f2(x):
    return "" if x is None else "%.2f" % x


def f4(x):
    return "" if x is None else "%.4f" % x


def ae_name(res, k):
    a = res["data"]["aes"].get(k)
    return a["name"] if a else "New AE " + k


def quota_sheet_csv(res):
    h = ["rep_id", "name", "role", "manager_id", "segments", "start", "accounts_before", "accounts_after",
         "potential_before_eur", "potential_after_eur", "fy2026_bookings_eur", "last_year_quota_eur",
         "unclamped_quota_eur", "quota_fy2027_eur", "change_vs_last_year_pct", "productive_share", "note"]
    rows = []
    for r in res["quota_sheet"]:
        rows.append([r["rep_id"], r["name"], r["role"], r["manager_id"], r["segments"], r["start"], r["accounts_before"],
                     r["accounts_after"], f0(r["potential_before"]), f0(r["potential_after"]), f0(r["fy2026_bookings"]),
                     f0(r["last_year_quota"]), f0(r["unclamped_quota"]), r["quota"],
                     "" if r["change_pct"] is None else "%.1f" % (100 * r["change_pct"]), f2(r["productive_share"]), r["note"]])
    return _csv(h, rows)


def territory_moves_csv(res):
    h = ["move_no", "account_id", "segment", "from_ae", "from_name", "to_ae", "to_name", "potential_eur", "account_kind",
         "from_share_of_fair_before", "to_share_of_fair_before", "early_open_deals_moving", "reason"]
    kind = {r["account_id"]: r["kind"] for r in res["scored"]}
    rows = []
    for m in res["territory"]["moves"]:
        rows.append([m["move_no"], m["account_id"], m["segment"], m["from"], ae_name(res, m["from"]), m["to"],
                     ae_name(res, m["to"]), f0(m["potential"]), kind[m["account_id"]], f2(m["from_pct_of_fair"]),
                     f2(m["to_pct_of_fair"]), m["early_open_deals"], m["reason"]])
    return _csv(h, rows)


def hiring_plan_csv(res):
    h = ["hire_id", "segment", "manager_id", "planned_start_month", "latest_start_month", "last_useful_start_month",
         "fy2027_capacity_eur", "capacity_if_start_january_eur", "capacity_if_start_june_eur", "segment_gap_eur",
         "segment_shortfall_after_hires_eur", "note"]
    p = res["params"]
    mgr = res["quotas"]["managers"]
    summ = {r["segment"]: r for r in res["hire_summary"]}
    short = {r["segment"]: r["shortfall"] for r in res["eval"]["segments"]}
    cfg, base, season = res["cfg"], res["base"], res["season"]
    ym = lambda m: "" if m is None else "%d-%02d" % (cfg["plan_year"], m)
    rows = []
    for hh in res["hires"]:
        s = hh["segment"]
        rows.append([hh["hire_id"], s, mgr.get(hh["hire_id"], ""), ym(hh["planned_start"]), ym(summ[s]["latest_start"]),
                     ym(summ[s]["last_useful_start"]), f0(C.hire_contribution(base, season, s, hh["planned_start"], p)),
                     f0(C.hire_contribution(base, season, s, 1, p)), f0(C.hire_contribution(base, season, s, 6, p)),
                     f0(summ[s]["gap"]), f0(short[s]), "latest start keeps the segment within the rounding tolerance of its target"])
    return _csv(h, rows)


def hiring_by_segment_csv(res):
    h = ["segment", "target_eur", "capacity_before_hires_eur", "gap_eur", "hires_the_gap_calls_for", "hires_planned",
         "territory_supports_hires", "capacity_after_hires_eur", "shortfall_after_hires_eur", "note"]
    ev = {r["segment"]: r for r in res["eval"]["segments"]}
    rows = []
    for r in res["hire_summary"]:
        s = r["segment"]
        rows.append([s, f0(r["target"]), f0(r["capacity_before"]), f0(r["gap"]), r["gap_hires"], r["hires"],
                     res["support"][s], f0(ev[s]["capacity"]), f0(ev[s]["shortfall"]), r["note"]])
    return _csv(h, rows)


def capacity_csv(res):
    h = ["month", "segment", "target_eur", "capacity_existing_reps_eur", "capacity_new_hires_eur", "capacity_total_eur",
         "gap_eur", "cumulative_target_eur", "cumulative_capacity_eur"]
    cfg = res["cfg"]
    rows = []
    cum = {}
    for seg, m, t, e, hi in sorted(res["monthly"], key=lambda r: (r[0] == "ALL", r[0], r[1])):
        c = cum.setdefault(seg, [0.0, 0.0])
        c[0] += t
        c[1] += e + hi
        rows.append(["%d-%02d" % (cfg["plan_year"], m), seg, f0(t), f0(e), f0(hi), f0(e + hi), f0(t - e - hi), f0(c[0]), f0(c[1])])
    return _csv(h, rows)


def potential_csv(res):
    h = ["account_id", "segment", "kind", "owner_before", "owner_after", "field_workers", "potential_eur"]
    own = res["territory"]["owner"]
    rows = [[r["account_id"], r["segment"], r["kind"], r["owner"], own[r["account_id"]], f0(r["field_workers"]), f2(r["potential"])]
            for r in res["scored"]]
    return _csv(h, rows)


def owner_after_csv(res):
    own = res["territory"]["owner"]
    return _csv(["account_id", "owner_after"], [[a, own[a]] for a in sorted(own)])


def territory_summary_csv(res):
    t = res["territory"]
    h = ["slot", "name", "segments", "accounts_before", "accounts_after", "potential_before_eur", "potential_after_eur",
         "fair_share_eur", "after_as_share_of_fair", "share_of_book_moved_out", "within_tolerance"]
    rows = []
    for k in sorted(t["slots"]):
        s = t["slots"][k]
        tol = res["cfg"]["territory"]["tolerance"]
        rows.append([k, ae_name(res, k), ";".join(sorted(s["segments"])), t["n_accounts_before"][k], t["n_accounts"][k],
                     f0(t["before"][k]), f0(t["after"][k]), f0(t["fair"][k]), f2(t["after"][k] / t["fair"][k]),
                     f2(t["moved_out"][k] / t["before"][k]) if t["before"][k] else "0.00",
                     "yes" if abs(t["after"][k] - t["fair"][k]) <= tol * t["fair"][k] else "no"])
    return _csv(h, rows)


def scenarios_csv(res):
    h = ["scenario", "description", "target_eur", "capacity_eur", "shortfall_eur", "shortfall_vs_base_eur",
         "hires_the_gap_alone_calls_for"]
    return _csv(h, [[r["scenario"], r["description"], f0(r["target"]), f0(r["capacity"]), f0(r["shortfall"]),
                     f0(r["shortfall_vs_base"]), r["hires_gap_alone_calls_for"]] for r in res["scenarios"]])


def sensitivity_csv(res):
    h = ["rank", "assumption", "base_value", "low_case", "high_case", "shortfall_low_case_eur", "shortfall_high_case_eur",
         "shortfall_base_eur", "swing_eur", "capacity_swing_eur"]
    return _csv(h, [[i, r["assumption"], r["base_value"], r["low_case"], r["high_case"], f0(r["shortfall_low"]),
                     f0(r["shortfall_high"]), f0(r["shortfall_base"]), f0(r["swing"]), f0(r["capacity_swing"])]
                    for i, r in enumerate(res["sensitivity"], 1)])


def support_floor_csv(res):
    h = ["support_floor", "hires_planned", "hire_segments", "capacity_with_hires_eur", "shortfall_eur"]
    return _csv(h, [["%.2f" % r["floor"], r["hires"], r["segments"], f0(r["capacity"]), f0(r["shortfall"])]
                    for r in res["support_floors"]])


def refinements_csv(res):
    h = ["refinement", "what_changes", "eur_changed", "share_of_target", "detail"]
    return _csv(h, [[r["refinement"], r["what_changes"], f0(r["eur_changed"]), f4(r["pct_of_target"]), r["detail"]] for r in res["refinements"]])


def baseline_segments_csv(res):
    h = ["segment", "name", "slots", "bookings_eur", "won_deals", "new_business_bookings_eur", "expansion_bookings_eur",
         "closed_matured_deals", "won_matured_deals", "win_rate_raw", "win_rate_shrunk", "expansion_rate_shrunk",
         "avg_new_business_deal_eur", "median_cycle_days", "productivity_per_slot_raw_eur", "productivity_per_slot_used_eur", "thin"]
    rows = []
    for s in res["base"]["seg_order"]:
        r = res["base"]["segments"][s]
        rows.append([s, r["name"], f2(r["slots"]), f0(r["bookings"]), r["won_deals"], f0(r["new_business_bookings"]),
                     f0(r["expansion_bookings"]), r["closed_matured"], r["won_matured"], f4(r["win_rate_raw"]), f4(r["win_rate"]),
                     f4(r["expansion_rate"]), f0(r["avg_deal"]), f0(r["median_cycle_days"]), f0(r["productivity_raw"]),
                     f0(r["productivity"]), "yes" if r["thin"] else "no"])
    return _csv(h, rows)


def baseline_reps_csv(res):
    h = ["rep_id", "name", "segments", "fy2026_bookings_eur", "quota_eur", "attainment", "closed_matured_deals",
         "won_matured_deals", "win_rate_shrunk", "expected_rate_for_their_mix", "thin"]
    return _csv(h, [[r["rep_id"], r["name"], r["segments"], f0(r["bookings"]), f0(r["quota"]), f2(r["attainment"]),
                     r["closed_matured"], r["won_matured"], f4(r["win_rate_shrunk"]), f4(r["expected_rate"]),
                     "yes" if r["thin"] else "no"] for r in res["base"]["reps"]])


def quarantine_csv(res):
    return _csv(["file", "row", "key", "reason"], [[q["file"], q["row"], q["key"], q["reason"]] for q in res["data"]["quarantine"]])


def all_csv(res):
    return {
        "quota_sheet.csv": quota_sheet_csv(res), "territory_moves.csv": territory_moves_csv(res),
        "hiring_plan.csv": hiring_plan_csv(res), "hiring_by_segment.csv": hiring_by_segment_csv(res),
        "capacity_by_month.csv": capacity_csv(res), "account_potential.csv": potential_csv(res),
        "account_owner_after.csv": owner_after_csv(res), "territory_summary.csv": territory_summary_csv(res),
        "scenarios.csv": scenarios_csv(res), "sensitivity.csv": sensitivity_csv(res), "support_floor.csv": support_floor_csv(res),
        "refinements.csv": refinements_csv(res), "baseline_segments.csv": baseline_segments_csv(res),
        "baseline_reps.csv": baseline_reps_csv(res), "quarantine.csv": quarantine_csv(res),
    }
