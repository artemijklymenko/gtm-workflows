"""Markdown writers for the three generated reports. Every number comes from the analysis dicts."""
from collections import Counter

from . import charts
from .forecast import MAIN_METHODS, METHODS
from .pullin import bias_sentence, bias_title, cancel_sentence, concentration, late_wins_shares, mean_parts
from .quarters import bucket_name, quarter_label

THRESHOLD_NOTE = ("Thresholds set after the answer key was read: the stalled multiplier (3.0, raised from 2.0 after the key showed stalls at 6 to 12 times the typical stage time, and chosen on closed deals), "
                  "the rep-habit limits (push-rate multiple, wins never in Commit) and the Commit-record limits for describing a rep. The answer key was in the repository throughout; "
                  "these choices were made after reading it, so tables that depend on them are not independent tests. "
                  "Precision for the stalled flag is in-sample: the multiplier was picked on deals that are also in these quarters.")

M3_LABEL = "method 3 (counts Pipeline deals)"          # label used with `bias_sentence` in the README test and the backtest

LABEL = {"raw_commit": "1. Raw rep Commit", "team_cb": "2. Team weights, Commit + Best Case",
         "team_all": "3. Team weights, Commit + Best Case + Pipeline (challenge figure)",
         "team_all_pullin": "4. As 3, plus a team-level pull-in term (optional line)"}


def eur(x):
    """1209205 -> 'EUR 1,209,205'."""
    return f"EUR {x:,.0f}"


def p1(x):
    """0.2345 -> '23.5%'."""
    return "n/a" if x is None else f"{x * 100:.1f}%"


def p0(x):
    """0.2345 -> '23%'."""
    return "n/a" if x is None else f"{x * 100:.0f}%"


def table(headers, rows):
    """GitHub markdown table."""
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def qname(q):
    """(2026, 1) -> '2026-Q1'."""
    return quarter_label(q)


# ---------------------------------------------------------------- backtest
def backtest_report(R, charts_dir):
    """BACKTEST.md text (and its charts)."""
    bt, cfg = R["backtest"], R["cfg"]
    main = MAIN_METHODS
    all_ = bt["all"]
    under = [w for w in range(1, 14) if all(all_[m]["by_week"][v]["mape"] < cfg["review"]["mape_target"] for m in main for v in range(1, w + 1))]
    by_week = {m: {w: v["mape"] for w, v in all_[m]["by_week"].items()} for m in main}
    comp_series = {m: mean_parts(bt["components"], m) for m in ("team_cb", "team_all", "team_all_pullin")}
    charts.bias_components_chart(comp_series, f"{charts_dir}/bias_by_component.png",
                                 bias_title(mean_parts(bt["components"], "team_all"), "Method 3"),
                                 {"team_cb": "2. Commit + Best Case", "team_all": "3. Incl. Pipeline", "team_all_pullin": "4. Incl. Pipeline + pull-in term"},
                                 note=f"Mean over {len(bt['rows']) // len(METHODS)} forecasts: every Monday of {len(cfg['_quarters'])} quarters")
    charts.backtest_error_chart(bt["rows"], by_week, f"{charts_dir}/backtest_error_by_week.png",
                                f"Error is under {p0(cfg['review']['mape_target'])} for all three methods only within {max(under) if under else 0} weeks of quarter end")
    q_names = [qname(q) for q in cfg["_quarters"]]
    sv = R["sensitivity"]
    sens_notes = []
    if all(sv["weeks-to-go buckets removed (one bucket)"][m][0] > sv["as configured"][m][0] for m in sv["as configured"]):
        sens_notes.append("Removing the weeks-to-go buckets makes both weighted methods worse, so horizon-aware weights earn their place.")
    if all(sv["prior strength 30 (prior counts more)"][m][0] < sv["as configured"][m][0] for m in sv["as configured"]):
        sens_notes.append("A stronger prior lowers the error. The assumed priors are higher than the learned rates and every weighted forecast is biased low, "
                          "so a heavier prior may be cancelling one error with another. It is not adopted, because the setting was not chosen before the backtest.")
    if sv["push threshold 3 days"] == sv["as configured"]:
        sens_notes.append(f"The push threshold makes no difference between 3 and 7 days because no date in this data moves by fewer than {R['push']['min_move']} days.")
    n_q = len(cfg["_quarters"])
    n_fc = len(bt["rows"]) // len(METHODS)
    missing = R.get("missing_weeks", [])
    monday_text = "each of the 13 Mondays of" if not missing else "each Monday that has a snapshot, up to 13, in"
    missing_note = ("- Input gap: no weekly snapshot for " + ", ".join(d.isoformat() for d in missing) + ". "
                    f"{'That week was' if len(missing) == 1 else 'Those weeks were'} skipped, not estimated, so the backtest has {n_fc} forecasts instead of {n_q * 13}. "
                    "A push or a stage change that happened across the gap is counted when the next snapshot shows it.")
    pi = concentration(bt["pull_in_deals"])
    d3, d4 = all_["team_all"], all_["team_all_pullin"]
    q_better = [qname(q) for q in cfg["_quarters"] if bt["by_quarter"][q]["team_all_pullin"]["mape"] < bt["by_quarter"][q]["team_all"]["mape"]]
    q_worse = [qname(q) for q in cfg["_quarters"] if bt["by_quarter"][q]["team_all_pullin"]["mape"] > bt["by_quarter"][q]["team_all"]["mape"]]
    pull_text = (f"The term moved mean signed error from {p1(d3['bias'])} to {p1(d4['bias'])} and mean absolute error from {p1(d3['mape'])} to {p1(d4['mape'])}. "
                 f"It lowered the error in {len(q_better)} of {n_q} quarters ({', '.join(q_better) or 'none'}) and raised it in {len(q_worse)} ({', '.join(q_worse) or 'none'}). "
                 "A term that helps in some quarters and hurts in another is what a swinging pull-in rate looks like.")
    L = ["# Backtest: forecast methods and early warning", "",
         "Generated by `python workflows/forecast-and-pipeline/run.py`. Synthetic Nethbrook data, so none of this is a claim about a real company.", "",
         "## Summary", "",
         f"- Forecasts were produced at {monday_text} {', '.join(q_names)} and compared with the bookings the quarter finally closed "
         f"({', '.join(f'{qname(q)} {eur(v)}' for q, v in bt['actuals'].items())}). Each forecast uses only what was known on that Monday.",
         *([missing_note] if missing else []),
         f"- Mean absolute error over all {n_fc} forecasts: " + "; ".join(f"{LABEL[m][3:].split(' (')[0]} {p1(all_[m]['mape'])}" for m in main) + ".",
         f"- On {n_q} finished quarters no method can be said to beat another. The differences between the methods are smaller than the difference between quarters, "
         "and each point on the error chart is the mean of three forecasts.",
         f"- The weighted methods run low (mean signed error {', '.join(p1(all_[m]['bias']) for m in ('team_cb', 'team_all'))} for methods 2 and 3). "
         f"The cause is not the weights. {bias_sentence(mean_parts(bt['components'], 'team_all'), M3_LABEL)} "
         f"A team-level pull-in term (method 4) takes the bias to {p1(all_['team_all_pullin']['bias'])} and the mean absolute error to {p1(all_['team_all_pullin']['mape'])}, but it raised the error in one quarter, so it is a note and not a fix.",
         f"- {cancel_sentence(mean_parts(bt['components'], 'raw_commit'), 'Raw Commit')} "
         "By quarter its signed error is " + ", ".join(f"{qname(q)} {p1(bt['by_quarter'][q]['raw_commit']['bias'])}" for q in cfg["_quarters"]) + ".",
         "- Early warning: " + warning_sentence(R) + "", "",
         "## Methods", "",
         table(["Method", "What it does"],
               [["1. Raw rep Commit (the call)", "Closed won so far plus every open Commit deal due in the quarter at full value."],
                ["2. Team weights, Commit + Best Case", "The same two categories, each weighted by the team's own record for that category and weeks to go."],
                ["3. Team weights including Pipeline (challenge figure)", "Method 2 plus Pipeline-category deals due in the quarter, weighted the same way."],
                ["4. Method 3 plus a pull-in term (optional)", "Adds open deals dated after the quarter times the share of such deals that closed inside the quarter at this horizon in earlier finished quarters. Team level only. Shown as a disclosed bias note, not as the call."]]), "",
         "## Result", "",
         table(["Method", "Mean abs. error", "Mean signed error", "Mean abs. error (EUR)"],
               [[LABEL[m], p1(all_[m]["mape"]), p1(all_[m]["bias"]), eur(all_[m]["mae_eur"])] for m in METHODS]), "",
         "Error is (forecast minus final bookings) / final bookings. Negative means the forecast was too low. "
         "There is no probability range. With three finished quarters a range cannot be built honestly: an earlier 80 percent range held the actual 51% of the time for method 2 and 59% for method 3 (and 38% for a removed risk-adjusted method), "
         "which is effectively three trials, one per finished quarter. A real range needs about eight finished quarters (a judgment, not a computed figure). The packs show past errors at the same horizon instead.", "",
         "By quarter (mean absolute error / signed error):", "",
         table(["Method"] + q_names, [[LABEL[m]] + [f"{p1(bt['by_quarter'][q][m]['mape'])} / {p1(bt['by_quarter'][q][m]['bias'])}" for q in cfg["_quarters"]] for m in METHODS]), "",
         "## Error by weeks to quarter end", "",
         "![Error by weeks to quarter end](charts/backtest_error_by_week.png)", "",
         table(["Weeks to end"] + [LABEL[m] for m in main],
               [[w] + [p1(all_[m]["by_week"][w]["mape"]) for m in main] for w in range(13, 0, -1)]), "",
         "Each cell is the mean of three forecasts (one per quarter), so a single bad quarter moves it a lot.", "",
         "## Cold start", "",
         f"{qname(cfg['_quarters'][0])} was forecast with one finished quarter of history, 2025-Q4, observed for December only (5 snapshots). "
         f"Its Commit track record has {R['cold']['commit_n']} deals and {R['cold']['commit_wins']} wins, so the Commit weight is the assumed prior "
         f"({cfg['forecast']['priors']['Commit']}, with Best Case {cfg['forecast']['priors']['Best Case']} and Pipeline {cfg['forecast']['priors']['Pipeline']}) "
         f"pulled down to {R['cold']['commit_rate']:.2f} by the few observed deals. In {qname(cfg['_quarters'][0])} the methods scored: "
         + "; ".join(f"{LABEL[m][3:].split(' (')[0]} {p1(bt['by_quarter'][cfg['_quarters'][0]][m]['mape'])}" for m in main)
         + ". The later quarters are the fairer test of the learned weights, with the caveat that two quarters is a small sample.", "",
         "## Where the error comes from", "",
         "Final bookings of a quarter come from four places on any Monday: deals already won, deals open and due in the quarter (a), "
         "deals open but dated outside the quarter that closed inside it anyway, called pull-ins (b), and deals not yet created (c). "
         "Only (a) can be forecast from close dates. Share of final bookings, mean of the three quarters:", "",
         table(["Weeks to end", "Already won", "(a) Open, due in quarter", "(b) Pull-ins", "(c) Not yet created"],
               [[w, p1(sh["won"]), p1(sh["due"]), p1(sh["pull_in"]), p1(sh["new"])] if sh else [w] + ["no snapshot"] * 4
                for w in range(13, 0, -1) for sh in [late_wins_shares(bt["components"], w)]]), "",
         "The same split for each quarter, shown as (a) / (b) / (c) in percent of final bookings:", "",
         table(["Weeks to end"] + q_names,
               [[w] + [" / ".join(f"{late_wins_shares(bt['components'], w, q)[k] * 100:.0f}" for k in ("due", "pull_in", "new")) if late_wins_shares(bt['components'], w, q) else "no snapshot"
                       for q in cfg["_quarters"]] for w in range(13, 0, -1)]), "",
         "### Bias by component", "",
         "Each method's error (forecast minus final bookings) splits into four parts that add up to it. Weighting is what the method counted minus what the counted deals won. "
         "Categories not counted are wins from deals due in the quarter that the method gives no weight (Pipeline for method 2; Best Case and Pipeline for method 1). "
         f"Pull-ins and created-and-closed are wins the method could not see. Mean of all {n_fc} forecasts, in percent of final bookings:", "",
         table(["Component"] + [LABEL[m].split(" (")[0] for m in METHODS],
               [[name] + [f"{mean_parts(bt['components'], m)[k] * 100:.1f}" for m in METHODS] for k, name in
                (("weighting", "Weighting of counted deals"), ("ignored", "Categories not counted"), ("pull_in", "Pull-ins"),
                 ("new", "Created and closed in the quarter"), ("total", "Total (mean signed error)"))]), "",
         "![Bias by component](charts/bias_by_component.png)", "",
         "Method 3 by weeks to go:", "",
         table(["Weeks to end", "Weighting", "Categories not counted", "Pull-ins", "Created and closed", "Total"],
               [[w] + [f"{mean_parts(bt['components'], 'team_all', weeks=w)[k] * 100:.1f}" for k in ("weighting", "ignored", "pull_in", "new", "total")] for w in range(13, 0, -1)]), "",
         "In words, from the table above:", "",
         f"- {bias_sentence(mean_parts(bt['components'], 'team_all'), M3_LABEL)}",
         f"- {bias_sentence(mean_parts(bt['components'], 'team_cb'), 'method 2 (does not count Pipeline deals)')}",
         f"- {cancel_sentence(mean_parts(bt['components'], 'raw_commit'), 'Raw Commit (method 1)')}", "",
         "Reading it: the weighting of dated Commit and Best Case deals is close to unbiased. The bias comes from pull-ins, and for method 2 from Pipeline-category deals that method ignores. "
         "Deals created and closed inside the quarter add about nothing here. That is a feature of this data, where sales cycles are long. "
         "In a business with short sales cycles a create-and-close term would matter, so it is not built here and would be the first thing to add there.", "",
         "## The pull-in term", "",
         f"A pull-in is a deal that closed won inside a quarter although the last date recorded for it before it closed was after the quarter end. "
         f"In the window of this report ({', '.join(q_names)}, the three backtest quarters) there are {pi['deals']} of them worth {eur(pi['eur'])}. The {pi['top_n']} largest carry {p0(pi['top_share'])} of the euros. "
         f"`REP_RECORDS.md` uses a wider window ({', '.join(qname(q) for q in R['pullins']['quarters'])}, with 2025-Q4 observed for December only): "
         f"{sum(v['deals'] for v in R['pullins']['by_owner_eur'].values())} deals worth {eur(sum(v['eur'] for v in R['pullins']['by_owner_eur'].values()))}. Each statement names its window. "
         f"By owner, in the three-quarter window: " + ", ".join(f"{o} {n}" for o, n in sorted(Counter(d['owner'] for d in bt['pull_in_deals']).items(), key=lambda x: -x[1])) + ".", "",
         "Method 4 adds a team-level term to method 3: open deals dated after the quarter, times the share of such deals that closed inside the quarter at the same horizon in "
         "quarters that had already finished on the forecast date. The rate counts deals (the same choice as the other weights) and is not split by owner. "
         "Rates as fitted for the last backtest quarter (from " + ", ".join(qname(q) for q in bt["pull_in_rates_last"]["quarters"]) + "):", "",
         table(["Weeks to go", "Open deal-Mondays dated after the quarter", "Of which closed inside it", "Rate", "Distinct deals", "Euros of those deals"],
               [[bucket_name(cfg["forecast"]["pull_in_buckets"][b]), v["obs"], v["pulled"], f"{v['rate'] * 100:.2f}%", v["deals"], eur(v["eur"])]
                for b, v in bt["pull_in_rates_last"]["bucket"].items()]), "",
         f"What the term did, over the {n_fc} forecasts and by quarter (mean absolute error / mean signed error):", "",
         table(["Method", "All quarters"] + q_names,
               [[LABEL[m], f"{p1(all_[m]['mape'])} / {p1(all_[m]['bias'])}"] + [f"{p1(bt['by_quarter'][q][m]['mape'])} / {p1(bt['by_quarter'][q][m]['bias'])}" for q in cfg["_quarters"]]
                for m in ("team_all", "team_all_pullin")]), "",
         pull_text, "",
         "This is why the term is a disclosed bias note and not a fix. The rate rests on a few lumpy deals, it swings between quarters, "
         "and with this little history it is not safe to move the call with it. A per-rep version was not built (see DESIGN, what was cut).", "",
         "## Sensitivity", "",
         f"One setting changed at a time, mean absolute error over the {n_fc} forecasts. The headline numbers above do not use these.", "",
         table(["Variant", "2. Team weights, Commit + Best Case", "3. Including Pipeline"],
               [[k, p1(v["team_cb"][0]), p1(v["team_all"][0])] for k, v in R["sensitivity"].items()]), "",
         ] + ["- " + n for n in sens_notes] + [""] + [

         ] + early_warning_section(R, charts_dir) + backtest_appendix(R)
    return "\n".join(L)


def backtest_appendix(R):
    """Appendix: data checks, how dates move, typical days in stage. Only what a decision above uses."""
    cfg, pa, sa = R["cfg"], R["push"], R["stage"]
    L = ["## Appendix: data checks and definitions behind the numbers", "",
         "### Data checks", "",
         "Run on the input before anything else. A failed check does not stop the run; it is listed so a reader knows what the numbers rest on.", "",
         table(["Check", "Result", "Status"], [[a, b, "ok" if ok else "NOTE"] for a, b, ok in R["checks"]]), "",
         f"Forecast categories are sticky: {R['sticky']['never_changed']} of {R['sticky']['deals']} deals open for six or more snapshots "
         f"({p0(R['sticky']['never_changed'] / R['sticky']['deals'])}) never changed category while open.", "",
         "### How dates move", "",
         f"A push is an expected close date moved later by {cfg['push']['min_days']} or more days between two consecutive snapshots. "
         f"The snapshots hold {len(pa['pushes'])} pushes on {pa['deals_pushed']} deals; {pa['left_quarter']} moved the deal into a later quarter. "
         f"The smallest date move in the data is {pa['min_move']} days, so any threshold up to that gives the same pushes here; real CRM data usually has small edits and would not. "
         "Pushes cluster at quarter end, which is why the flags and the weights are read by weeks to go:", "",
         table(["Weeks to quarter end", "In-quarter deals open two weeks running", "Pushed", "Push rate"],
               [[w, v["observations"], v["pushes"], p1(v["rate"])] for w, v in pa["by_weeks"].items()]), "",
         f"A week where at least {p0(cfg['bulk_edit']['share_of_in_quarter_deals'])} of the in-quarter deals were pushed counts as a bulk edit: {len(pa['bulk'])} of 51 weeks"
         + (", " + ", ".join(str(b["snapshot_date"]) for b in pa["bulk"]) + (". All fall in the last week of a quarter, when few deals are still due and the share is naturally high." if all(b["last_week"] for b in pa["bulk"]) else ".") if pa["bulk"] else "."), "",
         "### Typical days in stage (the basis of the stalled flag)", "",
         f"Median days of stays that ended in a move forward, using stays that ended before {R['as_of']}. A deal is stalled above {cfg['stalled']['multiplier']} times the typical for its stage "
         f"(split by size band and source when a cell has {cfg['stalled']['min_stays_for_split']} or more stays). The data has no activity dates, so days in stage is the only staleness signal.", "",
         table(["Stage", "Forward stays", "Median days", "75th percentile", "Lost from stage", "Median days before loss"],
               [[st, sa["summary"][st]["forward_n"], f"{sa['summary'][st]['forward_median']:.1f}", f"{sa['summary'][st]['forward_p75']:.1f}",
                 sa["summary"][st]["lost_n"], f"{sa['summary'][st]['lost_median']:.1f}" if sa["summary"][st]["lost_median"] is not None else "n/a"] for st in cfg["stage_order"]]), ""]
    return L


def warning_sentence(R):
    """The one sentence used in the README, the backtest and the pack. Numbers come from the run."""
    ew = R["warning"]
    w, c = ew["warning"], ew["table"][("commit", "deal", "missed")]
    return (f"On synthetic data, flags raised {ew['lead']} or more weeks before quarter end covered {w['caught']} of {w['moved']} deals whose dates later moved out of the quarter "
            f"({p0(w['eur_share'])} of the euros; all forecast deals, whatever their lead). Within Commit, deal-level flags were right {p0(c['precision'])} of the time against a {p0(c['base_rate'])} base rate, "
            f"on {c['flagged']} deals (Commit deals with {ew['lead']} or more weeks of lead). "
            "The flags rank loss risk; they do not separate deals that will slip from deals that will not.")


def which_number_rows(ew):
    """Rows for the 'which number is which' table. Every count comes from the early-warning units."""
    units, lead, T = ew["units"], ew["lead"], ew["table"]
    led = [u for u in units if max(u["seen"]) >= lead]
    slipped = lambda us: sum(1 for u in us if u["failed"] and u["miss_class"] != "lost_in_quarter")
    moved = [u for u in units if u["moved_out"]]
    moved_slipped = slipped(moved)
    return [
        [len(units), "Forecast deals: in Commit or Best Case with an expected close inside the quarter at some Monday, three quarters", "All forecast deals"],
        [len(led), f"The same deals that were in the forecast at a Monday with {lead} or more weeks to go. Precision, recall and base rates use this set", f"Forecast deals with {lead}+ weeks of lead"],
        [f"{ew['failed']} / {T[('all', 'any', 'missed')]['targets']}", "Deals that did not close won inside the quarter (missed)", "All forecast deals / with lead"],
        [f"{slipped(units)} / {slipped(led)}", "Deals classed as slipped: missed the quarter without being lost inside it (lost later, won later or still open)", "All forecast deals / with lead"],
        [len(moved), "Deals whose expected close date sat inside the quarter on one Monday and after it on a later Monday (date moved out), whatever became of them", "All forecast deals"],
        [f"{moved_slipped} of {len(moved)}", "Of the date-moved-out deals, those that were also classed as slipped (the others did not slip)", "Date-moved-out deals"],
        [ew["warning"]["caught"], f"Of the date-moved-out deals, those with a deal-level flag at {lead} or more weeks of lead and before the move", "Date-moved-out deals"],
        [f"{T[('all', 'deal', 'missed')]['flagged']} / {T[('commit', 'deal', 'missed')]['flagged']}", "Deals carrying a deal-level flag at the lead (all forecast deals / Commit deals only)", "Forecast deals with lead"],
    ]


def _ew_row(label, r, small):
    """One row of the precision / recall table, with a small-sample marker instead of a verdict."""
    mark = f" (small sample: {r['flagged']} flagged, under {small})" if r["flagged"] < small else ""
    return [label + mark, f"{r['hits']} of {r['flagged']}", p0(r["precision"]), f"{r['hits']} of {r['targets']}", p0(r["recall"]),
            f"{r['targets']} of {r['universe']}", p0(r["base_rate"]), f"{r['lift']:.2f}" if r["lift"] is not None else "n/a"]


def early_warning_section(R, charts_dir):
    """BACKTEST.md early-warning section (and its chart). Returns a list of lines."""
    ew, cfg = R["warning"], R["cfg"]
    small, lead, T = cfg["small_sample_deals"], ew["lead"], ew["table"]
    m = ew["miss"]
    names = {"missed": "Missed the quarter", "slipped": "Slipped out of the quarter", "lost_in_quarter": "Lost in the quarter"}
    groups = {}
    for scope in ("all", "commit"):
        a, d, o = T[(scope, "any", "missed")], T[(scope, "deal", "missed")], T[(scope, "owner", "missed")]
        groups[scope] = [("Deal-level flag", d["hits"], d["flagged"], d["universe"]), ("Owner-record flag", o["hits"], o["flagged"], o["universe"]),
                         ("No flag", a["targets"] - a["hits"], a["unflagged"], a["universe"])]
    base = {s: T[(s, "any", "missed")]["base_rate"] for s in groups}
    charts.early_warning_chart(groups, base, small, f"{charts_dir}/early_warning.png",
                               f"Flags sit on a minority of deals and most misses carry none ({T[('all', 'any', 'missed')]['unflagged_hits']} of {T[('all', 'any', 'missed')]['targets']})")
    rows_miss = [[n, m["classes"][k]["deals"], eur(m["classes"][k]["eur"])] for k, n in
                 (("lost_in_quarter", "Lost in the quarter"), ("slipped_lost", "Slipped, then lost"), ("slipped_won", "Slipped, then won"), ("slipped_open", "Slipped, still open at the end of the data"))]
    out = ["## Early warning", "",
           f"Unit: a deal in a quarter, counted if it was in Commit or Best Case with an expected close inside the quarter at some Monday. "
           f"There are {len(ew['units'])} such deals across the three quarters and {ew['failed']} missed the quarter ({p0(ew['failed'] / len(ew['units']))}). "
           f"Deal-level flags: pushed {cfg['flags']['pushed_count']} or more times; stalled (more than {cfg['stalled']['multiplier']} times the typical days in stage); "
           f"expected close in the last {cfg['flags']['late_weeks']} weeks while still before Proposal. "
           f"Owner-record flag: the owner has {cfg['flags']['owner_record_min_deals']} or more deals in the category on record and a rate below {p0(cfg['flags']['owner_record_below_team_share'])} of the team's. "
           "It sits on every deal of that owner from the first week, so it is kept apart from the deal-level flags.", "",
           "Note on thresholds: " + THRESHOLD_NOTE, "",
           "### Which number is which", "",
           "Several counts below sound alike and count different sets. Two choices cause most of the differences: whether a deal had at least "
           f"{lead} weeks of lead (the evaluation tables use only those deals), and whether a deal is counted by where its date went or by what became of it.", "",
           table(["Number", "What it counts", "Set"], which_number_rows(ew)), "",
           "### What kind of miss", "",
           table(["Outcome of a forecast deal", "Deals", "Euros"], [["Won in the quarter", m["won"]["deals"], eur(m["won"]["eur"])]] + rows_miss), "",
           f"{m['slipped']} deals slipped out of the quarter and only {m['slipped_later_won']} of them later won. Most deals that miss are lost, not delayed: "
           "a slip is usually a deal that is going away, not a deal that is late. Wording that treats a miss as a slip overstates the case.", "",
           f"### Precision, recall and lift at a lead of {lead} weeks or more", "",
           "Precision = share of flagged deals that hit the outcome. Recall = share of all deals with the outcome that were flagged. Base rate = share of all deals in scope with the outcome. "
           "Lift = precision / base rate; a lift above 1 means above the base rate. Rows resting on fewer flagged deals than the small-sample threshold are marked.", ""]
    for scope, title in (("all", "All forecast deals"), ("commit", "Commit deals only")):
        rows = []
        for key, label in (("deal", "Deal-level flags"), ("owner", "Owner-record flag"), ("any", "Any flag")):
            for tgt, tname in names.items():
                rows.append(_ew_row(f"{label}: {tname.lower()}", T[(scope, key, tgt)], small))
        if scope == "all":
            for tgt, tname in names.items():
                rows.append(_ew_row(f"Naive, flag every Best Case deal: {tname.lower()}", ew["naive"][tgt], small))
        out += [f"**{title}**", "", table(["Flags and outcome", "Hits of flagged", "Precision", "Hits of all with the outcome", "Recall", "Deals with the outcome (base)", "Base rate", "Lift"], rows), ""]
    out += ["By deal-level flag alone (all forecast deals, outcome: missed the quarter):", "",
            table(["Flag", "Hits of flagged", "Precision", "Hits of all misses", "Recall", "Deals with the outcome (base)", "Base rate", "Lift"],
                  [_ew_row({"rep_record": "owner record"}.get(f, f), ew["per_flag"][f], small) for f in ("pushed", "stalled", "late_early_stage", "rep_record")]), "",
            "The stalled row is in-sample (see the note on thresholds above).", "",
            "![Early warning](charts/early_warning.png)", "",
            "### Weeks of warning before the date moved", "",
            f"Of the deals whose expected close date was later moved out of the quarter, how many carried a deal-level flag at least {lead} weeks before quarter end:", "",
            table(["Measure", "Deals", "Euros"],
                  [["Date later moved out of the quarter", ew["warning"]["moved"], eur(ew["warning"]["eur"])],
                   [f"Carried a deal-level flag {lead} or more weeks before quarter end", ew["warning"]["caught"], eur(ew["warning"]["eur_caught"])],
                   ["Share", p0(ew["warning"]["share"]), p0(ew["warning"]["eur_share"])]]), "",
            (f"Where a flag came, it came a median of {ew['warning']['median_weeks']:.0f} weeks before the date moved." if ew["warning"]["median_weeks"] is not None else ""), "",
            "### What this does and does not show", "",
            "- " + warning_sentence(R),
            f"- Most deals that miss the quarter are lost ({m['classes']['lost_in_quarter']['deals']} in the quarter, {m['classes']['slipped_lost']['deals']} lost later), not delayed. Flags do not predict slipping: "
            f"lift on 'slipped out of the quarter' is {T[('all', 'deal', 'slipped')]['lift']:.2f} for deal-level flags, against {T[('all', 'deal', 'lost_in_quarter')]['lift']:.2f} on 'lost in the quarter'.",
            "- Flagging every Best Case deal catches more misses (higher recall) and is less precise. The flags are for ranking the Commit list, not for finding misses.",
            "- Three quarters, one synthetic data set. Treat the figures as a check that the method works as designed, not as a benchmark.", ""]
    return out
# ---------------------------------------------------------------- rep records
def rep_records(R, charts_dir):
    """REP_RECORDS.md text (and its chart). Description only: counts with every rate, no weights, no verdicts."""
    cfg, ta, hb, pi = R["cfg"], R["track"], R["habits"], R["pullins"]
    small = cfg["small_sample_deals"]
    names = R["rep_names"]
    team, bc_team = ta["team"], ta["best_case_team"]
    rate = lambda w, n: f"{w} of {n} ({w / n * 100:.0f}%)" if n else "0 of 0"
    mark = lambda n: " small sample" if n < small else ""
    rows = []
    for rep, label in names.items():
        c, b = ta["by_rep"].get(rep, {"deals": 0, "won": 0}), ta["best_case_by_rep"].get(rep, {"deals": 0, "won": 0})
        w = hb["wins"].get(rep, {"wins": 0, "never": 0})
        p = hb["push"][rep]
        rows.append([label, rate(c["won"], c["deals"]) + mark(c["deals"]), rate(b["won"], b["deals"]) + mark(b["deals"]),
                     f"{w['never']} of {w['wins']}" + (" small sample" if w["wins"] < small else ""), f"{p['pushes']} in {p['deal_weeks']}", f"{p['per_100']:.1f}"])
    rows.append(["All reps", rate(team["won"], team["deals"]), rate(bc_team["won"], bc_team["deals"]),
                 f"{sum(v['never'] for v in hb['wins'].values())} of {sum(v['wins'] for v in hb['wins'].values())}",
                 f"{sum(v['pushes'] for v in hb['push'].values())} in {sum(v['deal_weeks'] for v in hb['push'].values())}",
                 f"{100 * sum(v['pushes'] for v in hb['push'].values()) / sum(v['deal_weeks'] for v in hb['push'].values()):.1f}"])
    chart_rows = [(rep, ta["by_rep"][rep]["won"], ta["by_rep"][rep]["deals"]) for rep in names if rep in ta["by_rep"]]
    chart_rows.sort(key=lambda r: -(r[1] / r[2]))
    big = [r for r in chart_rows if r[2] >= small]
    lo, hi = min(big, key=lambda r: r[1] / r[2]), max(big, key=lambda r: r[1] / r[2])
    title = (f"One rep has {small} or more Commit deals on record: {lo[1]} of {lo[2]} closed in the quarter" if len(big) == 1
             else f"Commit deals closed in the quarter, reps with {small}+ deals: {lo[1]} of {lo[2]} to {hi[1]} of {hi[2]}")
    charts.commit_by_rep_chart(chart_rows, (team["won"], team["deals"]), small, f"{charts_dir}/commit_by_rep.png", title)
    top = max(pi["by_owner_eur"], key=lambda o: pi["by_owner_eur"][o]["deals"])
    q_cells = pi["by_quarter"][top]
    total_deals = sum(v["deals"] for v in pi["by_owner_eur"].values())
    total_eur = sum(v["eur"] for v in pi["by_owner_eur"].values())
    oa = R["open_after"].get(top, (0, 0))
    L = ["# Rep track records", "",
         f"State as of {R['as_of']}. Generated by `python workflows/forecast-and-pipeline/run.py` from synthetic Nethbrook data (fictional reps). "
         "This page describes forecasting behaviour. Nothing here is used to weight a forecast, and none of it is a verdict on a person: each line is a pattern to raise in a one-to-one. "
         f"Every rate is shown with its counts. A rate resting on fewer than {small} deals is marked small sample (the threshold is `small_sample_deals` in `config.yaml`).", "",
         "## Records", "",
         "Commit and Best Case: deals that were in the category during a finished quarter (2025-Q4 is observed for December only) with an expected close inside it, and how many closed won in that same quarter. "
         f"Wins never in Commit: deals won since {cfg['rep_habits']['window_start']} that were never in Commit at any weekly snapshot. Pushes: expected close moved later by {cfg['push']['min_days']} or more days, over deal-weeks (one open deal in one weekly snapshot).", "",
         table(["Rep", "Commit closed in the quarter", "Best Case closed in the quarter", "Wins never in Commit", "Pushes in deal-weeks", "Pushes per 100 deal-weeks"], rows), "",
         "![Commit deals closed in the quarter, by rep](charts/commit_by_rep.png)", "",
         "## Patterns to raise in a one-to-one", ""] + [f"- {n}" for n in R["rep_notes"]] + ["",
         "## Late close dates make the weighted figure understate a rep's open number", "",
         "The weighted figure only counts deals dated inside the quarter. A rep who enters close dates later than the deal will actually close leaves those deals outside the number until the date is moved or the deal closes. "
         "This is the same effect as the pull-in problem in `BACKTEST.md`, seen by owner.", "",
         f"In the window {', '.join(qname(q) for q in pi['quarters'])} (2025-Q4 is December only), {total_deals} deals closed won inside a quarter although their last recorded date was after it, worth {eur(total_eur)}. By owner (deals, euros):", "",
         table(["Rep", "Pull-in deals", "Euros"], [[names.get(o, o), v["deals"], eur(v["eur"])] for o, v in sorted(pi["by_owner_eur"].items(), key=lambda x: -x[1]["deals"])]), "",
         f"{names[top]} has the most. Deals that closed in a quarter among those dated after it on some Monday of that quarter, by quarter: "
         + ", ".join(f"{qname(q)} {a} of {b}" for q, (a, b) in sorted(q_cells.items())) + " (2025-Q4 is December only). "
         f"The two largest of the {names[top].split(' ')[0]} pull-ins are EUR {pi['top2'][0]:,.0f} and EUR {pi['top2'][1]:,.0f}, {p0((pi['top2'][0] + pi['top2'][1]) / pi['by_owner_eur'][top]['eur'])} of that rep's pull-in euros, so a rate per rep rests on very few deals. "
         f"As of {R['as_of']} {names[top]} has {oa[0]} open deals dated after the quarter end, worth {eur(oa[1])}, none of which the weighted figure counts.", "",
         "## Footnote on thresholds", "",
         THRESHOLD_NOTE + " "
         f"The small-sample threshold of {small} is a judgment.", ""]
    return "\n".join(L)
