"""Text reports. Plain markdown, deterministic. Every number comes from the analysis results passed in."""

NOTE = ("All data is synthetic. The billing gaps, CRM edits, baseline lag and finance faults were generated or simulated by the same build "
        "that handles them. Nothing here is a real-world result.")


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def f1(x):
    return "n/a" if x is None else f"{x:.1f}"


def f2(x):
    return "n/a" if x is None else f"{x:.2f}"


def dt(t):
    return "none" if t is None else t.strftime("%Y-%m-%d %H:%M")


def readiness_md(scope, rd, cfg, cmp, pf):
    reason_rows = [(r, n, cfg["gate"]["owner_roles"][r]) for r, n in rd["by_reason"].items()]
    mode = cfg["gate"]["deal_amount_check"]["mode"]
    tol = cfg["gate"]["deal_amount_check"]["tolerance_pct"]
    small = f"{cmp['deals']} deals is a small sample"
    return "\n".join([
        "# Readiness at close", "", NOTE, "",
        "## Scope", "",
        table(["Count", "Deals"], [("Closed-won deals in the shared data", scope["won_all"]), ("Closed before the window", scope["before_window"]),
                                   ("Closed in the window (all of them enter the pipeline)", scope["won_in_window"]),
                                   ("Of those, with an accepted quote", scope["with_accepted_quote"]),
                                   ("Of those, with no quote at all", scope["no_quote_at_all"]),
                                   ("Of those, with a quote that is not accepted", scope["quote_not_accepted"])]),
        "", "A deal with no accepted quote fails the gate with the reason `no_accepted_quote` (owner role: sales_ops). It cannot be invoiced from this data and the simulation has no "
            "correction for it, so its fix row stays open. It is counted in every figure below.", "",
        "## Ready at close and the fix queue", "",
        table(["Measure", "Count"], [("Deals in the window", rd["deals"]), ("Ready at close", f"{rd['ready_at_close']} ({rd['ready_share_pct']:.1f} percent of the window deals)"),
                                     ("In the fix queue at close", rd["fix_deals"]), ("Of those, no accepted quote", rd["no_quote_deals"]),
                                     ("Of those, with an accepted quote and a fixable gap", rd["quoted_fix"]),
                                     ("Fix-queue rows (one per failed check)", rd["rows"]), ("Of those, on deals with an accepted quote", rd["quoted_rows"])]),
        "", f"Of the {rd['quoted_deals']} deals with an accepted quote, {rd['quoted_ready']} are ready at close and {rd['quoted_fix']} wait for a fix ({rd['quoted_deals']} deals is a small sample).", "",
        "Deals by number of failed checks at close: " + ", ".join(f"{k} check(s): {v}" for k, v in rd["reasons_per_deal"].items()) + ".", "",
        "## Fix-queue rows by reason", "", table(["Reason", "Rows", "Owner role"], reason_rows), "",
        "## Rows by owner role", "", table(["Owner role", "Rows"], list(rd["by_owner"].items())), "",
        "## Time in the fix queue (simulated)", "",
        "Fix delays are drawn from the ranges in `config.yaml` (assumption: calendar hours, every fix works). They are not measured. "
        "Rows with no correction (no accepted quote) are not in this table.", "",
        table(["Measure", "n", "Median h", "p90 h", "Max h"],
              [("One fix-queue row", rd["row_wait_h"]["n"], f1(rd["row_wait_h"]["median"]), f1(rd["row_wait_h"]["p90"]), f1(rd["row_wait_h"]["max"])),
               ("A deal, close to ready", rd["deal_wait_h"]["n"], f1(rd["deal_wait_h"]["median"]), f1(rd["deal_wait_h"]["p90"]), f1(rd["deal_wait_h"]["max"]))]),
        "", "The full list is in `fix_queue.csv`.", "",
        "## Deal amount against the quote", "",
        "The deal amount in the shared data is an annual recurring value after discount. The quote total adds the term and the one-time lines. "
        "The data design ties the quote's annual recurring value to the deal amount, not the quote total (`data/README.md`: the amount of a deal is annual recurring, "
        "one-time fees are on quotes only). A quote total is therefore expected to differ from the deal amount whenever the term is not 12 months or the quote has a one-time line. "
        "Counts below are on the raw shared data, " + small + ".", "",
        table(["Comparison", "More than 1 EUR apart", "More than 10 percent apart"],
              [("Deal amount against quote total", cmp["total_gt_abs"], cmp["total_gt_pct"]),
               ("Deal amount against quote annual recurring value", cmp["annual_gt_abs"], cmp["annual_gt_pct"])]),
        "", f"Of the {cmp['deals']} deals, {cmp['term_not_12']} have a term other than 12 months and {cmp['with_one_time']} have a one-time line. "
            f"The largest gap against the quote total is {cmp['worst_total'][0]:.2f} EUR on {cmp['worst_total'][1]} (deal amount {cmp['worst_total'][2]}, quote total {cmp['worst_total'][3]}, term {cmp['worst_total'][4]} months). "
            f"The annual recurring comparison above the check tolerance of {tol} percent: {cmp['annual_gt_tol']}.", "",
        f"The check in the gate compares the deal amount with the quote's annual recurring value rebuilt from the lines, with a tolerance of {tol} percent. "
        f"Its mode is `{mode}`: " + ("a difference is reported and nothing is blocked" if mode == "warn" else "a difference sends the deal to the fix queue") +
        ". Whether it should block is an open decision. The shared data does not make the quote and the deal amount equal by construction, only close, "
        "so a warning here is not a finding about the business.", "",
        "## Invoice periods", "",
        f"The builder makes every invoice of a deal at close: {pf['invoices']} invoices in finance at the end of the default run, {pf['scheduled']} of them dated in the future (status scheduled), "
        f"and up to {pf['most_per_deal']} for one deal. Real systems usually create each invoice at the start of its period or keep a schedule object.", "",
        "Shortest billed periods in the data:", "",
        table(["Days", "Net EUR", "Deal", "Period", "Of"], [(d, n, dl, pn, pc) for d, n, dl, pn, pc in pf["shortest"]]), "",
        ("A stub period can be as short as one day. Worked example: " + f"{pf['example']['deal']} is billed {pf['example']['freq']}. If its service started on {pf['example']['start']}, "
         f"the first invoice would cover {pf['example']['days']} day and be EUR {pf['example']['net']}, one of {pf['example']['periods']} invoices. "
         "There is no minimum-period rule: whether a stub below some length should be merged into the next period is an open decision." if pf["example"] else ""), "",
        f"Deals with a deal-amount warning at ready: {rd['warned_deals']}" + (": " + "; ".join(f"{d}: {detail}" for d, _, detail in rd["warnings"]) if rd["warnings"] else "") + ".", ""])


def lag_md(lag, cfg):
    b = cfg["generator"]["baseline"]
    small = cfg["report"]["small_sample_deals"]
    g, rd, al = lag["groups"], lag["ready"], lag["aligned"]
    names = {"ready": "Ready at close", "waited": "Waited in the fix queue", "all": "All deals with an accepted quote"}
    rows = []
    for k in ("ready", "waited", "all"):
        x = g[k]
        rows.append((names[k] + (" (small sample)" if x["small"] else ""), x["deals"], f"{f2(x['primary']['median'])} / {f2(x['primary']['p90'])}",
                     f"{f2(x['nofault']['median'])} / {f2(x['nofault']['p90'])}", f"{f2(x['pooled']['median'])} / {f2(x['pooled']['p90'])}", x["not_issued"]))
    fa = cfg["gate"]["fix_delay_hours"]
    return "\n".join([
        "# Lag: closed-won to invoice issued", "", NOTE, "",
        "## What this report can and cannot show", "",
        "It cannot show that the pipeline is faster than a manual process, and it says nothing about time saved. Both sides are simulated, and almost every figure below is set by a typed-in assumption.", "",
        f"- Ready at close: the lag is zero by construction. {al['on_tick']} of {al['deals']} close times fall exactly on the {cfg['sim']['tick_minutes']}-minute tick, because the generator draws the minutes from 0, 15, 30 and 45. "
        f"The simulation runs the gate and the sender on every tick from midnight and takes no processing time. So a deal ready at close is gated and sent in the tick of its close. "
        f"{rd['zero']} of {g['ready']['deals']} such deals have a lag of exactly 0 in the one-seed default run, and {rd['nofault_zero']} of {rd['nofault_ready']} with no faults. An earlier version of this report said the lag was bounded by waiting for the next tick. That was wrong: the wait is zero.",
        f"- Waited in the fix queue: the lag is the fix delay. Each fix row draws its delay from the ranges in `config.yaml` (hours: finance ops {fa['finance_ops'][0]} to {fa['finance_ops'][1]}, "
        f"sales ops {fa['sales_ops'][0]} to {fa['sales_ops'][1]}, account manager {fa['account_manager'][0]} to {fa['account_manager'][1]}), and the deal waits for its last row. "
        "The median and the 90th percentile of this group repeat those ranges. They are not findings.",
        f"- The baseline is generated on its own: a log-normal lag with median {b['median_days']} days and sigma {b['sigma']}, floor {b['min_days']} day, and {int(b['tail_share'] * 100)}% of deals delayed a further "
        f"{b['tail_extra_days'][0]} to {b['tail_extra_days'][1]} days, drawn per deal without looking at readiness. Any difference between the baseline of two groups is chance. "
        "It is therefore shown for all deals with an accepted quote only, and no group is compared with it.",
        "- What the numbers can show is the effect of the injected faults on deals that are ready at close, the one lag that config does not fix. See below.", "",
        "## Pipeline lag in days, median / 90th percentile (nearest rank)", "",
        f"Lag is the time from the close time to the moment finance stamped invoice 1. A group of fewer than {small} deals is marked small sample: all three groups are. "
        f"The pooled column repeats the default-fault simulation over seeds 1 to {lag['pooled_seeds']}. Deals with no accepted quote are never invoiced and are not in this table.", "",
        table(["Group", "Deals", "Default faults, one seed", "No faults", f"Default faults, {lag['pooled_seeds']} seeds pooled", "Not issued by the end"], rows), "",
        "Deals not issued by the end are the deals whose invoices finance rejected. They sit in the dead-letter queue waiting for a person.", "",
        "## What faults do to deals that are ready at close", "",
        f"In the one-seed default run, {len(rd['delayed'])} of {g['ready']['deals']} ready deals were invoiced later than their close tick because a fault was active"
        + (f" (delays in minutes: {', '.join(str(x) for x in rd['delayed'])})" if rd["delayed"] else "") + f", and {rd['not_issued']} was not issued (a finance rejection). "
        f"Over {lag['pooled_seeds'] + 1} runs (the default seed and seeds 1 to {lag['pooled_seeds']}), {rd['pairs_delayed']} of {rd['pairs']} ready-deal runs were delayed and {rd['pairs_not_issued']} not issued. "
        "This depends on the fault rates and windows in `config.yaml`, which are assumptions.", "",
        "## The assumed manual baseline, all deals with an accepted quote", "",
        table(["Deals", "Median / 90th percentile, days", "Origin"], [(g["all"]["deals"] if not g["all"]["small"] else f"{g['all']['deals']} (small sample)",
                                                                     f"{f2(g['all']['baseline']['median'])} / {f2(g['all']['baseline']['p90'])}", "assumption in `config.yaml`, not measured")]),
        "", "It is shown so that the assumption is visible. It is not set beside the pipeline figures above.", ""])


def detection_md(cfg, det_outage, det_worker, alerts_all, spread_o=None, spread_w=None, spread_m=None):
    m = cfg["monitor"]
    thr = [("Queue age", f"{m['queue_age_minutes']} minutes or more"),
           ("Error rate", f"{int(m['error_rate'] * 100)}% or more of calls in {m['error_window_minutes']} minutes, with at least {m['error_min_calls']} calls"),
           ("Reconciliation gap", f"{m['recon_gap_count']} or more missing invoice(s) at the last daily run (grace {cfg['reconciliation']['grace_hours']} hours, run at {cfg['reconciliation']['run_hour']:02d}:00)")]

    def block(title, d, extra=""):
        rows = [("Window", f"{dt(d['window'][0])} to {dt(d['window'][1])}"), ("Invoices that became ready inside the window", f"{d['affected_invoices']} (from {d['affected_deals']} deal(s))"),
                ("First of them ready at", dt(d["first_ready"])),
                ("Hours from the window start to the first affected invoice (no traffic before it, so nothing to detect)", f1(d["first_ready_after_start_h"])),
                ("Queue age first alert", dt(d["alerts"]["queue_age"])), ("Error rate first alert", dt(d["alerts"]["error_rate"])),
                ("Reconciliation gap first alert", dt(d["alerts"]["recon_gap"])),
                ("First monitor alert, hours after the window start", f1(d["monitor_from_start_h"])),
                ("First monitor alert, hours after the first affected invoice was ready", f1(d["monitor_from_ready_h"])),
                ("First reconciliation finding at", dt(d["recon_first"])),
                ("First reconciliation finding, hours after the window start", f1(d["recon_from_start_h"])),
                ("First reconciliation finding, hours after the first affected invoice was ready", f1(d["recon_from_ready_h"])),
                ("Reconciliation read attempts that failed (it retries every tick until a read works)", d["recon_read_failures"])]
        return [f"## {title}", "", table(["Measure", "Value"], rows), "", extra, ""]

    def spread_block(title, sp):
        if not sp:
            return []
        def rng(c, unit=""):
            return "none" if c["n"] == 0 else f"{f1(c['min'])} to {f1(c['max'])}, median {f1(c['median'])} (n {c['n']})"
        rows = [("Runs with at least one invoice ready inside the window", f"{sp['with_traffic']} of {sp['runs']}"),
                ("Invoices ready inside the window", "none" if sp["affected"]["n"] == 0 else f"{sp['affected']['min']:.0f} to {sp['affected']['max']:.0f}, median {sp['affected']['median']:.0f}"),
                ("Hours from window start to the first affected invoice", rng(sp["first_ready_after_start_h"])),
                ("First monitor alert, hours after the window start", rng(sp["monitor_from_start_h"])),
                ("First monitor alert, hours after the first affected invoice", rng(sp["monitor_from_ready_h"])),
                ("First reconciliation finding, hours after the window start", rng(sp["recon_from_start_h"])),
                ("First reconciliation finding, hours after the first affected invoice", rng(sp["recon_from_ready_h"]))]
        return [f"### {title}", "", table(["Measure", "Over the runs"], rows), ""]

    out = ["# Detection time", "", NOTE, "",
           "Detection times depend on the thresholds below and on the simulated clock. Each scenario is a single injected event. The first table of each scenario is one run at one seed. "
           "The spread tables repeat the same event over the default seed and seeds 1 to " + str(cfg["report_seeds"]) + ", where the only thing that changes is which deals are ready inside the window "
           "(fix delays and random faults). They are small samples and not claims about a real system.", "",
           "Two clocks are given. From the window start is how long the problem existed before anything fired. From the first affected invoice is how long after the first invoice that the problem touched. "
           "They differ because a monitor fed by traffic cannot see a fault before traffic arrives: with no invoice ready, the queue is empty and no call is made, so queue age and error rate stay quiet.", "",
           "## Thresholds used", "", table(["Signal", "Fires when"], thr), ""]
    out += block("Finance outage", det_outage,
                 "Reconciliation reads finance through the same API, so during the outage its read fails and it retries every tick. "
                 "It sees the gap only after finance is back, which is why the monitor signals on queue age and error rate come first. "
                 "A half hour from the first affected invoice is also hours from the start of the outage, because nothing was sent in between.")
    out += spread_block("Finance outage, same window, over the default seed and seeds 1 to " + str(cfg["report_seeds"]), spread_o)
    out += ["The seeds change the random faults and the fix delays. They do not change which deal is ready inside this window, so the spread above is empty: "
            "it is one event repeated, not independent evidence.", ""]
    out += spread_block("Finance outage, the same 36-hour window moved in steps of 14 days (20 windows, default seed)", spread_m)
    out += ["Moving the window changes which deals are ready inside it. A window with no invoice ready inside it has no traffic and so nothing can fire: those runs are the blind spot, "
            "counted in the first row. They are small samples.", ""]
    out += block("Sender worker stopped, finance healthy", det_worker,
                 "Nothing is attempted, so the error rate has no calls to measure and stays quiet. Queue age and the reconciliation gap fire.")
    out += spread_block("Sender worker stopped, spread over runs", spread_w)
    rows = [(s, a[0], a[1]) for s, a in alerts_all.items()]
    out += ["## Alert-hours over the whole default run", "",
            "Hourly evaluations at which a signal was on. Inside means inside the injected outage or slow window, or within 3 days after it. Outside means everywhere else, where only the default random fault rates act. "
            "A count of 0 outside says the thresholds did not fire on those rates in this run. It does not show they would stay quiet on real traffic.", "",
            table(["Signal", "Inside fault windows", "Outside"], rows), "", "![Queue age through the outage](charts/detection_outage.png)", ""]
    return "\n".join(out)


def chaos_md(matrix, cfg):
    def rows_for(m):
        rows = []
        for a in m:
            s = a["stats"]
            rows.append((a["profile"], a["runs"], f"{a['held']} of {a['runs']}", a["violations"], f"{a['created_min']} to {a['created_max']}",
                         s["timeout_not_created"], s["lost_response"], a["found_by_key"], s["duplicate_delivered"], a["sender_dups"], a["delivery_extras"], a["recon_dups"],
                         s["rejected"], s["unavailable"], s["slow_calls"], a["dead_lettered"]))
        return rows
    heads = ["Fault", "Runs", "Invariants held", "Violations", "Invoices created (min to max)", "Timeouts, not created", "Lost responses", "Recovered by key lookup",
             "Duplicate deliveries", "Extra invoices the sender caused", "Extra invoices from duplicate delivery", "Extra invoices reconciliation reported",
             "Rejected", "Calls refused (outage)", "Calls in slow period", "Times an item was dead-lettered"]
    out = ["# Chaos runs", "", NOTE, "",
           f"The whole pipeline under each fault alone and under all six together, at the stress rates in `config.yaml`, with seeds {cfg['chaos']['seeds']}, "
           "twice: once against a finance stand-in that honors idempotency keys and once against one that ignores them.", ""]
    for key, title, text in (
            ("honors", "Finance honors idempotency keys",
             "Invariants: every deal is in one named place; every invoiced deal has each key once in finance; no key appears twice; for invoiced deals finance equals "
             "the schedule built from the quote; no item sits pending after it used its attempts (it must be dead-lettered); reconciliation reports only missing invoices "
             "that sit in a named queue. Part of what holds here is the stand-in's own key handling, not the sender."),
            ("ignores", "Finance ignores idempotency keys",
             "Invariants: the sender created no key twice (so a lost response never makes a duplicate); every extra invoice came from a duplicate delivery, which no sender can "
             "prevent; the extras are exactly what reconciliation reports as duplicates; finance equals the schedule built from the quote on the first invoice per key; "
             "no item sits pending after it used its attempts; reconciliation reports only duplicates and missing invoices that sit in a named queue.")):
        m = matrix[key]
        st = {k: sum(a["states"][k] for a in m) for k in ("invoiced", "fix_queue", "send_queue", "dead_letter")}
        out += [f"## {title}", "", text, "", table(heads, rows_for(m)), "",
                "Final deal states summed over all runs: " + ", ".join(f"{k} {v}" for k, v in st.items()) + ".", ""]
    out += ["Dead-letter deals are the ones finance rejected. They wait for a person and are not redriven. Every fault in a row fired at least once in every run of that row.", "",
            "Mutation tests keep the suite honest (`tests/test_chaos.py`): with the sender's lookup after an ambiguous result removed, the suite fails when finance ignores keys "
            "and still passes when it honors them, because the stand-in then hides the missing lookup. With retries made unlimited so that nothing is dead-lettered, "
            "the suite fails under both.", ""]
    return "\n".join(out)


def runbook_md(cfg):
    m = cfg["monitor"]
    return "\n".join([
        "# Runbook: the invoice sync has stopped", "",
        "Three signals, in the order they usually fire. Thresholds come from `config.yaml`.", "",
        f"## 1. Queue age at or above {m['queue_age_minutes']} minutes", "",
        "Meaning: an invoice that passed the readiness gate is not in finance yet.", "",
        "Check first:", "1. Is the sender worker running? If it is stopped, start it. Nothing else is wrong until it has run once.",
        "2. Is finance reachable? Look at the last calls in the sender log. Refused calls mean an outage on the finance side.",
        "3. Is one item old and the rest fine? Open that item. A rejection reason means a person must fix the payload in finance; it is not redriven.", "",
        f"## 2. Error rate at or above {int(m['error_rate'] * 100)}% over {m['error_window_minutes']} minutes (at least {m['error_min_calls']} calls)", "",
        "Meaning: finance is failing or too slow.", "",
        "Check first:", "1. Refused calls: outage. Wait for finance. Retries back off and the daily redrive picks up what ran out of attempts.",
        "2. Timeouts only: slow period. Do not resend by hand. A timed-out call may have created the invoice; the sender looks it up by key before it sends again.",
        "3. Quiet error rate with a high queue age: nothing is being attempted. Go to signal 1, check 1.", "",
        f"## 3. Reconciliation gap of {m['recon_gap_count']} or more", "",
        "Meaning: finance and the CRM disagree at the last daily run. This is the check that finds a silent failure.", "",
        "Check first:", "1. Read the finding kind. Missing in a queue: see signals 1 and 2. Missing in no queue: the invoice was deleted or never queued; check the deal's gate result and the send queue.",
        "2. Duplicate: confirm whether finance honors idempotency keys. If it does not, this is the only defense.",
        "3. Amount mismatch or wrong customer: someone edited the invoice in finance. Compare with the deal's quote. Do not overwrite; raise a credit note by hand (not built).",
        "4. Invoice without a deal: created by hand, or for a deal that is not closed won. Ask Finance ops.", "",
        "## Always", "",
        f"- Rejected items and fix-queue rows have an owner role. The runbook does not clear them.",
        "- Never create an invoice by hand for a deal that has a queue item. It will show as an orphan or a duplicate.", ""])


def summary_md(s):
    return "\n".join(["# Headline numbers", "", NOTE, "", "Generated by `run.py`. The README quotes these.", "",
                      "The gate and reconciliation counts (caught, missed, false alarms) are a check of the code against the generator that wrote the test data, because each reason code maps one to one to a generated gap. They are not accuracy figures.", ""] + [f"- {k}: {v}" for k, v in s.items()] + [""])
