"""Markdown for the cash report and the backtest report. Every number comes from the data passed in."""
from datetime import timedelta
from decimal import Decimal

from . import backtest as bt
from . import forecast as fc
from .ledger import ZERO
from .util import fmt_eur

NAMES = {"A": "A (due date)", "B": "B (own lateness)", "C": "C (own lateness plus trend)"}


def e(x, places=0):
    x = Decimal(x)
    return ("-" if x < 0 else "") + "€" + fmt_eur(abs(x), places)


def pct(x, signed=False):
    return f"{x * 100:+.0f}%" if signed else f"{x * 100:.0f}%"


def table(header, rows, align=None):
    align = align or ["---"] * len(header)
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(align) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def cash_report_md(ctx):
    cfg, cur, met, method = ctx["cfg"], ctx["cur"], ctx["metrics"], ctx["method"]
    as_of = cfg["as_of"]
    hz = cur.horizon
    by = cur.by_week()
    L = []
    has_rec = ctx["has_record"]
    L.append(f"# Cash report for Monday {as_of.isoformat()}")
    L.append("")
    why = ("chosen because it has the lowest error over four weeks in the backtest" if has_rec else "used by default, as there is no backtest record") if ctx["auto"] else "set in the config"
    L.append(f"Collections forecast for the next {hz} weeks, from {as_of.isoformat()}. It uses only rows dated before this Monday. "
             f"Method {NAMES[method]}, {why}. This is a collections forecast: cash from invoices and contracts. It has no costs, payroll or tax.")
    L.append("")
    has_record = ctx["has_record"]
    m4, m13 = (met[(method, 4)], met[(method, 13)]) if has_record else (None, None)
    at_risk = sum(by["invoiced_at_risk"], ZERO)
    L.append("## The number")
    L.append("")
    if has_record:
        L.append(f"- Next 4 weeks: **{e(cur.total(4))}**. On past Mondays this method was out by {pct(m4['wape'])} over four weeks and ran {pct(abs(m4['bias']))} {'high' if m4['bias'] > 0 else 'low'}. Read it with that range.")
        L.append(f"- Next {hz} weeks: **{e(cur.total())}**. The 13-week record is {pct(m13['wape'])} error, {pct(abs(m13['bias']))} {'high' if m13['bias'] > 0 else 'low'} (see BACKTEST.md).")
    else:
        L.append(f"- Next 4 weeks: **{e(cur.total(4))}**. Next {hz} weeks: **{e(cur.total())}**. There is no backtest record to judge this by.")
    L.append(f"- Of the {hz}-week figure, {e(at_risk)} is invoiced cash at risk, counted at {pct(cfg['at_risk']['weight'])} of its value.")
    prev_total = ctx["bridge"]["walk"][0][1]
    L.append(f"- Last Monday's {hz}-week forecast was {e(prev_total)}. The change is {e(cur.total() - prev_total)}. The bridge below shows why.")
    L.append("")
    L.append("## Expected cash by week")
    L.append("")
    rows = []
    run = ZERO
    for i in range(hz):
        tot = sum((by[c][i] for c in fc.CATEGORIES), ZERO)
        run += tot
        rows.append([i + 1, (as_of + timedelta(days=7 * i)).isoformat()] + [fmt_eur(by[c][i]) for c in fc.CATEGORIES] + [fmt_eur(tot), fmt_eur(run)])
    tot_row = ["", "Total", *[fmt_eur(sum(by[c], ZERO)) for c in fc.CATEGORIES], fmt_eur(cur.total()), ""]
    rows.append(tot_row)
    L.append(table(["Week", "Starts", "Invoiced, expected", "Invoiced, at risk", "Scheduled, not yet invoiced", "Renewals, weighted", "Total", "Cumulative"], rows,
                   ["---:", "---", "---:", "---:", "---:", "---:", "---:", "---:"]))
    later = sum((ln.amount for ln in cur.lines if ln.week is None and ln.category == "invoiced_expected"), ZERO)
    L.append("")
    L.append(f"Euro amounts. Invoiced cash expected after week {hz}: {e(later)}.")
    L.append("")
    L.append("## What moved since last Monday")
    L.append("")
    br = ctx["bridge"]
    L.append(table(["Step", "EUR"], [[a, fmt_eur(b)] for a, b in br["walk"]], ["---", "---:"]))
    L.append("")
    L.append(f"The walk {'adds up' if br['closes'] else 'DOES NOT add up'} to this Monday's {hz}-week forecast.")
    w1 = br["week1"]
    L.append("")
    got = f" Cash actually received that week: {e(br['received'])}." if br.get("received") is not None else ""
    L.append(f"Last Monday expected {e(w1['expected'])} for the week that just ended. {e(w1['still_open'])} of that is still open and has moved to a later week.{got}")
    labels = {"slipped_in": "Slipped in from last week", "pushed_out": "Pushed later than the window", "collected": "Collected ahead of its forecast week", "gone": "Written off or removed",
              "came_in": "Came into the window", "new": "New", "re_estimated": "Re-estimated"}
    for tag in ("slipped_in", "pushed_out", "collected", "gone", "new"):
        items = br["who"].get(tag, [])
        if items:
            L.append("")
            L.append(f"{labels[tag]}, largest first: " + "; ".join(f"{n} ({c}) {e(d)}" for c, n, d in items[:3]) + ".")
    if w1["slipped"]:
        L.append("")
        L.append("Largest items from last week's week 1 that are still open: " + "; ".join(
            f"{ctx['world'].name(c)} ({c}) {e(a)}, now expected {d.isoformat()}" for a, c, d, wk in w1["slipped"][:3]) + ".")
    L.append("")
    L.append("## Ageing of open invoices")
    L.append("")
    tot_open = sum((a for _, a, _ in ctx["ageing"]), ZERO)
    L.append(table(["Days past due", "Open EUR", "Invoices", "Share"], [[lab, fmt_eur(a), n, pct(float(a / tot_open)) if tot_open else "0%"] for lab, a, n in ctx["ageing"]] +
                   [["Total", fmt_eur(tot_open), sum(n for _, _, n in ctx["ageing"]), "100%"]], ["---", "---:", "---:", "---:"]))
    L.append("")
    L.append("## Top late payers")
    L.append("")
    L.append("Ranked by each customer's own typical lateness, among customers with at least 3 settled invoices.")
    L.append("")
    L.append(table(["Customer", "Typical days late", "Last invoice days late", "Settled invoices", "Trend term (days)", "Open EUR"],
                   [[f"{r['name']} ({r['customer_id']})", f"{r['typical']:.0f}", r["latest"], r["settled"], f"{r['trend']:+.0f}", fmt_eur(r["open"])] for r in ctx["top"]],
                   ["---", "---:", "---:", "---:", "---:", "---:"]))
    L.append("")
    wl = ctx["worklist"]
    L.append("## Collections worklist, top 5")
    L.append("")
    L.append(f"{len(wl)} customers are on the full list (out/collections_worklist.csv).")
    L.append("")
    L.append(table(["Rank", "Customer", "Overdue EUR", "Days past due", "Usual lateness", "Owner", "Reason"],
                   [[r["rank"], f"{r['customer']} ({r['customer_id']})", fmt_eur(r["overdue_eur"]), r["oldest_days_past_due"], f"{r['typical_lateness_days']:.0f}",
                     r["suggested_owner"], r["reason"]] for r in wl[:5]], ["---:", "---", "---:", "---:", "---:", "---", "---"]))
    L.append("")
    nf = ctx["now_flags"]
    L.append("## Early warning for customer success")
    L.append("")
    L.append(f"{len(nf)} customer{' is' if len(nf) == 1 else 's are'} flagged this Monday as paying later each time. {len(ctx['flag_rows'])} have been flagged at some point since {cfg['window_start'].isoformat()}. "
             "The check against churn data is in EARLY_WARNING.md.")
    for r in [x for x in ctx["ew_rows"] if x[6] == "true"][:5]:
        what = f"slope {r[8]} days per invoice, latest {r[9]} days late" if r[7] == "trend" else f"open invoice {r[9]:.0f} days past due, later than ever before"
        L.append(f"- {r[1]} ({r[0]}), CSM {r[2]}: first flagged {r[3]}, {r[7]} flag, {what}.")
    ex = ctx["example"]
    if ex:
        L.append("")
        L.append("## One late payer through the report")
        L.append("")
        L.extend(example_block(ctx, ex))
    L.append("")
    L.append("## The three methods today")
    L.append("")
    rows = [[NAMES[m], fmt_eur(ctx["fcs"][m].total(1)), fmt_eur(ctx["fcs"][m].total(4)), fmt_eur(ctx["fcs"][m].total(8)), fmt_eur(ctx["fcs"][m].total())] for m in fc.METHODS]
    L.append(table(["Method", "Week 1", "4 weeks", "8 weeks", "13 weeks"], rows, ["---", "---:", "---:", "---:", "---:"]))
    L.append("")
    return "\n".join(L)


def example_block(ctx, cid):
    hist, world = ctx["hist"], ctx["world"]
    hs = hist.by_cust.get(cid, [])
    typ, basis = hist.typical(cid)
    out = [f"{world.name(cid)} ({cid}) is flagged as paying later each time." if cid in ctx["now_flags"] else f"{world.name(cid)} ({cid}) is one of the slowest payers.", ""]
    out.append(f"- History: days late on the last settled invoices, oldest first: {', '.join(str(x[3]) for x in hs[-6:])}.")
    out.append(f"- Typical lateness (weighted median, {basis} basis): {typ:.0f} days. Trend term for method C: {hist.trend(cid):+.0f} days.")
    for m in fc.METHODS:
        for ln in ctx["fcs"][m].lines:
            if ln.customer_id == cid and ln.invoice_id and ln.category in ("invoiced_expected", "invoiced_at_risk"):
                wk = f"week {ln.week}" if ln.week else "after the horizon"
                out.append(f"- Method {m}: {ln.invoice_id} ({e(ln.amount_full)}, due {ln.due_date.isoformat()}) expected on {ln.expected_date.isoformat()}, {wk}, counted at {e(ln.amount)} as {fc.CATEGORY_LABEL[ln.category].lower()}.")
    wrow = next((r for r in ctx["worklist"] if r["customer_id"] == cid), None)
    if wrow:
        out.append(f"- Worklist: rank {wrow['rank']}, owner {wrow['suggested_owner']}. {wrow['reason']}")
    else:
        out.append("- Worklist: not listed. Nothing is past due beyond the customer's own pattern.")
    if cid in ctx["flag_rows"]:
        f = ctx["flag_rows"][cid]
        out.append(f"- Early warning: first flagged {f['first'].isoformat()} ({f['type']} flag), flagged on {f['weeks']} Mondays. Customer success owner: CSM {world.customers[cid]['csm_id']}.")
    else:
        out.append("- Early warning: not flagged.")
    return out


def backtest_md(ctx):
    cfg, met, rows, method = ctx["cfg"], ctx["metrics"], ctx["bt_rows"], ctx["method"]
    hz = cfg["horizons"]
    good = cfg["report"]["good_wape"]
    first = bt.backtest_mondays(cfg)[0]
    n_m = len({r[0] for r in rows})
    L = ["# Backtest: how wrong the Monday number has been", ""]
    L.append(f"Every Monday from {first.isoformat()} (after {cfg['warm_up_weeks']} weeks of warm-up) to {cfg['as_of'].isoformat()} was forecast again using only rows dated before that Monday, "
             f"then compared with the cash that really arrived. {n_m} Mondays have at least one horizon that is fully observed. Cash is cumulative: the horizon of 4 weeks means the total over the next 4 weeks.")
    L.append("")
    L.append("Error is the sum of absolute errors over the sum of actual cash (weighted absolute percentage error). Bias is the sum of forecast minus actual over the sum of actual: positive means the forecast ran high. "
             "The data is synthetic.")
    L.append("")
    hdr = ["Method"] + [f"{h} wk error" for h in hz] + [f"{h} wk bias" for h in hz]
    body = []
    for v in bt.VARIANTS:
        body.append([bt.LABEL[v]] + [pct(met[(v, h)]["wape"]) for h in hz] + [pct(met[(v, h)]["bias"], True) for h in hz])
    body.append(["Mondays scored"] + [met[("A", h)]["n"] for h in hz] + ["", "", "", ""])
    L.append(table(hdr, body, ["---"] + ["---:"] * 8))
    L.append("")
    L.append("## Which method wins where")
    L.append("")
    winners = {}
    for h in hz:
        ranked = sorted(("A", "B", "C"), key=lambda v: (met[(v, h)]["wape"], v))
        w, s = ranked[0], ranked[1]
        margin = (met[(s, h)]["wape"] - met[(w, h)]["wape"]) * 100
        winners[h] = (w, margin, met[(w, h)]["wape"])
        verdict = "good" if met[(w, h)]["wape"] < good else f"not good (above {pct(good)})"
        rr = met[("run_rate", h)]["wape"]
        L.append(f"- {h} week{'s' if h > 1 else ''}: {NAMES[w]} wins by {margin:.1f} points over {NAMES[s]}, at {pct(met[(w, h)]['wape'])} error, {pct(abs(met[(w, h)]['bias']))} {'high' if met[(w, h)]['bias'] > 0 else 'low'}. That is {verdict}. The trailing run-rate gets {pct(rr)}.")
    L.append("")
    close = [h for h in hz if winners[h][1] < 1.0]
    if close:
        L.append(f"Where the margin is under one point ({', '.join(str(h) for h in close)} weeks) the methods are not separable on this sample.")
    notgood = [h for h in hz if winners[h][2] >= good]
    if notgood:
        L.append(f"No method is good at {', '.join(str(h) for h in notgood)} weeks. The reasons are in the next section.")
    L.append("")
    L.append("## Why the error is what it is")
    L.append("")
    amounts = sorted((i.amount for i in ctx["ledger"].invoices.values()), reverse=True)
    top_share = sum(amounts[:5]) / sum(amounts)
    L.append(f"- Concentration: the 5 largest invoices are {pct(float(top_share))} of all invoiced value. One large customer paying 30 days off its pattern moves a 4-week figure a lot.")
    h4 = [r for r in rows if r[1] == 4 and r[2] == method]
    errs = sorted(((abs(f - a), m, f, a) for m, h, v, f, a in h4), reverse=True)
    tot_err = sum((x[0] for x in errs), ZERO)
    top3 = sum((x[0] for x in errs[:3]), ZERO)
    L.append(f"- The 3 worst Mondays at 4 weeks carry {pct(float(top3 / tot_err))} of the total absolute error of method {method}: " +
             "; ".join(f"{m.isoformat()} forecast {e(f)}, actual {e(a)}" for _, m, f, a in errs[:3]) + ".")
    bs = ctx["basis"]
    L.append("- Where the 4-week error sits, by invoice (share of summed absolute error, share of forecast cash): " +
             "; ".join(f"{k} {pct(v['error_share'])} of error, {pct(v['forecast_share'])} of cash" for k, v in bs.items()) +
             ". Invoices dated from the segment figure have no history of their own, mostly first invoices of new customers.")
    L.append("- New customers that sign after a Monday are not in that Monday's forecast, so long horizons run low. Customers who dispute or stop paying are only known once the dispute or churn date has passed.")
    L.append("")
    L.append("## What each extra step buys")
    L.append("")
    trend = {h: (met[("B", h)]["wape"] - met[("C", h)]["wape"]) * 100 for h in hz}
    ren = {h: (met[("B_flat_renewals", h)]["wape"] - met[("B", h)]["wape"]) * 100 for h in hz}
    L.append(table(["Step", *[f"{h} wk" for h in hz]], [["Trend term (error of B minus error of C, points)", *[f"{trend[h]:+.1f}" for h in hz]],
                                                         ["Renewal weighting (error of B with renewals at 100% minus error of B, points)", *[f"{ren[h]:+.1f}" for h in hz]]],
                   ["---"] + ["---:"] * len(hz)))
    L.append("")
    L.append("A positive number means the step lowered the error. A negative number means it raised it.")
    L.append("")
    tsum, rsum = sum(trend.values()), sum(ren.values())
    cut = "trend term" if tsum <= rsum else "renewal weighting"
    L.append(f"Summed over the four horizons the trend term is worth {tsum:+.1f} points and the renewal weighting {rsum:+.1f} points. The step that adds least is the {cut}.")
    L.append("")
    L.append("![Four-week forecast against cash received](charts/forecast_vs_actual.png)")
    L.append("")
    L.append("![Error by horizon](charts/error_by_horizon.png)")
    L.append("")
    w4 = winners[4]
    h13 = met[(method, 13)]
    facts = {
        "chart1_title": f"Four-week forecasts ran {pct(abs(met[(method, 4)]['bias']))} {'high' if met[(method, 4)]['bias'] > 0 else 'low'} on average",
        "chart2_title": "Error shrinks, then grows again at 13 weeks" if met[("B", 13)]["wape"] > met[("B", 8)]["wape"] else "Error falls as the horizon grows",
        "chart3_title": f"{pct(float(sum(ctx['cur'].by_week()['invoiced_expected'], ZERO) / ctx['cur'].total()))} of 13-week cash is already invoiced",
        "summary": {
            "backtest_mondays": n_m,
            "wape": {f"{v}_{h}": round(met[(v, h)]["wape"], 4) for v in bt.VARIANTS for h in hz},
            "bias": {f"{v}_{h}": round(met[(v, h)]["bias"], 4) for v in bt.VARIANTS for h in hz},
            "n_scored": {str(h): met[("A", h)]["n"] for h in hz},
            "winner": {str(h): winners[h][0] for h in hz},
            "winner_margin_points": {str(h): round(winners[h][1], 1) for h in hz},
            "trend_points": {str(h): round(trend[h], 1) for h in hz},
            "renewal_points": {str(h): round(ren[h], 1) for h in hz},
            "step_to_cut": cut,
        },
    }
    return "\n".join(L), facts
