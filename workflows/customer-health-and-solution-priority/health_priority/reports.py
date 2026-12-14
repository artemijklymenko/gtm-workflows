"""Write the two markdown reports from the pipeline results. Every number comes from the run."""
import statistics

from . import atrisk, backtest, health, priority


def eur(v):
    """EUR with thousands separators."""
    return f"EUR {v:,.0f}"


def pct(v):
    """Share as a whole percent, or n/a."""
    return "n/a" if v is None else f"{v:.0%}"


def table(headers, rows):
    """A markdown table."""
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def band_arr(R):
    """Customer count and ARR per band as of the as-of month."""
    out = {b: [0, 0.0] for b in ("green", "amber", "red", "too_new")}
    silent = [0, 0.0]
    for cid, r in R["now"].items():
        arr = R["customers"][cid]["arr_current_eur"]
        out[r["band"]][0] += 1
        out[r["band"]][1] += arr
        if r["silent_decline"]:
            silent[0] += 1
            silent[1] += arr
    return out, silent


def survey_facts(R):
    """Survey answer rate in survey months and the usage gap between answered and unanswered months."""
    survey_months = sorted({r["month"] for rows in R["inputs"].values() for r in rows if r["survey_score"] is not None})
    ans, miss = [], []
    for rows in R["inputs"].values():
        for r in rows:
            if r["month"] in survey_months:
                (ans if r["survey_score"] is not None else miss).append(r["active_seats"] / r["seats_purchased"])
    return {"months": survey_months, "answered": len(ans), "missing": len(miss),
            "rate": len(ans) / (len(ans) + len(miss)),
            "usage_answered": statistics.mean(ans), "usage_missing": statistics.mean(miss)}


def silent_facts(R):
    """Customers that ever carried the second-opinion flag: first month, outcome, band then and band in the last flagged month."""
    out = {}
    for cid, months in R["scores"].items():
        flagged = sorted(m for m, r in months.items() if r["silent_decline"])
        if flagged:
            out[cid] = {"first": flagged[0], "status": R["customers"][cid]["status"],
                        "band_first": months[flagged[0]]["band"], "band_last": months[flagged[-1]]["band"]}
    return out


METHOD_NAMES = {"composite": "Composite score", "usage": "Usage share alone", "usage_trend": "Usage share plus trend"}


def verdict(bt):
    """What the three-way comparison supports, written from the numbers of this run."""
    red = {k: {m: bt["by_lead"][k][m]["events"]["red"] for m in backtest.METHODS} for k in (1, 2, 3)}
    n = {k: bt["by_lead"][k]["composite"]["events"]["n_observed"] for k in (1, 2, 3)}
    best = {k: max(red[k]["usage"], red[k]["usage_trend"]) for k in (1, 2, 3)}
    gain = {k: red[k]["composite"] - best[k] for k in (1, 2, 3)}
    d, lo, hi = bt["auc"]["diff"]
    parts = []
    if gain[1] <= 0 and gain[2] <= 0:
        parts.append("The fairer baseline, usage share plus trend, ties or beats the composite at one and two months "
                     f"({red[1]['usage_trend']} against {red[1]['composite']} of {n[1]}, and {red[2]['usage_trend']} against {red[2]['composite']} of {n[2]}).")
    else:
        parts.append(f"At one and two months the composite is ahead of the best baseline by {gain[1]} and {gain[2]} customers.")
    if gain[3] > 0:
        parts.append(f"At three months the composite's edge is {gain[3]} customers ({red[3]['composite']} against {best[3]} of {n[3]}), on a very small sample.")
    else:
        parts.append(f"At three months the composite does not beat the best baseline ({red[3]['composite']} against {best[3]} of {n[3]}).")
    parts.append(f"The AUC difference between the composite and usage plus trend is {d:+.3f}, with a 95% interval of {lo:+.3f} to {hi:+.3f}"
                 + (", which includes zero." if lo <= 0 <= hi else ", which excludes zero."))
    if gain[3] > 0 and gain[1] <= 0 and gain[2] <= 0:
        parts.append("On this data the composite's value is earlier warning at three months, coming from late invoices and executive silence, which move before usage does. "
                     "That rests on a few customers. A team short on time could start with usage plus trend and add the other components later.")
    return " ".join(parts)


def easier_than_real(bt):
    """The 'why this is easier than real life' paragraph, with the score ranges from this run."""
    ev_lo, ev_hi = bt["score_ranges"]["events"]
    rn_lo, rn_hi = bt["score_ranges"]["renewed"]
    gap = ("with no overlap" if ev_hi < rn_lo else "with some overlap")
    return (
        "**Why this is easier than real life.** The data is synthetic and the warning signals are strong and clean by construction. "
        f"One month before an event, event customers score {ev_lo:.0f} to {ev_hi:.0f} and renewed customers {rn_lo:.0f} to {rn_hi:.0f}, {gap}. Real signals are noisier. "
        f"The renewed comparison group is only {len(bt['renewals'])} customers, and it is a survivor group: customers whose renewal falls after the data window are not in it. "
        "A real version should be expected to catch fewer leavers and to raise more false alarms. Read the hit rates below as what happened in this data, not as a measure of how the score would perform elsewhere.\n")


NOT_ADDITIVE = ("Revenue is the current ARR of the customers behind each solution, counted once per customer per solution. "
                "A customer that asks for several solutions appears in each row, so these figures do not add up across rows.")


def alert_volume_text(bt):
    """Alert volume and outcomes of red customers, written from backtest['volume']."""
    v = bt["volume"]
    rows = [("Red customers per month (average, highest)", f"{v['avg_red']:.1f}, {v['max_red']}"),
            ("New reds per month (average, highest)", f"{v['avg_new']:.1f}, {v['max_new']}"),
            ("Customers ever red", f"{v['ever_red']} of {v['customers_scored']}"),
            ("... of those, ended in a churn or downgrade", v["ended_event"]),
            ("... of those, renewed", v["renewed"]),
            ("... of those, still open (no renewal date passed yet)", v["still_open"]),
            (f"Red customer-months followed by a churn or downgrade within {v['horizon']} months",
             f"{v['followed']} of {v['red_months']} ({pct(v['followed_share'])})")]
    return ("What a CSM team would face. A hit rate says nothing about how many alerts it takes to get the hits:\n\n"
            + table(["Alert volume and outcome", "Value"], rows)
            + "\n\nRed counts include customers in their last months before leaving. New reds exclude the first month of the data, where every red would count as new.\n")


def cut_point_section(bt, hc):
    """Where the cut points came from, and how much the backtest moves when they move."""
    sens, sh = bt["sensitivity"], bt["band_shares"]
    g, a = hc["bands"]["green_min"], hc["bands"]["amber_min"]
    rows = []
    for x in sens:
        cur = " (used)" if (x["green_min"], x["amber_min"]) == (g, a) else ""
        cells = [f"{x['green_min']} / {x['amber_min']}{cur}", pct(x["red_share"])]
        cells += [f"{x['events'][k][0]} of {x['events'][k][1]}" for k in (1, 2, 3)]
        cells += [f"{x['renewed'][k][0]} of {x['renewed'][k][1]}" for k in (1, 2, 3)]
        rows.append(cells)
    spread = {k: (min(x["events"][k][0] for x in sens), max(x["events"][k][0] for x in sens), sens[0]["events"][k][1]) for k in (1, 2, 3)}
    wrong = (min(x["renewed"][k][0] for x in sens for k in (1, 2, 3)), max(x["renewed"][k][0] for x in sens for k in (1, 2, 3)))
    L = ["### Band cut points: where they came from and how much they matter\n"]
    L.append(f"The cut points were first {65}/{45}, then changed once to {g}/{a} after the first results were seen. They are therefore not a clean out-of-sample setting, and {g}/{a} also happens to do well at two and three months among nearby settings. "
             f"They are kept as they are, not re-tuned. With them, {pct(sh['red_of_banded'])} of customer-months that have a band are red ({round(sh['red_of_banded'] * sh['banded_months'])} of {sh['banded_months']}, about one in {1 / sh['red_of_banded']:.0f}), and {pct(sh['red_of_all'])} of all {sh['all_months']} customer-months.\n")
    L.append("Events red, and renewed customers wrongly red, at 1, 2 and 3 months before, when only the cut points change (green from / amber from):\n")
    L.append(table(["Cut points", "Red share of banded months", "Events red 1 mo", "Events red 2 mo", "Events red 3 mo", "Renewed red 1 mo", "Renewed red 2 mo", "Renewed red 3 mo"], rows) + "\n")
    L.append(f"What holds: one month before, {spread[1][0] if spread[1][0] == spread[1][1] else str(spread[1][0]) + ' to ' + str(spread[1][1])} of {spread[1][2]} events are red under every setting, so the one-month result does not depend on the cut points. "
             f"What moves: two months before it ranges from {spread[2][0]} to {spread[2][1]} of {spread[2][2]}, and three months before from {spread[3][0]} to {spread[3][1]} of {spread[3][2]}. "
             f"Higher cut points make more months red, so they catch more and raise more false alarms (renewed customers wrongly red: {wrong[0]} to {wrong[1]} per cell). "
             "A hit rate at two or three months is a statement about the cut points as much as about the score.\n")
    return "\n".join(L)


def health_report(R, chart_dir="charts"):
    """HEALTH_REPORT.md for a Head of CS."""
    cfg, bt = R["cfg"], R["backtest"]
    hc = cfg["health"]
    bands, silent = band_arr(R)
    total_arr = sum(v[1] for v in bands.values())
    n_now = sum(v[0] for v in bands.values())
    at_risk = R["at_risk"]
    ar_arr = sum(r["arr_eur"] for r in at_risk)
    tn = R["too_new"]
    tn_onboarding = sum(1 for r in tn if r["onboarding"])
    sv, sd = survey_facts(R), silent_facts(R)
    ev, rn = bt["events"], bt["renewals"]
    anniv = sum(1 for cid, _, _ in ev if R["customers"][cid]["churn_or_downgrade_date"][5:] == R["customers"][cid]["contract_start_date"][5:])
    n_ev = len(ev)
    L = []
    L.append("# Customer health report\n")
    L.append(f"As of {cfg['as_of_date']}. Synthetic data for a fictional company (Nethbrook). Generated by `run.py`; do not edit by hand.\n")
    L.append("## What to look at first\n")
    L.append(f"- {n_now} customers under contract: {bands['green'][0]} green, {bands['amber'][0]} amber, {bands['red'][0]} red, and {bands['too_new'][0]} too new to score (no band, see below).")
    L.append(f"- {len(at_risk)} customers are on the at-risk list ({bands['red'][0]} red, {sum(1 for r in at_risk if r['silent_decline'] and r['band'] != 'red')} more with the second opinion flag for large accounts). Together they hold {eur(ar_arr)} of {eur(total_arr)} ARR ({ar_arr / total_arr:.0%}).")
    n_open = sum(1 for r in at_risk if r["status"] == atrisk.OPEN)
    n_dg = sum(1 for r in at_risk if r["status"] == atrisk.DOWNGRADED)
    n_rn = sum(1 for r in at_risk if r["status"] == atrisk.RENEWED_RED)
    L.append(f"- Only {n_open} of them are open alerts with a renewal still ahead. {n_dg} already downgraded and {n_rn} renewed and are red again.")
    big_risk = [r for r in at_risk if r["arr_eur"] >= 25000 and r["status"] == atrisk.OPEN]
    L.append(f"- {len(big_risk)} open alerts are above EUR 25,000: " + ", ".join(f"{r['name']} ({eur(r['arr_eur'])})" for r in big_risk[:6]) + ".")
    L.append(f"- Backtest: {bt['methods']['composite']['lead']['events_with_red']} of {bt['methods']['composite']['lead']['events_with_history']} customers that churned or downgraded had been red at some point in the six months before, a median of {bt['methods']['composite']['lead']['median_lead']:.0f} months ahead. Sample is small and the data is easy, see the caveats.\n")
    L.append("## The heatmap\n")
    L.append(f"![Health heatmap]({chart_dir}/health_heatmap.png)\n")
    L.append("Each row is a customer, each column a month. Letters repeat the colour so the chart works without colour vision. Blue is the green band (healthy), yellow is amber (watch), red is red (at risk). Hatched N is too new to score and has no band. Plain light grey means no data: not yet a customer, or already gone. `*` marks the second opinion flag for large accounts.\n")
    L.append("## How the score is built\n")
    rows = []
    desc = {"usage_share": "Active seats / seats bought", "usage_trend": "Average of last 3 monthly usage trends (capped)",
            "tickets": "Recent tickets against the customer's own earlier months", "invoice_late": "Average days late",
            "exec_contact": "Days since last executive contact", "survey": "Latest survey answer (0-10), up to 6 months old"}
    for k, v in hc["components"].items():
        rows.append((k.replace("_", " "), desc[k], f"{v['weight']:.2f}", f"{v['bad']:g}", f"{v['good']:g}"))
    L.append(table(["Component", "Measured as", "Weight", "Scores 0 at", "Scores 100 at"], rows) + "\n")
    L.append(f"Score is the weighted average of the components that have data, 0 to 100. Green is {hc['bands']['green_min']} and above, amber {hc['bands']['amber_min']} to under {hc['bands']['green_min']}, red under {hc['bands']['amber_min']}. "
             f"A missing component (no survey this quarter, no ticket baseline yet) is left out and the other weights are rescaled. It is never filled with a neutral number. "
             f"In the first {hc['onboarding_months']} months of a contract usage share and trend are left out, because every new customer starts low and ramps up. "
             f"A customer inside that window, or with data for under {hc['too_new']['min_weight_available']:.0%} of the weight, is too new to score: it gets no band and is listed separately. Right now that is {len(tn)} customers ({tn_onboarding} inside the onboarding window, {len(tn) - tn_onboarding} on low weight alone). "
             f"Customers past the window with data for {hc['too_new']['min_weight_available']:.0%} or more of the weight are scored on what they have. A customer with a thin but sufficient history (for example no survey and no ticket baseline) is therefore scored on fewer components, and its band is less certain.\n")
    L.append("## At-risk list\n")
    L.append("Open alerts come first: red customers (or second opinion flags) whose renewal is still ahead and who have not downgraded. "
             "The last table in this section is history: customers that already downgraded, or renewed and are red again.\n")
    head = ["Customer", "ID", "ARR", "Renewal", "CSM", "Band", "Score", "Top reasons", "Months of data"]

    def risk_row(r):
        band = r["band"] + (" + second opinion (large account)" if r["silent_decline"] and r["band"] == "red" else (" (second opinion, large account)" if r["silent_decline"] else ""))
        reasons = "; ".join(x for x in r["reasons"] if x != health.SECOND_OPINION) or "see second opinion"
        return (r["name"], r["customer_id"], eur(r["arr_eur"]), r["renewal_date"], r["csm"], band, f"{r['score']:.0f}", reasons, r["months_of_history"])
    open_rows = [r for r in at_risk if r["status"] == atrisk.OPEN]
    done_rows = [r for r in at_risk if r["status"] != atrisk.OPEN]
    L.append(f"### Open alerts ({len(open_rows)}, {eur(sum(r['arr_eur'] for r in open_rows))} ARR)\n")
    L.append(table(head, [risk_row(r) for r in open_rows]) + "\n")
    watch = R["watch"]
    amber_min = hc["bands"]["amber_min"]
    L.append(f"### Watch list: amber, not on the lists above ({len(watch)}, {eur(sum(r['arr_eur'] for r in watch))} ARR)\n")
    L.append("Amber customers (score from {} to under {}) that are scored, have a renewal ahead and carry no second opinion flag. They are not alerts. A CSM can check them before the renewal conversation; the points-above-red column shows how far each is from the red line. "
             "Amber customers with the second opinion flag are already in the open alerts.\n".format(amber_min, hc["bands"]["green_min"]))
    L.append(table(["Customer", "ID", "ARR", "Renewal", "CSM", "Score", "Points above red", "Why amber", "Months of data"],
                   [(r["name"], r["customer_id"], eur(r["arr_eur"]), r["renewal_date"], r["csm"], f"{r['score']:.1f}", f"{r['score'] - amber_min:.1f}",
                     "; ".join(r["reasons"]) or "no single component under 70", r["months_of_history"]) for r in watch]) + "\n")
    L.append(f"### Already downgraded, or renewed and red again ({len(done_rows)}, {eur(sum(r['arr_eur'] for r in done_rows))} ARR)\n")
    L.append(table(["Status"] + head, [(r["status"],) + risk_row(r) for r in done_rows]) + "\n")
    L.append("Sorted by ARR within each table. The watch list does not count in the at-risk totals above. Reasons are the components that cost the most points. Renewal date is the next renewal after the as-of date. "
             "Renewed means a renewal date has passed since the contract start; these customers may have been red before or after that renewal.\n")
    L.append("## Too new to score\n")
    L.append(f"These {len(tn)} customers are in their first {hc['onboarding_months']} months, or have too little data. They get no band, are left out of the band counts and show as hatched N cells in the heatmap. "
             "A partial score is shown only so a CSM can see what is known so far; do not read it as a band. Usage share is shown but not scored while a customer ramps up.\n")
    label = {"usage_share": "usage share", "usage_trend": "usage trend", "tickets": "tickets", "invoice_late": "invoices", "exec_contact": "exec contact", "survey": "survey"}
    rows = []
    for r in tn:
        last = R["inputs"][r["customer_id"]][-1]
        known = ", ".join(f"{label[k]} {v:.0f}" for k, v in r["components"].items() if v is not None)
        rows.append((r["name"], r["customer_id"], eur(r["arr_eur"]), r["start"], r["months_of_history"], f"{r['weight_available']:.0%}",
                     f"{r['usage_share_raw']:.0%}", f"{last['invoice_days_late_90d']:g}", known, f"{r['partial_score']:.0f}"))
    L.append(table(["Customer", "ID", "ARR", "Contract start", "Months of data", "Weight with data", "Usage share now (not scored)", "Days late", "Components scored (0-100)", "Partial score (no band)"], rows) + "\n")
    L.append("## Did the score flag customers before they left?\n")
    L.append(easier_than_real(bt))
    L.append(f"Test on {len(ev)} customers that churned or downgraded and {len(rn)} that renewed. For each, the band is read 1, 2 and 3 months before the event month using only data up to that month. "
             f"Events early in the data window have fewer than 3 months of history, or were too new to score a month before, so the count differs by row.\n")
    rows = []
    for k in (1, 2, 3):
        for m in backtest.METHODS:
            e, r = bt["by_lead"][k][m]["events"], bt["by_lead"][k][m]["renewed"]
            rows.append((f"{k} month(s) before", METHOD_NAMES[m], f"{e['red']} of {e['n_observed']} ({pct(e['red_rate'])})", f"{e['flagged']} of {e['n_observed']} ({pct(e['flagged_rate'])})",
                         f"{r['red']} of {r['n_observed']} ({pct(r['red_rate'])})", f"{r['flagged']} of {r['n_observed']} ({pct(r['flagged_rate'])})"))
    L.append(table(["When", "Method", "Events: red (hit)", "Events: amber or red", "Renewed: red (false alarm)", "Renewed: amber or red"], rows) + "\n")
    mm = bt["methods"]
    L.append("- Fair comparison: the two baselines are matched to the composite on alert volume, on the same rows (customer-months that have a band). "
             "Their cut points use only months up to the month being scored, so they have no lookahead. A no-lookahead cut cannot match the composite exactly in every month, "
             f"so the realised red counts are: composite {mm['composite']['red_rows']} of {mm['composite']['rows']} customer-months, usage alone {mm['usage']['red_rows']}, usage plus trend {mm['usage_trend']['red_rows']}.")
    lt = ", ".join(f"{METHOD_NAMES[m].lower()}: red at some point for {mm[m]['lead']['events_with_red']} of {mm[m]['lead']['events_with_history']}, median first red {mm[m]['lead']['median_lead']:g} months ahead" for m in backtest.METHODS)
    L.append(f"- Lead time, red at some point in the 6 months before the event: {lt}.")
    au = bt["auc"]
    L.append("- Ranking quality (AUC, 0.5 is chance, 1.0 is perfect), with a 95% bootstrap interval that resamples customers: "
             + "; ".join(f"{METHOD_NAMES[m].lower()} {au[m][0]:.2f} ({au[m][1]:.2f} to {au[m][2]:.2f})" for m in backtest.METHODS) + ".\n")
    L.append(alert_volume_text(bt))
    L.append(f"Does the composite earn its complexity? {verdict(bt)}\n")
    L.append(f"Caveats. This is {len(ev)} events and {len(rn)} renewals, so one customer moves a rate by 6 to 7 points. {anniv} of the {n_ev} churns and downgrades fell on the contract anniversary, so the score is mostly judged at renewal moments. The band cut points were changed once after first results, and the onboarding rule was added after looking at the data (see notes/CHANGELOG.md), so neither is a clean out-of-sample choice.\n")
    L.append(cut_point_section(bt, hc))
    sdc = hc["silent_decline"]
    L.append("## Second opinion for large accounts (usage fall check)\n")
    L.append(f"Rule: the customer is a large account, meaning in the top {sdc['top_share']:.0%} of customers under contract by revenue "
             f"(worked out from the data each month; EUR {R['large_threshold']:,.0f} or more in {cfg['as_of_month'][:7]}), has at least {sdc['min_history_months']} months of post-onboarding data, "
             f"and its usage share over the last {sdc['recent_months']} months is at least {sdc['min_relative_drop']:.0%} below its own earlier average. It does not change the band. It puts the customer on the at-risk list with a reason.\n")
    L.append("This is a second opinion on large accounts, not a separate alarm. The definition of a large account was changed after the independent review (see notes/CHANGELOG.md, post-validation change), "
             "from a typed EUR 50,000 floor to the top quarter by revenue, which follows the design's wording about high-revenue customers. The change was made with knowledge of the answer key.\n")
    now_flag = [(cid, r) for cid, r in R["now"].items() if r["silent_decline"]]
    not_red = [(cid, r) for cid, r in now_flag if r["band"] != "red"]
    names = lambda cid: R["accounts"][R["customers"][cid]["account_id"]]["name"]
    L.append(f"Flagged now ({cfg['as_of_month'][:7]}): {len(now_flag)} customers" + (": " + ", ".join(f"{names(cid)} ({cid}, {r['band']})" for cid, r in now_flag) if now_flag else "") + ". "
             f"Not already red: {len(not_red)}" + (": " + ", ".join(f"{names(cid)} ({cid}, {r['band']})" for cid, r in not_red) if not_red else "") + ". "
             "Those are the customers for whom this check adds something the band does not.\n")
    L.append(f"Flagged at some point in the data: {len(sd)} customers.\n")
    rows = [(cid, names(cid), v["first"], v["band_first"], v["status"], v["band_last"]) for cid, v in sd.items()]
    L.append(table(["ID", "Customer", "First flagged", "Band in first flagged month", "Outcome so far", "Band in last flagged month"], rows or [("-", "-", "-", "-", "-", "-")]) + "\n")
    L.append("False alarms cannot be measured on this data: no flagged customer has yet reached a renewal date after being flagged (two churned, the others renew in 2027), so there is no outcome to count. "
             "Expect it to fire on rollouts that settle at a lower level and on seasonal dips. Check a flag against the CSM's own knowledge before acting. "
             "Most large customers here are still inside or just past onboarding, so there is little history for the check to work with.\n")
    L.append("## Checks on the inputs\n")
    L.append(f"- Stale inputs: {len(R['stale'])} customers under contract without a row for {cfg['as_of_month'][:7]}." if R["stale"] else f"- Stale inputs: none. Every customer that has not churned has a row for {cfg['as_of_month'][:7]}.")
    L.append(f"- Survey answer rate in survey months ({', '.join(m[5:7] for m in sv['months'])}): {sv['rate']:.0%} ({sv['answered']} answered, {sv['missing']} not). Average usage share where a survey was answered {sv['usage_answered']:.0%}, where it was not {sv['usage_missing']:.0%}. "
             + ("The gap is small." if abs(sv["usage_answered"] - sv["usage_missing"]) < 0.05 else "Non-response is not random: do not read a missing survey as neutral.") + " A missing survey is left out of the score, not scored.")
    L.append("- Customers that left or downgraded and their usage in the last month before leaving are visible in the heatmap rows marked (churned) and (downgraded).\n")
    return "\n".join(L)


def leftout_rows(R):
    """Rows (order, reason, count) that add up to the total number of requests, one reason per request."""
    ex = R["excluded"]
    rows = [(1, "Stage Declined (decided not to build)", ex["stage Declined"]),
            (2, "Stage Sold (a customer has bought it)", ex["stage Sold"]),
            (3, "Customer churned (live stage)", ex["churned customer"]),
            (4, "Customer already has the solution (its own request is Built or Sold)", ex["already has it"]),
            ("", "Ranked", len(R["eligible"])),
            ("", "All requests", len(R["requests"]))]
    return rows


def solution_report(R, chart_dir="charts"):
    """SOLUTION_PRIORITY.md for a product and CS leadership meeting."""
    cfg = R["cfg"]["priority"]
    rows = R["rollup"]
    elig = R["eligible"]
    L = []
    L.append("# Solution request priority\n")
    L.append(f"As of {R['cfg']['as_of_date']}. Synthetic data for a fictional company (Nethbrook). Generated by `run.py`; do not edit by hand.\n")
    L.append("## Recommendation\n")
    settings, summ = R["sensitivity"]

    def robust(r):
        if r["action"] not in ("Build now", "Next"):
            return "-"
        c = summ["counts"].get(r["solution_id"], 0)
        return f"Robust: build now in all {summ['n']} settings" if c == summ["n"] else f"Depends on a choice: build now in {c} of {summ['n']} settings"
    order = [(r["action"], f"{r['solution_id']} {r['name']}", r["effort"], r["customers"], r["have_it_customers"], eur(r["revenue_eur"]), pct(r["risk_share"]), f"{r['mix']:.2f}", robust(r), r["reason"]) for r in rows]
    L.append(table(["Action", "Solution", "Effort", "Customers still waiting", "Already have it", "Revenue behind it (waiting)", "At risk", "Mix", "Robustness", "Why"], order) + "\n")
    L.append(NOT_ADDITIVE + "\n")
    build = [r["name"] for r in rows if r["action"] == "Build now"]
    sell = [r["name"] for r in rows if r["action"] == "Sell what is already built"]
    decl = [r["name"] for r in rows if r["action"] == "Decline"]
    back = [r["name"] for r in rows if r["action"] == "Backlog"]
    valid = [r["name"] for r in rows if r["action"] == "Validate with the account owner"]
    verify = [r["name"] for r in rows if r["action"] == "Verify release status"]
    L.append(f"- Build now ({len(build)}): {', '.join(build)}.")
    L.append(f"- Sell what is already built ({len(sell)}): {', '.join(sell)}.")
    L.append(f"- Verify release status ({len(verify)}): {', '.join(verify) or 'none'}.")
    nxt = [r["name"] for r in rows if r["action"] == "Next"]
    L.append(f"- Next, cleared both hurdles but over the effort budget ({len(nxt)}): {', '.join(nxt) or 'none'}.")
    L.append(f"- Backlog ({len(back)}): {', '.join(back) or 'none'}.")
    L.append(f"- Validate with the account owner ({len(valid)}): {', '.join(valid) or 'none'}.")
    L.append(f"- Decline ({len(decl)}): {', '.join(decl) or 'none'}.\n")
    L.append("Order in the table: build now, then next, then sell, then verify release status, then backlog, then validate with the account owner, then decline; within each, highest mix first. Mix is half the retention score and half the expansion score, each scaled so the best solution is 1.\n")
    rec = cfg["recommend"]
    L.append("### How build now is decided\n")
    L.append(f"Build now means three things at once. (1) The mix clears the priority hurdle of {rec['priority_hurdle_mix']:.2f} (best solution = 1). "
             f"(2) The value score clears the value hurdle of {rec['min_value_score']}. The value hurdle is a deliberate second gate, not a patch: effort divides the score, so a cheap, low-value request can score well on mix, and the gate says that value must be real as well. "
             f"(3) The solution fits in the effort budget of {rec['effort_budget']} effort points, taking solutions in order of mix and stopping at the first one that does not fit. "
             "Solutions that clear both hurdles but not the budget are \"next\". Solutions that are released or to be verified are not candidates.\n")
    near = sorted((r for r in rows if not r["built"] and not r.get("verify") and abs(r["mix"] - rec["priority_hurdle_mix"]) <= 0.05 and r["value_score"] >= rec["min_value_score"]), key=lambda r: -r["mix"])
    if near:
        L.append("Close to the priority hurdle: " + ", ".join(f"{r['name']} (mix {r['mix']:.2f})" for r in near) + ". A small change to the hurdle moves these.\n")
    L.append("### Sensitivity: what changes the build now list\n")
    names = {r["solution_id"]: r["name"] for r in rows}
    L.append("One choice changes at a time; everything else stays as in the config. Effort exponent: the score is divided by effort to this power (1 = effort, 0 = effort ignored). "
             "Mix: weight on the retention and expansion lenses. Budget: effort points.\n")
    L.append(table(["Setting", "Build now", "Next"], [(x["label"], ", ".join(names[i] for i in x["build"]) or "none", ", ".join(names[i] for i in x["next"]) or "none") for x in settings]) + "\n")
    all_in = [names[i] for i in names if summ["counts"].get(i, 0) == summ["n"]]
    some = [(names[i], summ["counts"][i]) for i in names if 0 < summ["counts"].get(i, 0) < summ["n"]]
    L.append(f"Holds in every setting ({summ['n']} of {summ['n']}): {', '.join(all_in) or 'nothing'}. "
             + ("Depends on a choice: " + "; ".join(f"{n} (build now in {c} of {summ['n']})" for n, c in sorted(some, key=lambda x: -x[1])) + ". " if some else "")
             + "Sell, verify and validate labels come from the release rule and the decline guards, so these choices do not change them.\n")
    L.append("Two modelling limits. Effort is an ordinal 1 to 5 scale used here as if it were a ratio, so effort 4 is treated as twice effort 2. "
             "\"Value to the company\" may already reflect customer size, so revenue can count twice in the expansion lens: once as ARR and once inside the value score.\n")
    L.append("## Two questions, two lists\n")
    for lens, title, note in (("retention", "Retention: which requests protect revenue that is at risk?", "ARR x risk weight (red 1.0, amber 0.4, green 0, silent decline at least 0.6) x value to customer / 5, divided by effort."),
                              ("expansion", "Expansion: which requests grow revenue that is healthy?", "ARR x healthy weight (green 1.0, amber 0.5, red 0) x sqrt(value to customer x value to the company) / 5, divided by effort.")):
        L.append(f"### {title}\n")
        L.append(note + "\n")
        rk = priority.ranked(rows, lens)[:8]
        L.append(table(["Rank", "Solution", "Score", "Customers", "Revenue behind it", "At risk", "Effort"],
                       [(i + 1, r["name"], f"{r[lens + '_score']:,.0f}", r["customers"], eur(r["revenue_eur"]), pct(r["risk_share"]), r["effort"]) for i, r in enumerate(rk)]) + "\n")
        L.append(NOT_ADDITIVE + "\n")
    L.append("### Retention evidence from customers that already left\n")
    L.append("The ranking leaves out churned customers, and \"revenue at risk\" counts current customers only. That understates demand that came from customers who have already gone. "
             "This table shows it beside the ranking. It is win-back and \"lost while waiting for this\" evidence and is not part of any score. "
             "Booked ARR is what the customer paid before it left, counted once per customer per solution.\n")
    lost_rows = sorted(rows, key=lambda r: (-r["churned_requests"], -r["lost_or_at_risk_share"]))
    lost_rows = [r for r in lost_rows if r["churned_requests"]]
    L.append(table(["Solution", "Requests from churned customers", "Still open when they left", "Churned customers", "Booked ARR of churned customers", "Share of all requests from customers lost or at risk"],
                   [(r["name"], f"{r['churned_requests']} of {r['all_requests']}", r["churned_open_requests"], r["churned_customers"], eur(r["churned_booked_eur"]), pct(r["lost_or_at_risk_share"])) for r in lost_rows]) + "\n")
    L.append("Booked ARR counts each churned customer once per solution. A customer that asked for several solutions appears in each row, so these figures do not add up across rows. \"Lost or at risk\" means the customer churned, downgraded, is red now, or carries the second opinion flag.\n")
    all_n = sum(r["all_requests"] for r in rows)
    all_lost = sum(r["lost_or_at_risk_share"] * r["all_requests"] for r in rows)
    top = max(rows, key=lambda r: r["lost_or_at_risk_share"])
    L.append(f"{top['name']} is the clearest case. {top['churned_requests']} of its {top['all_requests']} requests ({pct(top['churned_requests'] / top['all_requests'])}) came from {top['churned_customers']} customers that churned, "
             f"with {eur(top['churned_booked_eur'])} booked ARR, and {top['churned_open_requests']} of those were still Open, Qualified or Committed when the customer left. "
             f"Counting churned, downgraded and currently at-risk customers together, {pct(top['lost_or_at_risk_share'])} of its requests came from customers lost or at risk, against {pct(all_lost / all_n)} across all requests. "
             f"On the retention lens, which uses current customers only, it ranks number {1 + sum(1 for r in rows if r['retention_score'] > top['retention_score'])}. This evidence is a reason to treat it as a win-back feature as well.\n")
    L.append("Why health is not one multiplier: an at-risk customer's request can matter more, not less. The retention lens rises with risk and the expansion lens falls with it, so a red customer's request is never ranked down for being unhealthy.\n")
    L.append("## The chart\n")
    L.append(f"![Solutions by effort, value and revenue]({chart_dir}/solution_bubbles.png)\n")
    L.append("One bubble per solution, because request-level points land on whole-number grid cells and hide how many requests are behind them. Size is the revenue behind the solution, colour is the share of that revenue at risk, square means released, diamond means verify release status.\n")
    L.append(f"![Request counts per grid cell]({chart_dir}/request_grid.png)\n")
    L.append("The same problem at request level: counts per cell instead of dots.\n")
    L.append("## Where requests stand\n")
    L.append(f"![Requests by stage per solution (stacked bars)]({chart_dir}/stage_bars.png)\n")
    L.append("Stage meaning (to be confirmed): Open = logged. Qualified = scores agreed and customer confirmed. Committed = build decision taken. Built = shipped. Sold = a customer has bought it. Declined = decided not to build.\n")
    L.append("## How revenue is counted\n")
    uniq = {r["customer_id"] for r in elig}
    uniq_arr = sum(R["customers"][c]["arr_current_eur"] for c in uniq)
    summed = sum(r["revenue_eur"] for r in rows)
    L.append(f"Revenue behind a solution is the current ARR of each customer that asked for it, counted once per solution even if the customer logged the request twice. A customer that asks for several solutions appears in each. "
             f"So the column does not add up: the 'revenue behind it' figures sum to {eur(summed)}, but the {len(uniq)} customers with live requests hold {eur(uniq_arr)} ARR in total. Do not add them across solutions.\n")
    L.append("## What is left out\n")
    ex = R["excluded"]
    churned_open = [r for r in R["requests"] if R["customers"][r["customer_id"]]["status"] == "churned" and r["stage"] in ("Open", "Qualified", "Committed")]
    L.append(f"{len(elig)} of {len(R['requests'])} requests are ranked. Each of the other requests is counted once, under the first reason that applies, in the order of the table. "
             "The stage counts are the same as in the stage chart below.\n")
    L.append(table(["Order", "Reason left out", "Requests"], leftout_rows(R)) + "\n")
    L.append(f"- Of the {ex['churned customer']} requests from churned customers, {len(churned_open)} were still Open, Qualified or Committed and are worth closing in the tracker.")
    L.append(f"- A solution counts as released only if at least {cfg['min_built_requests']} requests for it are at stage Built. Sold never counts, because a signed order does not mean the solution shipped. "
             "A solution with exactly one Built request is labelled \"verify release status\". In the data, stage sits on the request, so one solution has requests in several stages.")
    L.append(f"- Never declined automatically: a solution under the decline line is labelled \"validate with the account owner\" instead if a request for it is Committed, if a requesting customer holds {eur(cfg['recommend']['decline_large_customer_arr_eur'])} or more, or if its mix is within {cfg['recommend']['decline_margin']:.2f} of the line.")
    stale = R["stale_requests"]
    if stale:
        ids = sorted({r["customer_id"] for r in stale})
        L.append(f"- {len(stale)} ranked requests come from {len(ids)} customers with no health result for {R['cfg']['as_of_month'][:7]} ({', '.join(ids)}). "
                 "They stay in the ranking, because the customer is still under contract, and are weighted as too new to score: no retention weight and half the expansion weight. "
                 "Fix the missing health rows and re-run to give them a band.")
    L.append("- A customer whose own request is Built or Sold is not still waiting. It is removed from the demand scores for that solution and shown in the \"Already have it\" column.\n")
    L.append("## Checks\n")
    by_csm = {}
    for r in R["requests"]:
        by_csm.setdefault(R["customers"][r["customer_id"]]["csm_name"], []).append(r)
    rows_csm = [(n, len(v), f"{statistics.mean(x['value_to_customer'] for x in v):.2f}", f"{statistics.mean(x['value_to_us'] for x in v):.2f}") for n, v in sorted(by_csm.items())]
    L.append("Scores entered by different people can mean different things. Average scores by the CSM who owns the customer:\n")
    L.append(table(["CSM", "Requests", "Avg value to customer", "Avg value to the company"], rows_csm) + "\n")
    L.append("Popular against valuable: the count of requests is not in the formula. Highest request count against rank on the mix:\n")
    popular = sorted(rows, key=lambda r: -r["requests"])[:4]
    mix_rank = {r["solution_id"]: i + 1 for i, r in enumerate(sorted(rows, key=lambda r: -r["mix"]))}
    L.append(table(["Solution", "Live requests", "Value score", "Rank on mix (of 15)", "Action"], [(r["name"], r["requests"], f"{r['value_score']:.1f}", mix_rank[r["solution_id"]], r["action"]) for r in popular]) + "\n")
    return "\n".join(L)
