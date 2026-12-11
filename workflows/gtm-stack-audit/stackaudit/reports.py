"""Markdown reports: the memo and the rubric page. Every number comes from the results."""
from .config import eur, money_short
from .rubric import CRITERIA

KIND_LABEL = {"right_size": "Cut seats", "uplift_negotiation": "Negotiate uplift", "auto_renew_off": "Notice or manual renewal", "retire": "Retire", "replace": "Replace after pilot"}


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def rng(lo, hi):
    return money_short(lo) if lo == hi else f"{money_short(lo)} to {money_short(hi)}"


def pct(x):
    return f"{x * 100:.0f}%"


def memo(res, cfg):
    d, tc, t = res["data"], res["tc"], res["totals"]
    asof = cfg["as_of"]
    total = sum((r["annual_cost"] for r in res["tc_rows"]), eur(0))
    seats = res["seats"]
    cnt = lambda c: sum(1 for s in seats if s["class"] == c)
    cal = {r["tool_id"]: r for r in res["cal"]}
    items = res["items"]
    name = lambda tid: d.tools[tid]["name"]
    crm = next(t for t, v in d.tools.items() if v["category"] in cfg["plan"]["protected_categories"])
    L = []
    L.append("# What the revenue tools cost, who uses them, and what to do before each renewal")
    L.append("")
    L.append(f"As of {asof}. Company: Nethbrook, invented, with all figures in EUR. The data is synthetic, so nothing here is a real-world result. "
             "Savings are dated at the renewal that carries them, because a committed contract cannot be cut early.")
    L.append("")
    L.append("## In short")
    L.append("")
    missed = [r for r in res["cal"] if r["status"] == "missed"]
    now = [r for r in res["cal"] if r["status"] == "act now"]
    L.append(f"- The stack of {len(d.tools)} tools costs {money_short(total)} a year. The CRM is {pct(tc[crm]['annual_cost'] / total)} of that.")
    L.append(f"- Of {len(seats)} assigned seats, {cnt('unused_never') + cnt('unused_lapsed')} are unused (no key action in the last two months), {cnt('leaver')} belong to people who have left, "
             f"{cnt('underused')} are under-used and {cnt('quiet')} are quiet (idle for two months, used within four, never cut). {sum(r['seats_unassigned'] or 0 for r in res['tc_rows'])} more seats are bought and assigned to nobody.")
    L.append(f"- The plan has {t['all']['items']} items. Run-rate saving once every item has taken effect: {rng(t['all']['low'], t['all']['high'])} a year, "
             f"or {t['all']['low'] / total * 100:.1f}% to {t['all']['high'] / total * 100:.1f}% of spend. Inside the next 12 months only {rng(t['all']['in_year_low'], t['all']['in_year_high'])} lands.")
    for r in missed:
        L.append(f"- Missed: {name(r['tool_id'])} renews on {r['renewal_date']} and its notice deadline was {r['notice_deadline']}. Nothing is booked before {r['saving_starts']}.")
    for r in now:
        L.append(f"- Act now: {name(r['tool_id'])} renews on {r['renewal_date']}. Notice must reach the vendor by {r['notice_deadline']}, {r['days_to_deadline']} days from the as-of date.")
    la = [n for n in res["notes"] if n[1] == "leave_alone"]
    L.append("- Left alone: " + ", ".join(name(n[0]) for n in la) + ". The reasons are in section 4.")
    L.append("")
    L.append("## 1. Spend today")
    L.append("")
    L.append("An active user holds a standard seat and made at least one key action (not just a login) in the last two months. Admin and integration seats are not counted as users. "
             "The trend compares average monthly active users in the last three months with the first three.")
    L.append("")
    rows = []
    for r in sorted(res["tc_rows"], key=lambda r: (-r["annual_cost"], r["tool_id"])):
        rows.append((r["name"], f"{r['annual_cost']:,.0f}", "flat" if r["seats_bought"] is None else r["seats_bought"], r["seats_assigned"], r["seats_active"],
                     "" if r["cost_per_active_user"] is None else f"{r['cost_per_active_user']:,.0f}", r["trend_label"], cal[r["tool_id"]]["renewal_date"]))
    L.append(table(["Tool", "Annual cost EUR", "Seats bought", "Assigned", "Active", "Cost per active user EUR", "Trend", "Renews"], rows))
    L.append("")
    L.append("## 2. What to do before each renewal")
    L.append("")
    L.append(f"Act-by is the notice deadline minus {cfg['renewal']['lead_days']} days, which leaves time to decide. A contract that does not renew automatically needs no notice. "
             "Its act-by is the renewal date minus the same lead time.")
    L.append("")
    by_tool = {}
    for i in items:
        by_tool.setdefault(i["tool_id"], []).append(i)
    rows = []
    for r in res["cal"]:
        its = by_tool.get(r["tool_id"], [])
        what = "; ".join(f"{i['item_id']} {i['action']}" for i in its) or "No change planned"
        rows.append((r["status"], r["act_by"], r["notice_deadline"] or "none needed", r["renewal_date"], r["name"], what, its[0]["owner_role"] if its else ""))
    L.append(table(["Status", "Act by", "Notice by", "Renews", "Tool", "Items", "Owner"], rows))
    L.append("")
    L.append("## 3. Savings by rung")
    L.append("")
    L.append("Each amount is a saving a year once the item has taken effect, priced at the renewal price (after any uplift). "
             "The next-12-months column counts only the days after the saving starts. A range appears where the result depends on a negotiation or on how many users move.")
    L.append("")
    rows = [(k.capitalize(), t[k]["items"], rng(t[k]["low"], t[k]["high"]), rng(t[k]["in_year_low"], t[k]["in_year_high"])) for k in ("quick", "medium", "large")]
    rows.append(("Total", t["all"]["items"], rng(t["all"]["low"], t["all"]["high"]), rng(t["all"]["in_year_low"], t["all"]["in_year_high"])))
    L.append(table(["Rung", "Items", "Saving a year", "Inside the next 12 months"], rows))
    L.append("")
    L.append(f"Effort is scored in points: {cfg['plan']['effort']['users_per_point']} users to move is one point, plus points for CRM integration, personal data and capability that is not covered. "
             f"Low is up to {cfg['plan']['effort']['low_max']} points, medium up to {cfg['plan']['effort']['medium_max']}, high above that.")
    for rung, title, blurb in (("quick", "Quick wins", "No active user loses access. Seats go at renewal, and notice protects the saving from a silent roll-over."),
                               ("medium", "Medium", "A tool is retired and its users move. The saving is net of the seats the kept tool must add."),
                               ("large", "Large", "A tool is replaced. The low case is zero until a pilot shows the uncovered use can be dropped.")):
        L.append("")
        L.append(f"### {title}")
        L.append("")
        L.append(blurb)
        L.append("")
        rows = [(i["item_id"], i["tool_name"], i["action"], rng(i["saving_low"], i["saving_high"]), rng(i["in_year_low"], i["in_year_high"]), i["effective_date"],
                 f"{i['effort']} ({i['effort_points']})", i["risk"], i["notice_by"] or "none needed", i["owner_role"]) for i in items if i["rung"] == rung]
        L.append(table(["ID", "Tool", "Action", "Saving a year", "Next 12 months", "Starts", "Effort", "Risk", "Notice by", "Owner"], rows))
        if rung != "quick":
            L.append("")
            for i in items:
                if i["rung"] == rung:
                    u = i["users_affected"]
                    L.append(f"- {i['item_id']}, {i['tool_name']}: {i['detail']}. {u} active {'user is' if u == 1 else 'users are'} affected. Lost: {i['lost']}.")
    L.append("")
    L.append("## 4. What not to touch and why")
    L.append("")
    for tid, kind, why in res["notes"]:
        if kind == "leave_alone":
            L.append(f"- {name(tid)}: {why}." + (" Its leaver seats still come out at renewal." if tid in by_tool and any(i["kind"] == "right_size" for i in by_tool[tid]) else ""))
    kept = sorted({i["keeper"] for i in items if i.get("keeper")})
    for k in [k for k in kept if k not in {n[0] for n in la}]:
        L.append(f"- {name(k)}: the tool the retire or replace items point to. It stays, and its seat count absorbs the users who move.")
    L.append("")
    nr = [n for n in res["notes"] if n[1] == "not_recommended"]
    L.append(f"Considered and not recommended ({len(nr)} tools). Another tool carries at least {pct(cfg['plan']['replace_min_cover'])} of each one's use, and the evidence does not support a replacement:")
    L.append("")
    L.append(table(["Tool", "Why not"], [(name(n[0]), n[2]) for n in nr]))
    L.append("")
    L.append("## 5. Data-flow risks")
    L.append("")
    L.append(table(["Tool", "Risk", "Severity", "Detail", "Fix"], [(r[1], r[2].replace("_", " "), r[3], r[4], r[5]) for r in res["risks"]]))
    L.append("")
    L.append("## 6. Seats")
    L.append("")
    L.append("Seats can be cut only at renewal, and a contract floor or headroom of "
             f"{cfg['seats']['headroom_pct']} percent limits how far. The high case also removes under-used seats (active, under {cfg['usage']['underused_below']} key actions in two months).")
    L.append("")
    retired = {i["tool_id"]: i["item_id"] for i in items if i["kind"] == "retire"}
    two = lambda a, b, f="{}": f.format(a) if a == b else f.format(a) + " to " + f.format(b)
    rows = [(name(r["tool_id"]), r["seats_bought"], r["assigned"], r["unassigned"], r["counts"]["leaver"], r["counts"]["unused_never"] + r["counts"]["unused_lapsed"],
             r["counts"]["underused"], r["counts"]["protected"], two(r["target_base"], r["target_high"]), two(r["removed_base"], r["removed_high"]),
             f"retired in {retired[r['tool_id']]}" if r["tool_id"] in retired else two(r["saving_base"], r["saving_high"], "{:,.0f}"), r["effective"]) for r in res["rs"]]
    L.append(table(["Tool", "Bought", "Assigned", "Unassigned", "Leavers", "Unused", "Under-used", "Admin or integration", "Seats after", "Removed", "Saving EUR", "Starts"], rows))
    L.append("")
    L.append("A seat unused for two months is not always surplus. A seat used within the last four months is called quiet and is not cut, which protects a quarterly user. Someone who comes back less often than that still looks like someone who stopped. "
             "Each tool owner should confirm the seats in `out/seat_review.csv` before notice goes out.")
    L.append("")
    L.append(f"Admin and integration seats ({cnt('protected')}) are never called unused. They are listed in `out/seat_review.csv` for the owner to confirm. "
             f"{cnt('grace')} seats were assigned inside the last {cfg['usage']['grace_days']} days and are not judged yet.")
    L.append("")
    L.append("## 7. Overlap")
    L.append("")
    m = res["methods"]
    flagged = [p for p in res["pairs"] if p["flag_weighted"]]
    L.append(f"Overlap is the share of one tool's real use that another tool could carry, weighted by what the team actually does in the tool. A pair is flagged at {cfg['overlap']['threshold']:.2f} or more. "
             f"{len(flagged)} of {len(res['pairs'])} pairs are flagged.")
    L.append("")
    rows = []
    for p in flagged:
        r, k = p["retire_weighted"], p["keep_weighted"]
        rows.append((f"{name(p['tool_a'])} and {name(p['tool_b'])}", f"{p['cover_a_by_b']:.2f} and {p['cover_b_by_a']:.2f}", f"{p['active_a']} and {p['active_b']}",
                     f"Keep {name(k)}, retire {name(r)}" if r else "No tool can go",
                     ("Usage is similar, so the direction comes from which tool is fully covered. " if p["usage_similar"] else "") + (
                         "Lost: " + "; ".join(f"{c.replace('_', ' ')} ({h}, {s:.0%})" for c, h, s in p["lost"]) if p["lost"] else "Nothing that is used is lost")))
    L.append(table(["Pair", "Cover of each by the other", "Active users", "Decision", "Note"], rows))
    near = sorted([p for p in res["pairs"] if not p["flag_weighted"]], key=lambda p: -p["weighted_score"])[:1]
    for p in near:
        L.append("")
        L.append(f"Closest miss: {name(p['tool_a'])} and {name(p['tool_b'])} at {p['weighted_score']:.2f}. It is not flagged and not recommended.")
    L.append("")
    L.append(f"Weighted against a plain count of shared capabilities, at the same {cfg['overlap']['threshold']:.2f} bar: the weighted score flags {len(m['flag_weighted'])} pairs and the plain count flags {len(m['flag_plain'])}. "
             f"The plain count would retire {len(m['retire_plain'])} tools and the weighted score {len(m['retire_weighted'])}. "
             "Most of the extra plain flags are small tools that list capabilities a larger tool also lists. The weighting ignores capabilities a tool holds but nobody uses. "
             "The data was built with tools that list many such capabilities, so the size of the gap reflects that.")
    L.append("")
    L.append("## 8. What could change these numbers")
    L.append("")
    L.append("- Seats are priced at the contract unit price after any uplift. A vendor may refuse a mid-term seat cut or a seat floor lower than the one in the contract.")
    L.append(f"- The uplift range assumes {pct(cfg['plan']['uplift_negotiation_share']['low'])} to {pct(cfg['plan']['uplift_negotiation_share']['high'])} of the uplift is won back. That is a typed assumption.")
    L.append("- The medium and large savings depend on users moving to a tool that carries their work. The pair table shows what is covered. Only a pilot shows whether people accept it.")
    L.append("- No termination fees or early-exit rights are in the data. They are assumed not to exist.")
    L.append("- Usage is monthly. Two whole months stand for the last 60 days.")
    L.append("")
    L.append("## 9. Rows set aside")
    L.append("")
    if d.quarantine:
        L.append(f"{len(d.quarantine)} input rows were set aside and are not in any figure above. They are in `out/quarantine.csv`.")
        L.append("")
        L.append(table(["File", "Line", "Reason"], [(q[0], q[1], q[2]) for q in d.quarantine]))
    else:
        L.append("No input row was set aside.")
    for w in d.warnings:
        L.append("")
        L.append(f"Note: {w}.")
    L.append("")
    return "\n".join(L)


def rubric_page(res, cfg):
    r = cfg["rubric"]
    L = ["# Scoring the next tool request", "",
         "Use this before any new tool is bought. Seven questions, each scored 0 to 2, 14 points in all. The scorer is `stackaudit/rubric.py`. The three requests below are generated, not real.", "",
         table(["#", "Question", "Score"], [(n, q, s) for n, (_, q, s) in enumerate(CRITERIA, 1)]), "",
         "## Outcomes", "",
         f"- Approve: {r['approve_min']} points or more and no zero on any question.",
         f"- Pilot first: {r['pilot_min']} to {r['approve_min'] - 1} points, or {r['approve_min']} or more with a zero on a question that does not block.",
         f"- Decline: under {r['pilot_min']} points, or a zero on a blocking question. Blocking questions: " + ", ".join(b.replace("_", " ") for b in r["blocking"]) + ".", "",
         "A request for something the stack already does is declined whatever else it scores. So is one whose records would not map back to the CRM.", "",
         "## Three requests, scored", ""]
    heads = ["Request", "Annual cost EUR"] + [c[0].replace("_", " ") for c in CRITERIA] + ["Total", "Outcome"]
    L.append(table(heads, [(q["title"], f"{q['annual_cost']:,.0f}") + tuple(q["points"][c[0]] for c in CRITERIA) + (q["total"], q["outcome"]) for q in res["rubric"]]))
    L.append("")
    for q in res["rubric"]:
        L.append(f"- {q['title']}: {q['outcome']}. {q['reason']}.")
    L.append("")
    return "\n".join(L)
