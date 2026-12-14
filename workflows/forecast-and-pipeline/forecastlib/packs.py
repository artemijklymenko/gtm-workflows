"""Markdown writers for the three packs: the worked example, the failure example and the current-quarter call.

Every number comes from the dicts that `reviewpack.build_review` and `what_happened` return.
"""
from . import charts
from .forecast import MAIN_METHODS
from .reports import LABEL, THRESHOLD_NOTE, eur, p0, p1, qname, table

DEF_DUE = "Due this quarter: an open deal whose expected close date falls inside the quarter, overdue deals included."
DEF_COVERAGE = "Coverage: open pipeline due this quarter, any category, divided by remaining quota (quarterly quota minus closed won so far)."


def _deals(n):
    """'1 deal', '3 deals'."""
    return f"{n} deal" + ("" if n == 1 else "s")


def _coverage_text(coverage, remaining, quota, min_share):
    """Coverage as '3.6x', or why it is not meaningful. Remaining quota under `min_share` of quota makes the ratio meaningless."""
    if remaining <= 0:
        return "quota met"
    if remaining < min_share * quota:
        return f"not meaningful (under {min_share * 100:.0f}% of quota left)"
    return f"{coverage:.1f}x"


def _qlabel(q):
    return f"Q{q[1]} {q[0]}"


def _deal_level_note(top):
    """One sentence saying which of the listed deals carry a deal-level flag, so the figures that follow are not read as describing all of them."""
    n = sum(1 for d in top if d["reasons"])
    if n == len(top):
        return ""
    if n == 0:
        return (f"None of the {_deals(len(top))} above carries a deal-level flag. Each is listed because of the owner's record, which sits on every deal of that owner "
                "(last column), so the deal-level figures in the next paragraph do not describe these deals.")
    return (f"{n} of the {len(top)} deals above {'carries' if n == 1 else 'carry'} a deal-level flag; the rest are listed because of the owner's record only. "
            "The deal-level figures in the next paragraph describe the flagged group.")


def _gap_note(R):
    """Names any weekly snapshot missing from the input. Empty when none is missing."""
    if not R.get("missing_weeks"):
        return ""
    return (" No weekly snapshot exists for " + ", ".join(d.isoformat() for d in R["missing_weeks"])
            + " in the input. A quarter with no forecast at this horizon is left out of the comparison.")


def _first_screen(R, rv, warning_text, chart_name=None, charts_dir=None, current=False):
    """The call, the challenge figure, the disclosed bias, the actions and the Commit deals to inspect. Returns lines."""
    cfg = R["cfg"]
    raw, chal = rv["forecasts"]["raw_commit"], rv["forecasts"]["team_all"]
    quota = R["quota"]
    ctx = rv["context"]
    band = tuple(sorted((raw["expected"], chal["expected"])))
    top = rv["inspect"][:cfg["review"]["deals_to_inspect"]]
    overdue = [d for d in rv["inspect"] if d["overdue_days"]]
    L = [f"**Call (raw rep Commit): {eur(raw['expected'])}.** {eur(raw['won_to_date'])} is closed won ({p0(raw['won_to_date'] / quota)} of the {eur(quota)} quarterly quota) "
         f"plus {eur(raw['open_weighted'])} of open Commit deals due this quarter.", "",
         f"**Challenge figure (team weights on Commit + Best Case + Pipeline): {eur(chal['expected'])}.** {eur(chal['won_to_date'])} closed won plus "
         f"{eur(chal['open_weighted'])} weighted from {sum(c['deals'] for c in chal['by_category'].values() if c['weighted'] > 0)} open deals due this quarter.", "",
         (f"On {ctx['n']} finished quarters{' (three in the full backtest)' if ctx['n'] != 3 else ''} no method can be said to beat another" if ctx["n"] else "With no finished quarter no method can be compared")
         + ", so the reps' number stays the call and the weighted figure is there to challenge it. " + ctx["sentence"] + _gap_note(R), "",
         "**Disclosed bias.** " + rv["bias_note"]["sentence"] + " "
         + (f"A team-level pull-in term would add {eur(rv['pull_in_term'])} to the challenge figure this week. It rests on {rv['pull_in_basis']['deals']} pull-in deals from "
            f"{len(rv['pull_in_basis']['quarters'])} finished quarters (December only for 2025-Q4), and the {rv['pull_in_basis']['top_n']} largest carry {p0(rv['pull_in_basis']['top_share'])} of their euros, "
            "so it is shown as a note and not added." if rv["pull_in_basis"]["deals"] else ""), "",
         f"**Scenario band:** {eur(band[0])} to {eur(band[1])}, the two figures above. It is a band between two scenarios, not a probability. "
         f"A real range needs about eight finished quarters and there are {ctx['n']}.", ""]
    if ctx["n"]:
        L += [f"Signed error at {ctx['weeks']} weeks to go in each finished quarter (forecast minus final bookings, as a share of final bookings; negative means too low):", "",
              table(["Quarter"] + [LABEL[m].split(" (")[0] for m in MAIN_METHODS],
                    [[qname(q)] + [p1(ctx["by_method"][m]["errors"][q]) if q in ctx["by_method"][m]["errors"] else "no snapshot" for m in MAIN_METHODS] for q in ctx["quarters"]]
                    + [["Mean"] + [p1(ctx["by_method"][m]["mean"]) if ctx["by_method"][m]["mean"] is not None else "n/a" for m in MAIN_METHODS]]), ""]
    if chart_name:
        L += [f"![Call and challenge figure](charts/{chart_name})", ""]
    gap = abs(raw["expected"] - chal["expected"])
    L += ["### What to do this week", "",
          f"1. Take the {_deals(len(top))} below to the pipeline review, in this order. They carry {eur(sum(d['amount'] for d in rv['inspect']))} of Commit between them "
          f"({len(rv['inspect'])} Commit deals are flagged in all). For each one: is the date real, who is the next step with, does Commit still hold? Write back confirmed, date moved with a reason, category lowered, or closed out.",
          (f"2. {len(overdue)} of the flagged Commit deals {'is' if len(overdue) == 1 else 'are'} already past the expected close date. Settle those first: move the date or close them out." if overdue
           else "2. None of the flagged Commit deals is past its expected close date."),
          f"3. Ask the reps what sits in the {eur(gap)} between the call and the challenge figure. Deals the reps would drop from Commit are the ones to challenge.",
          "4. Do not treat the flags as a slip alarm. They rank loss risk within Commit and do not separate deals that will slip from deals that will not.", "",
          "## Commit deals to inspect (flagged, ranked by weighted euros)", "",
          f"Weighted EUR = amount times the team's Commit weight at {rv['weeks']} weeks to go (the ranking value). {DEF_DUE}", ""]
    if top:
        L += [table(["Deal", "Owner", "Stage", "Amount", "Weighted EUR (ranking value)", "Expected close", "Deal-level flags", "Owner record: Commit closed in a finished quarter"],
                    [[d["deal_id"], d["owner"], d["stage"], eur(d["amount"]), eur(d["weighted"]),
                      f"{d['expected_close']}" + (f", overdue by {d['overdue_days']} days" if d["overdue_days"] else ""),
                      "; ".join(d["reasons"]) or "none", d["owner_record"] + (" (flagged)" if d["owner_flag"] else "")] for d in top]), ""]
    else:
        L += ["No Commit deal carries a flag this week.", ""]
    note = _deal_level_note(top) if top else ""
    L += ([note, ""] if note else []) + [warning_text, ""]
    return L


def _appendix(R, rv, current=False):
    """Appendix: reps, stalled deals, what changed, definitions. Returns lines."""
    cfg, data = R["cfg"], R["data"]
    f, prev = rv["forecasts"]["team_all"], rv["previous"]["team_all"]
    small = cfg["small_sample_deals"]
    cov = rv["coverage"]
    cell = lambda w, n: f"{w} of {n}" + (" (small sample)" if n < small else "")
    L = ["## Appendix A: reps", "",
         f"{DEF_COVERAGE} Team coverage: " + _coverage_text(cov["coverage"], cov["remaining_quota"], cov["quota"], cfg["coverage"]["min_remaining_share"]) + ". "
         "Records are counts of deals; a record under " + str(small) + " deals is marked small sample and carries no pattern. Full records are in `REP_RECORDS.md`.", "",
         table(["Rep", "Won this quarter", "Attainment", "Due this quarter (EUR)", "Commit due this quarter (EUR)", "Coverage (due this quarter / remaining quota)",
                "Flagged Commit deals", "Commit closed in a finished quarter", "Wins never in Commit", "Pushes in deal-weeks"],
               [[r["name"], eur(r["won"]), p0(r["attainment"]), eur(r["due_eur"]), eur(r["commit_due_eur"]),
                 _coverage_text(r["coverage"], r["quota"] - r["won"], r["quota"], cfg["coverage"]["min_remaining_share"]), f"{r['n_commit_flagged']} of {r['n_commit_due']}",
                 cell(r["commit_record"]["won"], r["commit_record"]["deals"]),
                 cell(r["never_in_commit"]["never"], r["never_in_commit"]["wins"]), f"{r['push']['pushes']} in {r['push']['deal_weeks']}"] for r in rv["reps"]]), "",
         "Patterns, each with its counts, to raise in a one-to-one (as of this date):", ""] + [f"- {n}" for n in rv["rep_notes"]] + [
         "",
         "## Appendix B: stalled deals worth closing out", "",
         f"{rv['closeout_total_stalled']} of {rv['open_total']} open deals are stalled (more than {cfg['stalled']['multiplier']} times the typical days in their stage). "
         f"Listed: stalled and in stage {cfg['stalled']['closeout_days']} days or more, or {cfg['stalled']['closeout_overdue_days']} days or more past the expected close date. "
         f"{len(rv['closeout'])} deals meet that test, holding {eur(sum(d['amount'] for d in rv['closeout']))}. Closing them out cleans the pipeline that coverage is measured on; it does not change the call much.", "",
         table(["Deal", "Owner", "Stage", "Days in stage (the data has no activity dates)", "Typical days in stage", "Category", "Amount", "Expected close"],
               [[d["deal_id"], d["owner"], d["stage"], f"{d['days_in_stage']:.0f}", f"{d['typical_days']:.0f}", d["category"], eur(d["amount"]),
                 f"{d['expected_close']}" + (f", overdue by {d['overdue_days']} days" if d["overdue_days"] else "")] for d in rv["closeout"][:cfg["review"]["stalled_closeout_list"]]]), "",
         f"## Appendix C: what changed since {rv['prev_date']}", "",
         table(["", f"{rv['prev_date']}", f"{rv['as_of']}", "Change"],
               [["Closed won this quarter", eur(prev["won_to_date"]), eur(f["won_to_date"]), eur(f["won_to_date"] - prev["won_to_date"])],
                ["Challenge figure", eur(prev["expected"]), eur(f["expected"]), eur(f["expected"] - prev["expected"])],
                ["Open deals due this quarter", len(R["due_prev_by_date"][rv["prev_date"]]), len(rv["due"]), len(rv["due"]) - len(R["due_prev_by_date"][rv["prev_date"]])]]), "",
         f"- Won: {_deals(len(rv['won_week']))}, {eur(sum(d['amount'] for d in rv['won_week']))}.",
         f"- Lost: {_deals(len(rv['lost_week']))}, {eur(sum(d['amount_then'] for d in rv['lost_week']))}; "
         f"{sum(1 for d in rv['lost_week'] if d['was_due_this_quarter'])} of them {'was' if sum(1 for d in rv['lost_week'] if d['was_due_this_quarter']) == 1 else 'were'} due this quarter ({eur(sum(d['amount_then'] for d in rv['lost_week'] if d['was_due_this_quarter']))}) "
         f"and {sum(1 for d in rv['lost_week'] if not d['was_due_this_quarter'])} were dated in another quarter.",
         f"- Pushed: {_deals(len(rv['pushed_week']))}, {eur(sum(data.snapshots[rv['as_of']][p['deal_id']]['amount'] for p in rv['pushed_week']))}; "
         f"{sum(p['left_quarter'] for p in rv['pushed_week'])} of them moved out of the quarter.",
         f"- Entered the due-this-quarter set: {_deals(len(rv['entered']))}, {eur(sum(d['amount'] for d in rv['entered']))}. Newly flagged: {_deals(len(rv['newly_flagged']))}.",
         ("- The two columns span 8 days: the earlier figure is the 00:00 snapshot of the Monday a week ago and the later one is the end of the day." if current else
          "- Both columns are 00:00 Monday snapshots, one week apart."), "",
         "## Appendix D: definitions and notes on the number", "",
         f"- {DEF_DUE}", f"- {DEF_COVERAGE}",
         f"- Weights are learned from {', '.join(qname(q) for q in rv['weights']['quarters'])} (2025-Q4 is observed for December only): deals that closed won in the quarter they were in the category: "
         + ", ".join(f"{c} {v['wins']} of {v['n']} ({p0(v['wins'] / v['n'])})" for c, v in rv["weights"]["team"]["all"].items()) + ".",
         f"- {rv['stale']} open deals have an expected close date before the quarter began and are left out. "
         f"{sum(1 for d in rv['due'] if d['overdue'])} deals due this quarter have an expected date that is already past and are counted.",
         "- " + THRESHOLD_NOTE,
         "- Backtest, definitions and data checks are in `BACKTEST.md`.", ""]
    return L


def _deal_level_example(rv, wh):
    """Lines that say plainly whether the example date has a Commit deal with a deal-level flag, and if not show the nearest earlier Monday that has one."""
    shown = [d for d in wh["inspect"] if d["reasons"]]
    if not wh["inspect"] or len(shown) == len(wh["inspect"]):
        return []
    n_all = len(wh["inspect"])
    owners = sorted({d["owner"] for d in wh["inspect"]})
    out = ["### Deal-level flags on this date", "",
           f"None of the {n_all} flagged Commit deals on {rv['as_of']} carries a deal-level flag. All are listed because of the owner's record ({', '.join(owners)}). "
           "The example date has not been changed to get a better table." if not shown else
           f"{len(shown)} of the {n_all} flagged Commit deals on {rv['as_of']} carry a deal-level flag; the others are listed because of the owner's record only.", ""]
    ex = wh.get("deal_level")
    if ex and ex["date"] == rv["as_of"]:
        return out
    if not ex:
        out += [f"No Commit deal due this quarter carried a deal-level flag on any Monday from the start of the quarter to {rv['as_of']}.", ""]
        return out
    out += [f"For comparison, {ex['date']} ({ex['weeks']} weeks to quarter end) is the nearest earlier Monday of the same quarter on which a Commit deal due that quarter carried a deal-level flag. "
            f"It is a different date, shown only so that a deal-level flag and its outcome can be seen; it is not the pack above. "
            f"{_deals(len(ex['rows']))} on that Monday:", "",
            table(["Deal", "Owner", "Amount", "Expected close on that Monday", "Deal-level flags", "Outcome"],
                  [[d["deal_id"], d["owner"], eur(d["amount"]), str(d["expected_close"]), "; ".join(d["reasons"]), d["outcome"]] for d in ex["rows"]]), "",
            f"Of the {_deals(len(ex['rows']))} with a deal-level flag on {ex['date']}, {ex['won']} closed won in the quarter. "
            + ("That is one deal, so it shows what a deal-level flag looks like and proves nothing about flags in general." if len(ex["rows"]) == 1
               else "That is a handful of deals and proves nothing about flags in general."), ""]
    return out


def example_pack(R, rv, wh, charts_dir):
    """Worked example: a past Monday, produced as it would have been that day, then a separate hindsight section."""
    cfg = R["cfg"]
    cfg = R["cfg"]
    from .reports import warning_sentence
    raw, chal = rv["forecasts"]["raw_commit"], rv["forecasts"]["team_all"]
    quota = R["quota"]
    band = tuple(sorted((raw["expected"], chal["expected"])))
    items = [("Raw rep Commit (the call)", raw["expected"]), ("Challenge figure (team weights incl. Pipeline)", chal["expected"])]
    charts.forecast_chart(items, quota, f"{charts_dir}/forecast_call.png",
                          f"{_qlabel(rv['quarter'])} as of {rv['as_of']}: call {eur(raw['expected'])}, challenge {eur(chal['expected'])}", chal["won_to_date"], band)
    L = [f"# Weekly pipeline review pack: {_qlabel(rv['quarter'])}, as of Monday {rv['as_of']} ({rv['weeks']} weeks to quarter end)", "",
         f"Worked example for the VP Sales, from synthetic Nethbrook data. The pack is built exactly as it would have been on {rv['as_of']}: every number before the section "
         f"\"What happened\" uses only data dated before {rv['as_of']} 00:00, and the backtest context uses only quarters that had finished by then. "
         "The last section uses later data and is kept apart on purpose. Generated by `python workflows/forecast-and-pipeline/run.py`.", "",
         "## This week: the call and what to do", ""]
    L += _first_screen(R, rv, warning_sentence(R), "forecast_call.png", charts_dir)
    L += _appendix(R, rv)
    # hindsight
    q = _qlabel(rv["quarter"])
    actual = wh["actual"]
    L += ["---", "", "## What happened (hindsight, not part of the pack)", "",
          f"This section uses everything that happened after {rv['as_of']}. {q} finally booked **{eur(actual)}**.", "",
          table(["Figure on " + str(rv["as_of"]), "Expected", "Error against final bookings", "Error as a share of final bookings"],
                [[LABEL[m], eur(rv["forecasts"][m]["expected"]), eur(wh["decs"][m]["error"]), p1(wh["decs"][m]["error"] / actual)] for m in MAIN_METHODS]), "",
          "Where each method's error came from, in euros (negative means the forecast was too low). The four parts add up to the error:", "",
          table(["Part"] + [LABEL[m].split(" (")[0] for m in MAIN_METHODS],
                [[name] + [eur(wh["decs"][m]["parts"][k]) for m in MAIN_METHODS] for k, name in
                 (("weighting", "Weighting of counted deals"), ("ignored", "Categories not counted"), ("pull_in", "Pull-ins"), ("new", "Created and closed in the quarter"))]), "",
          ("The challenge figure landed close to the final number, but two errors of similar size cancelled: weighting of dated deals ran high by "
           f"{eur(wh['decs']['team_all']['parts']['weighting'])} while pull-ins ran {eur(-wh['decs']['team_all']['parts']['pull_in'])} below. Treat a close hit like this one as luck, not as proof."
           if abs(wh["decs"]["team_all"]["error"]) < cfg["review"]["close_hit_share"] * actual and abs(wh["decs"]["team_all"]["parts"]["pull_in"]) > cfg["review"]["close_hit_share"] * actual else ""), "",
          "### The flagged Commit deals", "",
          table(["Deal", "Owner", "Amount", "Expected close on the day", "Deal-level flags", "Outcome"],
                [[d["deal_id"], d["owner"], eur(d["amount"]), str(d["expected_close"]), "; ".join(d["reasons"]) or "none", d["outcome"]] for d in wh["inspect"][:cfg["review"]["deals_to_inspect"]]]), "",
          f"Of the {len(wh['inspect'])} flagged Commit deals, {wh['flagged_won']} closed won in the quarter. Of the {wh['unflagged']} unflagged Commit deals due this quarter, {wh['unflagged_won']} did. "
          "That is a small sample and it says nothing about slipping: see the early-warning section of `BACKTEST.md`.", ""]
    L += _deal_level_example(rv, wh)
    return "\n".join(L)


def failure_example(R, rv, wh):
    """Short example of the weighted figure far too low, with the decomposition for that Monday."""
    cfg = R["cfg"]
    raw, chal = rv["forecasts"]["raw_commit"], rv["forecasts"]["team_all"]
    actual, d = wh["actual"], wh["decs"]["team_all"]
    q = _qlabel(rv["quarter"])
    lw = wh["late_wins"]
    top = wh["pulled"][:cfg["review"]["pull_in_list"]]
    L = [f"# Where the weighted figure failed: {q}, as of Monday {rv['as_of']} ({rv['weeks']} weeks to quarter end)", "",
         "A short example from synthetic Nethbrook data, picked after looking at all thirteen Mondays of the quarter as the one with the largest shortfall of the challenge figure "
         f"(selection after the fact, on purpose: the point is to show the failure). The figures before the final section are what the pack showed on {rv['as_of']}.", "",
         "## The number that day", "",
         f"- Call (raw rep Commit): {eur(raw['expected'])}.",
         f"- Challenge figure (team weights on Commit + Best Case + Pipeline): {eur(chal['expected'])}, of which {eur(chal['won_to_date'])} was already won.",
         f"- {rv['bias_note']['sentence']}",
         f"- On this Monday itself the calculation is different: pull-ins {eur(lw['pull_in'])} / total error {eur(abs(d['error']))} = {p0(lw['pull_in'] / abs(d['error']))}. "
         "The share in the line above is an average over earlier finished quarters at this horizon; this one is a single Monday, so the two measure different things.", "",
         "## What happened", "",
         f"{q} finally booked **{eur(actual)}**. The challenge figure was {eur(abs(d['error']))} ({p0(abs(d['error']) / actual)}) too low; raw Commit was {eur(abs(wh['decs']['raw_commit']['error']))} "
         f"({p0(abs(wh['decs']['raw_commit']['error']) / actual)}) {'too low' if wh['decs']['raw_commit']['error'] < 0 else 'too high'}.", "",
         "Where the money that came after that Monday came from:", "",
         table(["Source on " + str(rv["as_of"]), "Euros won later in the quarter", "Share of final bookings"],
               [["Already won", eur(d["won_to_date"]), p0(d["won_to_date"] / actual)],
                ["(a) Open and due this quarter", eur(sum(lw["due"].values())), p0(sum(lw["due"].values()) / actual)],
                ["(b) Open but dated after the quarter (pull-ins)", eur(lw["pull_in"]), p0(lw["pull_in"] / actual)],
                ["(c) Not yet created", eur(lw["new"]), p0(lw["new"] / actual)]]), "",
         "Where the challenge figure's error came from:", "",
         table(["Part", "Euros"], [["Weighting of counted deals", eur(d["parts"]["weighting"])], ["Categories not counted", eur(d["parts"]["ignored"])],
                                   ["Pull-ins", eur(d["parts"]["pull_in"])], ["Created and closed in the quarter", eur(d["parts"]["new"])], ["Total error", eur(d["error"])]]), "",
         f"The weighted figure only counts deals dated inside the quarter, so the {eur(lw['pull_in'])} that closed from deals dated later was never in it. "
         "Pull-ins are lumpy, which is why this is shown as a disclosed bias on every pack and not corrected:", "",
         table(["Deal", "Owner", "Amount", "Date it carried on the Monday", "Closed"],
               [[x["deal_id"], x["owner"], eur(x["amount"]), str(x["dated"]), str(x["closed"])] for x in top]), "",
         f"{'Top ' + str(len(top)) + ' of ' + str(len(wh['pulled'])) if len(top) < len(wh['pulled']) else 'All ' + str(len(top))} deals are listed above. "
         f"{len(wh['pulled'])} deals made up the {eur(lw['pull_in'])}; the largest two carry {p0((sum(x['amount'] for x in wh['pulled'][:2])) / lw['pull_in']) if lw['pull_in'] else 'n/a'} of it. "
         "See `BACKTEST.md` for the same split on every Monday and for the team-level pull-in term, and `REP_RECORDS.md` for who the pulled-in deals belong to.", ""]
    return "\n".join(L)


def current_call(R, rv):
    """Short current-quarter call. States up front that quota is already met and the open part is small."""
    from .reports import warning_sentence
    raw, chal = rv["forecasts"]["raw_commit"], rv["forecasts"]["team_all"]
    quota = R["quota"]
    L = [f"# Current quarter call: {_qlabel(rv['quarter'])}, as of {rv['as_of']} ({rv['weeks']} weeks to quarter end)", "",
         f"**Quota is already met.** {eur(raw['won_to_date'])} is closed won, {p0(raw['won_to_date'] / quota)} of the {eur(quota)} quarterly quota. "
         f"The open part is {eur(raw['open_weighted'])} of the call ({p0(rv['open_share'])}) and {eur(chal['open_weighted'])} of the challenge figure ({p0(chal['open_weighted'] / chal['expected'])}), so the forecast has little left to say. "
         "This pack is a short call, not a showcase: see `REVIEW_PACK.md` for a worked example with an open quarter.", "",
         f"State is `deals.csv` at the end of {rv['as_of']}; the last weekly snapshot is {rv['prev_date']}. The quarter ends {rv['q_end']}.", ""]
    L += _first_screen(R, rv, warning_sentence(R))
    L += ["Full appendix (reps, stalled deals, what changed, definitions):", ""]
    L += _appendix(R, rv, current=True)
    return "\n".join(L)
