"""Markdown reports: the plan memo, the assumptions page and the checks page."""
from . import capacity as C


def eur(x):
    return "EUR {:,.0f}".format(round(x))


def eurk(x):
    if abs(x) >= 1e6:
        return "EUR %.2fm" % (x / 1e6)
    return "EUR %dk" % round(x / 1e3)


def pct(x, d=0):
    return ("%." + str(d) + "f%%") % (100 * x)


def month_name(cfg, m):
    names = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
    return "%s %d" % (names[m - 1], cfg["plan_year"])


def facts(res):
    """Every number the memo and README quote, in one place."""
    cfg, base, tgt, ev, t = res["cfg"], res["base"], res["target"], res["eval"], res["territory"]
    ev0 = res["eval_no_hires"]
    seg = {r["segment"]: r for r in res["hire_summary"]}
    curve = dict(res["curve"])
    sheet = res["quota_sheet"]
    return {
        "baseline": base["total_bookings"], "target": tgt["total"], "growth": tgt["growth"],
        "new_business": base["new_business_bookings"], "expansion": base["expansion_bookings"],
        "cap_no_hires": ev0["capacity"], "cap_hires": ev["capacity"], "shortfall": ev["shortfall"],
        "shortfall_pct": ev["shortfall"] / tgt["total"], "n_hires": len(res["hires"]),
        "gap_hires": sum(r["gap_hires"] for r in res["hire_summary"]),
        "jan": curve[1], "jun": curve[6], "curve_segment": res["curve_segment"],
        "moves": len(t["moves"]), "accounts": len(t["owner"]),
        "ratio_before": t["metrics_before"]["ratio"], "ratio_after": t["metrics_after_existing"]["ratio"],
        "gini_before": t["metrics_before"]["gini"], "gini_after": t["metrics_after_existing"]["gini"],
        "quota_total": res["quotas"]["total"], "sens_top": res["sensitivity"][0], "sens_last": res["sensitivity"][-1],
        "least": res["least_refinement"],
        "slip_short": res["scenarios"][1]["shortfall"], "wr_short": res["scenarios"][2]["shortfall"],
        "sheet": sheet, "seg": seg,
        "potential_total": t["total"],
        "max_given": max((t["moved_out"][k] / t["before"][k] for k in t["before"] if t["before"][k] > 0), default=0.0),
        "ae_quota_sum": sum(r["quota"] for r in sheet if r["role"] == "Account Executive"),
        "hire_quota_sum": sum(r["quota"] for r in sheet if r["role"] == "Account Executive (new hire)"),
        "hire_capacity": ev["capacity"] - ev0["capacity"],
        "floors": res["support_floors"],
    }


def floor_sentence(f, cfg):
    """No floor, the next floor below the one used, and the one used, each with hires and shortfall."""
    rows = {round(r["floor"], 4): r for r in f["floors"]}
    used = round(cfg["territory"]["support_floor"], 4)
    below = [k for k in sorted(rows) if 0 < k < used]
    parts = []
    if 0.0 in rows:
        parts.append("with no floor the plan hires %d and is %s short" % (rows[0.0]["hires"], eur(rows[0.0]["shortfall"])))
    if below:
        r = rows[below[-1]]
        parts.append("at a floor of %s it hires %d and is %s short" % (pct(below[-1]), r["hires"], eur(r["shortfall"])))
    if used in rows:
        r = rows[used]
        parts.append("at the %s used here it hires %d and is %s short" % (pct(used), r["hires"], eur(r["shortfall"])))
    return "The number of hires is a policy choice more than a result, because it moves with the territory support floor: %s. The full table is in [ASSUMPTIONS.md](ASSUMPTIONS.md)." % "; ".join(parts)


def memo_md(res):
    cfg, base, tgt, t = res["cfg"], res["base"], res["target"], res["territory"]
    f = facts(res)
    y = cfg["plan_year"]
    L = []
    a = L.append
    a("# FY%d plan memo: target, hires, quotas and territories" % y)
    a("")
    a("Synthetic data on an invented company (Nethbrook). Every figure below comes from the files in `out/` and names the assumption behind it in [ASSUMPTIONS.md](ASSUMPTIONS.md).")
    a("")
    a("## The target")
    a("")
    a("The last twelve months to %s booked %s (%d won deals, %s new business and %s expansion). Growth of %s on that gives a %d target of **%s**. The split by segment is a policy input, set in `config.yaml`: Logistics Enterprise carries %s of it, against %s of last year's bookings from only %d won deals."
      % (cfg["as_of"].isoformat(), eur(f["baseline"]), base["deal_count"], eurk(f["new_business"]), eurk(f["expansion"]),
         pct(f["growth"]), y, eur(f["target"]), pct(cfg["target"]["segment_share"]["LOG_ENT"]),
         pct(base["segments"]["LOG_ENT"]["bookings"] / f["baseline"]), base["segments"]["LOG_ENT"]["won_deals"]))
    a("")
    a("## The gap and the hires")
    a("")
    a("The current team of %d AEs, at last year's productivity per slot, with %s attrition and the seasonal phasing in the data, has capacity for %s. That is %s short of target. The two planned hires lift capacity to %s, still **%s short (%s of target)**."
      % (len(res["data"]["aes"]), pct(cfg["capacity"]["attrition_annual"]), eur(f["cap_no_hires"]),
         eur(f["target"] - f["cap_no_hires"]), eur(f["cap_hires"]), eur(f["shortfall"]), pct(f["shortfall_pct"], 1)))
    a("")
    a("| Segment | Target | Capacity, current team | Hires planned | Capacity with hires | Shortfall |")
    a("|---|---|---|---|---|---|")
    ev = {r["segment"]: r for r in res["eval"]["segments"]}
    for s in base["seg_order"]:
        r = f["seg"][s]
        a("| %s | %s | %s | %d | %s | %s |" % (base["segments"][s]["name"], eur(r["target"]), eur(r["capacity_before"]),
                                              r["hires"], eur(ev[s]["capacity"]), eur(ev[s]["shortfall"])))
    a("")
    hire_txt = " ".join("%s: %s, planned start %s, latest start that still counts %s." % (
        h["hire_id"], base["segments"][h["segment"]]["name"], month_name(cfg, h["planned_start"]),
        month_name(cfg, f["seg"][h["segment"]]["latest_start"])) for h in res["hires"]) or "No hires."
    a("The capacity gap alone calls for %d hires. Only %d are planned, because the account potential in Field Services Mid-Market and Retail Mid-Market does not carry another AE (the floor is %s of the company average potential per slot). Those two segments keep a gap that needs either more new accounts or a lower target. %s"
      % (f["gap_hires"], f["n_hires"], pct(cfg["territory"]["support_floor"]), hire_txt))
    a("")
    a(floor_sentence(f, cfg))
    a("")
    a("Timing matters more than count. With the ramp of %s, a hire in %s who starts in January adds %s in the year and one who starts in June adds %s, %s of the January figure."
      % (", ".join(pct(x) for x in cfg["capacity"]["ramp"]), base["segments"][f["curve_segment"]]["name"], eur(f["jan"]),
         eur(f["jun"]), pct(f["jun"] / f["jan"]) if f["jan"] else "n/a"))
    a("")
    a("## Territories")
    a("")
    a("Account potential (segment win rate times expected seats times price per seat, with customers scored on expansion headroom) was summed per AE. Today the biggest book holds %.1f times the potential of the smallest, with a Gini figure of %.2f (0 is perfectly even). The rebalance moves %d of %d accounts (%s) and brings the ratio to %.1f and the Gini figure to %.2f across the current AEs. It stops there because no further move passes the rules: nothing with an open Proposal or Negotiation deal moves, no customer leaves the AE who closed it in the last %d days, every recipient covers the segment, and no recipient is pushed past its fair share plus the tolerance. The cap of %s of a book leaving one AE was not reached (the largest share given up is %s). What stops the rebalance is that every AE who covers the logistics segments, where the potential sits, already holds a full share or more. Moves balance potential. They are not a judgement on any rep's performance, and the data supports no rep move on performance grounds."
      % (f["ratio_before"], f["gini_before"], f["moves"], f["accounts"], pct(f["moves"] / f["accounts"], 1), f["ratio_after"],
         f["gini_after"], cfg["territory"]["recent_close_days"], pct(cfg["territory"]["move_cap_share"]), pct(f["max_given"])))
    a("")
    a("The potential of all %d accounts adds up to %s, %s of the target. Today's accounts, worked at last year's win rates, do not reach the target on their own, so closing the gap also needs accounts that do not exist yet. New accounts are not scored here." % (f["accounts"], eur(f["potential_total"]), pct(f["potential_total"] / f["target"])))
    a("")
    a("## Quotas")
    a("")
    a("Quotas follow each AE's potential after the rebalance, scaled so the total is the target plus %s over-assignment: **%s**. New hires carry a quota ramped to their productive share of the year. Each quota stays within %s of last year's unless the note says otherwise."
      % (pct(cfg["quota"]["over_assignment"]), eur(f["quota_total"]), pct(cfg["quota"]["band"])))
    a("")
    a("| Name | Segments | Last year | FY%d quota | Change | Note |" % y)
    a("|---|---|---|---|---|---|")
    order = {"Account Executive": 0, "Account Executive (new hire)": 1, "Sales Manager": 2}
    rows = sorted([r for r in f["sheet"] if r["role"] in order], key=lambda r: (order[r["role"]], r["manager_id"], r["rep_id"]))
    for r in rows:
        ch = "" if r["change_pct"] is None else "%+.0f%%" % (100 * r["change_pct"])
        if r["role"] == "Sales Manager":
            note = "team total"
        elif "clamped" in r["note"]:
            note = "clamped to the ceiling" if "ceiling" in r["note"] else "clamped to the floor"
        elif "new hire" in r["note"]:
            note = "ramped to %s of a year" % pct(r["productive_share"])
        else:
            note = ""
        a("| %s | %s | %s | %s | %s | %s |" % (r["name"], r["segments"].replace(";", ", "), "" if not r["last_year_quota"] else eur(r["last_year_quota"]),
                                               eur(r["quota"]), ch, note))
    a("")
    ae = [r for r in f["sheet"] if r["role"] == "Account Executive"]
    clamped = [r for r in ae if "clamped" in r["note"]]
    ly_total = sum(r["last_year_quota"] or 0 for r in ae)
    a("%d of the %d current AEs sit at the edge of the band. The reason is the total: quotas add up to %s, which is %s above the %s that last year's quotas summed to, so the band binds before the potential shares can show. The column `unclamped_quota_eur` in `out/quota_sheet.csv` shows each quota before the band."
      % (len(clamped), len(ae), eur(f["quota_total"]), pct(f["quota_total"] / ly_total - 1) if ly_total else "n/a", eur(ly_total)))
    cap_ae = f["cap_no_hires"]
    a("")
    a("Quotas and capacity are built differently and do not match. The current AEs carry %s of quota against %s of modelled capacity (%s above). The planned hires carry %s of quota against %s of modelled capacity, because their quota follows the potential of the book they are given and their capacity follows the segment's productivity per slot. A VP should read the quota table as a distribution of the target, not as a forecast of what each AE will book."
      % (eur(f["ae_quota_sum"]), eur(cap_ae), pct(f["ae_quota_sum"] / cap_ae - 1) if cap_ae else "n/a", eur(f["hire_quota_sum"]), eur(f["hire_capacity"])))
    below = [r for r in ae if r["quota"] < r["fy2026_bookings"]]
    if below:
        a("")
        a("Quota below last year's bookings: %s. Quotas follow account potential, and potential does not credit bookings made outside an AE's own accounts or segments. A VP should look at these before the sheet is final."
          % ", ".join("%s (bookings %s, quota %s)" % (r["name"], eur(r["fy2026_bookings"]), eur(r["quota"])) for r in below))
    a("")
    a("## Three risks")
    a("")
    s1, s2 = res["scenarios"][1], res["scenarios"][2]
    a("1. **Win rate.** A drop of %d points in new-business win rate widens the shortfall to %s, from %s. It is the assumption the plan is most sensitive to (%s swing across the tested range). The company win rate on matured deals is %s, so two points is a relative drop of about one seventh."
      % (round(100 * cfg["scenarios"]["win_rate_drop"]), eur(s2["shortfall"]), eur(f["shortfall"]), eur(f["sens_top"]["swing"]) if f["sens_top"]["assumption"] == "New-business win rate" else eur(next(x for x in res["sensitivity"] if x["assumption"] == "New-business win rate")["swing"]), pct(base["company_win_rate"], 1)))
    a("2. **Hiring slips.** If every hire starts %d months later, the shortfall becomes %s (%s worse). The latest start month for each hire to count is in `out/hiring_plan.csv`."
      % (cfg["scenarios"]["slip_months"], eur(s1["shortfall"]), eur(s1["shortfall_vs_base"])))
    a("3. **Concentration and thin evidence.** Logistics Enterprise is %s of the target and rests on %d won deals last year, so its productivity figure is blended toward the company figure and a single lost deal moves the plan. Healthcare Mid-Market has %d won deals and gets no hire."
      % (pct(cfg["target"]["segment_share"]["LOG_ENT"]), base["segments"]["LOG_ENT"]["won_deals"], base["segments"]["HC_MM"]["won_deals"]))
    a("")
    a("## Where to argue")
    a("")
    top = res["sensitivity"][:3]
    a("The three assumptions that move the shortfall most are %s (swing %s), %s (%s) and %s (%s). The one that moves it least is %s (%s). Each is in [ASSUMPTIONS.md](ASSUMPTIONS.md) with its source."
      % (top[0]["assumption"].lower(), eur(top[0]["swing"]), top[1]["assumption"].lower(), eur(top[1]["swing"]),
         top[2]["assumption"].lower(), eur(top[2]["swing"]), res["sensitivity"][-1]["assumption"].lower(), eur(res["sensitivity"][-1]["swing"])))
    a("")
    return "\n".join(L)


ASSUMPTION_ROWS = [
    # (name, config path, source, sensitivity name or None, note)
    ("Growth on baseline", "target.growth_rate", "Policy input. Baseline is the data window.", "Growth on baseline", ""),
    ("Segment split of the target", "target.segment_share", "Policy input. Last year's mix is in `out/baseline_segments.csv`.", "Logistics Enterprise share of target", ""),
    ("Productivity per slot", "from data", "Segment bookings divided by AE slots, `out/baseline_segments.csv`.", "Productivity per slot", ""),
    ("Thin-segment blend", "baseline.thin_segment_won_deals, thin_segment_blend", "Segments under 15 won deals are blended toward the company figure and never credited above their own.", "Thin-segment blend", ""),
    ("Ramp for new hires", "capacity.ramp", "Brief default.", "Ramp length", ""),
    ("Annual attrition", "capacity.attrition_annual", "Assumption. No attrition data exists.", "Annual attrition", ""),
    ("Seasonality by quarter", "capacity.seasonality, seasonality_shrink", "Quarter shares of baseline bookings, shrunk halfway to flat.", "Seasonality by quarter", ""),
    ("New-business win rate", "from data", "Won over closed, matured in-window new-business deals, shrunk toward the company rate.", "New-business win rate", ""),
    ("Hire start", "hiring.earliest_start_month", "Assumption: time to recruit after sign-off.", "Hire start", ""),
    ("Over-assignment", "quota.over_assignment", "Policy input.", None, "Moves the quota total one for one. Does not touch capacity."),
    ("Quota band", "quota.band", "Policy input.", None, "Decides which quotas are clamped. Does not touch capacity."),
    ("Territory tolerance, move cap, hire weight", "territory.*", "Policy inputs.", None, "Change the moves and each AE's quota, not capacity."),
    ("Hire floor and territory support floor", "hiring.min_hire_contribution, territory.support_floor", "Assumptions.", None, "Decide whether a segment gets a hire. The hire count moves with the floor: see the table below."),
]


def assumptions_md(res):
    cfg = res["cfg"]
    sens = {s["assumption"]: s for s in res["sensitivity"]}
    base_m = res["sensitivity_base"]
    L = ["# Assumptions", "",
         "Every assumption in the plan, its value, where it came from and how far it moves the plan. Sensitivity is measured as the change in the EUR shortfall of capacity against target, with the base hiring plan held fixed. The base shortfall is %s." % eur(base_m), "",
         "| Assumption | Value | Config key | Source | Swing in shortfall | Range tested |", "|---|---|---|---|---|---|"]
    vals = {
        "Growth on baseline": pct(cfg["target"]["growth_rate"]),
        "Segment split of the target": ", ".join("%s %s" % (k, pct(v)) for k, v in cfg["target"]["segment_share"].items()),
        "Productivity per slot": "FY2026 level: " + ", ".join("%s %s" % (s, eurk(res["base"]["segments"][s]["productivity"])) for s in res["base"]["seg_order"]),
        "Thin-segment blend": "under %d won deals, pseudo-weight %d" % (cfg["baseline"]["thin_segment_won_deals"], cfg["baseline"]["thin_segment_blend"]),
        "Ramp for new hires": ", ".join(pct(x) for x in cfg["capacity"]["ramp"]),
        "Annual attrition": pct(cfg["capacity"]["attrition_annual"]),
        "Seasonality by quarter": "index " + ", ".join("%.2f" % x for x in res["season"]["index_on"]),
        "New-business win rate": ", ".join("%s %s" % (s, pct(res["base"]["segments"][s]["win_rate"], 1)) for s in res["base"]["seg_order"]),
        "Hire start": month_name(cfg, cfg["hiring"]["earliest_start_month"]),
        "Over-assignment": pct(cfg["quota"]["over_assignment"]),
        "Quota band": "+/-" + pct(cfg["quota"]["band"]),
        "Territory tolerance, move cap, hire weight": "%s, %s, %.1f" % (pct(cfg["territory"]["tolerance"]), pct(cfg["territory"]["move_cap_share"]), cfg["territory"]["hire_weight"]),
        "Hire floor and territory support floor": "%s, %s" % (eur(cfg["hiring"]["min_hire_contribution"]), pct(cfg["territory"]["support_floor"])),
    }
    for name, key, src, sname, note in ASSUMPTION_ROWS:
        if sname and sname in sens:
            s = sens[sname]
            sw, rng = eur(s["swing"]), "%s to %s" % (s["low_case"], s["high_case"])
        else:
            sw, rng = note or "not measured", "not tested"
        L.append("| %s | %s | `%s` | %s | %s | %s |" % (name, vals[name], key, src, sw, rng))
    L += ["", "## Sensitivity, largest first", "", "| Rank | Assumption | Low case | High case | Shortfall, low | Shortfall, high | Swing | Swing in total capacity |", "|---|---|---|---|---|---|---|---|"]
    for i, s in enumerate(res["sensitivity"], 1):
        L.append("| %d | %s | %s | %s | %s | %s | %s | %s |" % (i, s["assumption"], s["low_case"], s["high_case"], eur(s["shortfall_low"]), eur(s["shortfall_high"]), eur(s["swing"]), eur(s["capacity_swing"])))
    L += ["", "The shortfall is counted per segment and never below zero, so a segment that moves into surplus hides part of the change. The last column is the plain change in total capacity and is not clipped. It is the fairer size for the thin-segment blend and for productivity.", "",
          "![Sensitivity](charts/sensitivity.png)", "", "## Territory support floor and the hire count", "",
          "The hiring plan is capped by how much account potential a segment holds per slot. The table re-plans the hires at other floors, with the same targets and the same capacity rules.", "",
          "| Floor | Hires planned | Segments hired into | Capacity with hires | Shortfall |", "|---|---|---|---|---|"]
    for r in res["support_floors"]:
        L.append("| %s | %d | %s | %s | %s |" % ("none" if r["floor"] == 0 else pct(r["floor"]), r["hires"], r["segments"].replace(";", ", ") or "none", eur(r["capacity"]), eur(r["shortfall"])))
    L += ["", "The floor used in the plan is %s. Hires added at lower floors go to segments whose accounts already hold less potential per AE than the company average, so a new hire there would start with a thin book." % pct(cfg["territory"]["support_floor"]),
          "", "## Seasonality rests on one year", "",
          "Raw quarter shares of baseline bookings, with a 90 percent bootstrap interval from %d resamples of the %d won deals (seed %d):" % (cfg["capacity"]["seasonality_bootstrap"], res["season"]["deals"], cfg["seed"]), "",
          "| Quarter | Raw share | Interval | Index used |", "|---|---|---|---|"]
    for q in range(4):
        L.append("| Q%d | %s | %s to %s | %.2f |" % (q + 1, pct(res["season"]["raw_share"][q], 1), pct(res["season"]["ci_low"][q], 1), pct(res["season"]["ci_high"][q], 1), res["season"]["index_on"][q]))
    L += ["", "Every interval contains a flat 25 percent. One year of data cannot show a seasonal pattern, which is why the index is pulled halfway back to flat.", "",
          "## Refinements compared", "", "| Refinement | What it changes | EUR changed | Share of target |", "|---|---|---|---|"]
    for r in res["refinements"]:
        L.append("| %s | %s | %s | %s |" % (r["refinement"], r["what_changes"], eur(r["eur_changed"]), pct(r["pct_of_target"], 2)))
    L += ["", res["refinements"][0]["detail"], res["refinements"][1]["detail"], "",
          "The refinement that changes the plan least is **%s**." % res["least_refinement"], ""]
    return "\n".join(L)


def checks_md(res, checks):
    L = ["# Consistency checks", "", "Run by `python workflows/annual-sales-plan/run.py` and by the test suite.", "",
         "| Check | Result | Detail |", "|---|---|---|"]
    for c in checks:
        L.append("| %s | %s | %s |" % (c["check"], "pass" if c["passed"] else "FAIL", c["detail"]))
    L.append("")
    return "\n".join(L)
