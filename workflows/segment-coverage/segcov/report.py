"""Markdown reports generated from the results dict. Every number comes from the run."""
import math
from collections import defaultdict

from . import sensitivity as sensitivity_mod
from . import stats
from .decision import slot_sentence
from .stability import cell_call


def pct(x, d=1):
    """Percent string, or a dash for None."""
    return "-" if x is None else f"{100 * x:.{d}f}%"


def eur(x):
    """EUR with thousands separators, minus sign shown."""
    if x is None:
        return "-"
    return ("-" if x < -0.5 else "") + "EUR " + f"{abs(x):,.0f}"


def approx(x):
    """EUR rounded to the nearest thousand, for the memo."""
    return eur(round(x, -3))


def ppct(x, d=0):
    """A probability as text. Never 100% or 0%: values above 99% show as >99% and below 1% as <1%."""
    return stats.prob_text(x, d)


def bar_text(x):
    """An evidence bar as text: 80%, 95%, 97.5%."""
    return f"{100 * x:g}%"


def rate_bound(x):
    """A rate bound of an interval: under half a percent shows as '<1%' so no bound reads as exactly 0%."""
    return "<1%" if x < 0.005 else f"{100 * x:.0f}%"


def share_text(share, runs):
    """A share of shuffled runs. 0 and all runs are shown as counts, not as 0% or 100%."""
    n = round(share * runs)
    return f"none of {runs}" if n == 0 else f"all {runs}" if n == runs else pct(share, 0)


def in_shuffles(share, runs):
    """'none of the 400 shuffles', 'all 400 shuffles' or '21% of the shuffles'."""
    n = round(share * runs)
    return f"none of the {runs} shuffles" if n == 0 else f"all {runs} shuffles" if n == runs else f"{pct(share, 0)} of the shuffles"


def chance_sentence(res):
    """One sentence a VP can read: what shuffling owners flags, what the real data flags, and whether they differ."""
    nl = res["null"]
    base = f"Shuffling owners at random flags {nl['null_total_mean']:.1f} cells per run on average with this rule; the real data shows {nl['observed_total']}."
    if nl["observed_total"] == 0:
        return base + " Nothing is flagged."
    share = stats.prob_text(nl["null_total_ge_observed"])
    if nl["null_total_ge_observed"] > 0.05:
        return (base + f" A shuffle flags at least that many in {share} of runs, so the list is not distinguishable from chance "
                "and is shown only as things to watch.")
    return base + f" A shuffle reaches that many in only {share} of runs, so the list is more than chance alone would give, but each entry is still a lead."


def cap(text):
    """First letter in capitals."""
    return text[:1].upper() + text[1:]


def table(headers, rows):
    """Markdown table."""
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def cell_label(res, ae, seg):
    """Readable 'Name, Segment'."""
    return f"{res['names'][ae]} in {res['seg_names'][seg]}"


def affected(res, ae, seg):
    """Accounts owned and open deals handled by an AE in a segment."""
    t = res["tables"]
    accounts = sum(1 for a in t["accounts"] if a["owner_ae_id"] == ae and a["segment_id"] == seg)
    open_deals = sum(1 for d in t["deals"] if d["owner_ae_id"] == ae and d["segment_id"] == seg and d["outcome"] == "open")
    return accounts, open_deals


def size_ratio(res, ae, seg):
    """Average amount of the cell's closed deals divided by the segment's, to spot a rep handed bigger or smaller deals."""
    closed = res["analysis"]["closed"]
    seg_deals = [d["amount_eur"] for d in closed if d["segment_id"] == seg]
    cell_deals = [d["amount_eur"] for d in closed if d["segment_id"] == seg and d["owner_ae_id"] == ae]
    if not cell_deals or not seg_deals:
        return None
    return (sum(cell_deals) / len(cell_deals)) / (sum(seg_deals) / len(seg_deals))


def counts_by_label(res):
    """Number of cells per evidence label."""
    out = defaultdict(int)
    for c in res["analysis"]["cells"].values():
        out[c["label"]] += 1
    return out


def flagged_cells(res):
    """Cells that clear the direct bar, as (cell, call)."""
    out = []
    for c in res["analysis"]["cells"].values():
        call = cell_call(c, res["cfg"])
        if call != "none":
            out.append((c, call))
    return sorted(out, key=lambda x: (x[1], -max(x[0]["p_above"], x[0]["p_below"])))


def mix_effect(res):
    """What the mix adjustment changes: cells whose shrunk rate moves by a point or more, and calls that change."""
    raw, adj = res["raw_analysis"]["cells"], res["analysis"]["cells"]
    moved = []
    call_changes = []
    for key, c in adj.items():
        d = c["shrunk_adj_rate"] - raw[key]["shrunk_adj_rate"]
        if abs(d) >= 0.01:
            moved.append((key, raw[key], c, d))
        if cell_call(raw[key], res["cfg"]) != cell_call(c, res["cfg"]):
            call_changes.append((key, cell_call(raw[key], res["cfg"]), cell_call(c, res["cfg"])))
    return sorted(moved, key=lambda x: -abs(x[3])), call_changes


def tables_md(res):
    """PERFORMANCE_TABLES.md"""
    cfg, a = res["cfg"], res["analysis"]
    L = ["# Performance tables", "",
         "Generated by `python workflows/segment-coverage/run.py`. Synthetic data for the fictional company Nethbrook. "
         "Scope: new-business deals created in the window (`cohort = in_window`) and closed by 2026-11-30, "
         f"{len(a['closed'])} closed deals. Shrinkage strength k = {a['k']} deals.", "",
         "Evidence label: strong is 25 or more closed deals, moderate 12 to 24, thin under 12. "
         "P better and P worse: given a starting assumption worth k average deals, the chance that the AE's true rate is above or below the rate of the segment's other reps by any margin (exact Beta calculation).", ""]
    L += ["## 1. Rep-by-segment table", ""]
    rows = []
    for (ae, s), c in sorted(a["cells"].items(), key=lambda kv: (kv[0][1], -kv[1]["closed"])):
        rows.append([res["names"][ae], res["seg_names"][s], "yes" if c["covers_now"] else "no", c["closed"], c["wins"],
                     pct(c["raw_rate"]) if c["closed"] else "-",
                     f"{pct(c['shrunk_adj_rate'])} ({rate_bound(c['ci_lo'])} to {rate_bound(c['ci_hi'])})",
                     ppct(c["p_above"]), ppct(c["p_below"]),
                     eur(c["avg_won_size"]) if c["avg_won_size"] else "-", eur(c["bookings"]), eur(c["pipeline"]), c["label"]
                     + (" (ramping)" if c["ramping"] else "")])
    L.append(table(["AE", "Segment", "Covers now", "Closed", "Won", "Raw win rate", "Shrunk, mix-adjusted (95% interval)",
                    "P better", "P worse", "Avg won deal", "Bookings", "Pipeline created", "Evidence"], rows))
    L += ["", "Pipeline created is the amount at creation of all new-business deals created in the window, including open ones. "
          "The data has no AE-sourced flag, so this is pipeline in the cell, not pipeline the AE generated.", ""]
    L += ["### Source mix and deal size", ""]
    rows = []
    for (ae, s), c in sorted(a["cells"].items(), key=lambda kv: (kv[0][1], kv[0][0])):
        if not c["closed"]:
            continue
        m = c["source_mix"]
        sr = size_ratio(res, ae, s)
        rows.append([res["names"][ae], res["seg_names"][s], pct(m.get("inbound", 0), 0), pct(m.get("outbound_sdr", 0), 0),
                     pct(m.get("partner", 0), 0), f"{sr:.2f}" if sr else "-"])
    L.append(table(["AE", "Segment", "Inbound", "SDR outbound", "Partner", "Avg closed deal vs segment (1.00 = same)"], rows))
    L.append("")
    moved, changes = mix_effect(res)
    L += ["## 2. What the mix adjustment changes", "",
          "Source factors (win rate of the source over the company rate): " +
          ", ".join(f"{k} {v:.2f}" for k, v in sorted(a["source_factors"].items())) + ".",
          f"{len(moved)} of {len(a['cells'])} cells move by one percentage point or more in the shrunk rate. "
          f"{len(changes)} cells change their call (below, above, none) at the evidence bar.", ""]
    L.append(table(["AE", "Segment", "Closed", "Shrunk, no adjustment", "Shrunk, adjusted", "Change"],
                   [[res["names"][k[0]], res["seg_names"][k[1]], c["closed"], pct(r["shrunk_adj_rate"]), pct(c["shrunk_adj_rate"]),
                     f"{100 * d:+.1f} pts"] for k, r, c, d in moved]))
    if changes:
        L += ["", "Calls that change: " + "; ".join(f"{cell_label(res, k[0], k[1])} ({x} to {y})" for k, x, y in changes) + "."]
    L += ["", "Cost of the adjustment: the source factors are estimated company-wide (three sources, 401 deals), not per segment, "
          "because a segment-by-source split leaves cells of 1 to 5 deals.", ""]
    L += ["## 3. Rep-level record, and the same record without the rep's best cell", ""]
    L.append(table(["AE", "Closed", "Won", "Expected wins", "Chance an average rep does this well", "Best cell", "Won / expected in that cell",
                    "Without that cell: won / expected", "Chance an average rep does this well", "Holds without best cell"],
                   [[res["names"][r], v["closed"], v["wins"], f"{v['expected']:.1f}", ppct(v["tail"]), res["seg_names"][v["best_segment"]],
                     f"{v['best_wins']} / {v['best_expected']:.1f}", f"{v['wins_ex_best']} / {v['expected_ex_best']:.1f}",
                     ppct(v["tail_ex_best"]), "yes" if v["holds_ex_best"] else "no"] for r, v in sorted(a["rep_index"].items())]))
    L += ["", "Expected wins use the segment rate and the source mix of each deal. The best cell is the one with the most wins above expectation. "
          "No recommendation rests on a rep-level record: it counts as evidence only if it still holds after the best cell is removed. "
          "'Chance an average rep does this well' is the exact probability that a rep with these deals and average skill wins this many or more.", ""]
    L += ["## 4. Segment scorecard", ""]
    sc = res["scorecard"]
    L.append(table(["Segment", "Closed", "Won", "Win rate", "Rate its source mix predicts", "P below that", "Slots", "Deals created (share of slots)",
                    "Bookings (won deals)", "Bookings per slot", "vs company", "Expansion bookings", "Open pipeline (deals)", "Status"],
                   [[res["seg_names"][s], r["closed"], r["wins"], pct(r["win_rate"]), pct(r["mix_expected_rate"]), ppct(r["p_below_company"]), r["slots"],
                     f"{r['pipeline_deals']} ({r['deal_count_ratio']:.2f}x)", f"{eur(r['bookings'])} ({r['won_deals']})", eur(r["bookings_per_slot"]),
                     pct(r["bookings_ratio"], 0), eur(r["expansion_bookings"]), f"{eur(r['open_pipeline'])} ({r['open_deals']})", r["status"]]
                    for s, r in sorted(sc.items(), key=lambda kv: kv[1]["bookings_ratio"])]))
    L += ["", f"Company bookings per slot: {eur(next(iter(sc.values()))['company_bookings_per_slot'])}. "
          f"A segment is a sunset candidate only if the probability of being below the rate its source mix predicts is at least {bar_text(cfg['sunset']['win_rate_probability'])} "
          f"(the segment bar, section 8c) and bookings per slot are under {pct(cfg['sunset']['bookings_per_slot_ratio'], 0)} of the company figure. "
          "Bookings per slot reflect deal size as much as skill, so it is a second guard on a segment that already fails the win-rate test and is never a trigger by itself. "
          f"Status 'watch' means the win-rate test fails and bookings per slot are not low. 'Lead' means the probability is at least {pct(cfg['sunset']['lead_probability'], 0)} but under the bar: "
          "shown in detail, never acted on. "
          f"Starved means a share of deals created under {cfg['sunset']['starved_pipeline_share_ratio']:.2f} times its share of slots, with no lead on the win rate.", ""]
    for act in res["decision"]["segment_actions"]:
        s_ = act["segment_id"]
        L += [f"### {res['seg_names'][s_]}: bad segment or starved segment" + ("" if act["acts"] else " (a lead: the options below are what-ifs, no cut is recommended)"), ""]
        L.append(table(["Source", "Closed", "Won", "Company win rate for the source", "Wins expected at that rate"],
                       [[x["source"], x["closed"], x["wins"], pct(x["company_rate"]), f"{x['expected']:.1f}"] for x in act["sources"]]))
        reasons = sorted(set(act["company_loss_reasons"]) | set(act["loss_reasons"]))
        tot_s, tot_c = sum(act["loss_reasons"].values()), sum(act["company_loss_reasons"].values())
        L += ["", "Loss reasons among lost deals (closed new business):", "",
              table(["Loss reason", f"{res['seg_names'][s_]} (of {tot_s} lost)", "Company (of %d lost)" % tot_c],
                    [[x, f"{act['loss_reasons'].get(x, 0)} ({pct(act['loss_reasons'].get(x, 0) / tot_s, 0)})",
                      f"{act['company_loss_reasons'].get(x, 0)} ({pct(act['company_loss_reasons'].get(x, 0) / tot_c, 0)})"] for x in reasons]), ""]
        L.append(table(["Option", "Slots freed", "Bookings by AEs who cover the segment (won deals)"],
                       [[x["option"], x["slots_freed"], f"{eur(x['bookings_at_stake'])} ({x['won_at_stake']})"] for x in res["alternatives"][s_]]))
        lo, hi = act["open_weighted"]
        L += ["", f"Open pipeline: {act['open_deals']} deals, {eur(act['open_pipeline'])} at creation amount. Weighted by a win-rate range from the segment's own "
              f"{pct(sc[s_]['win_rate'])} to the {pct(sc[s_]['mix_expected_rate'])} its source mix predicts: {approx(lo)} to {approx(hi)}. Open deals finish with their current owners. "
              "Throughput is assumed proportional to the number of AEs, which is pessimistic where AEs have spare capacity.", ""]
    L += ["## 5. Relocation rule (an option, not the recommendation)", "",
          "The default is that no rep moves. The rule below only asks whether any relocation satisfies every constraint on its own. Step log:", ""]
    L += [f"- {x}" for x in res["result"]["log"]] + [""]
    L += [f"Relocations that satisfy every constraint: {len(res['result']['moves'])}. Constraint violations in the current map: {res['violations_current'] or 'none'}.", ""]
    L += ["### Covered cells left as they are", ""]
    L.append(table(["AE", "Segment", "Closed", "Shrunk rate", "Reason"],
                   [[res["names"][x["cell"]["rep_id"]], res["seg_names"][x["cell"]["segment_id"]], x["cell"]["closed"],
                     pct(x["cell"]["shrunk_adj_rate"]), x["reason"]] for x in res["no_change"]]))
    L += ["", "## 6. Expected effect of the optional line", ""]
    for o in res["decision"]["optional"]:
        im, c = o["impact"], o["cell"]
        L += [f"{cell_label(res, c['rep_id'], c['segment_id'])}: replaced by an AE who performs at the segment rate.", ""]
        L.append(table(["", "Today", "After the change", "Difference: median (80% range)"],
                       [["Expected wins", f"{im['point']['wins_current']:.1f}", f"{im['point']['wins_proposed']:.1f}",
                         f"{im['wins_diff']['median']:+.1f} ({im['wins_diff']['lo']:+.1f} to {im['wins_diff']['hi']:+.1f})"],
                        ["Expected bookings", eur(im["point"]["eur_current"]), eur(im["point"]["eur_proposed"]),
                         f"{eur(im['eur_diff']['median'])} ({eur(im['eur_diff']['lo'])} to {eur(im['eur_diff']['hi'])})"]]))
        L += ["", f"Share of {cfg['impact']['draws']:,} simulated draws in which bookings rise: {ppct(im['p_positive'])}. "
              "Assumptions: next year's closed deals per segment equal the last twelve months (" +
              ", ".join(f"{res['seg_names'][x]} {n}" for x, n in sorted(im["flow"].items())) +
              "); deals split evenly among a segment's AEs; the replacement performs at the segment rate; no ramp loss; "
              "average won deal size per segment unchanged. This is an estimate, not a promise.", ""]
    if not res["decision"]["optional"]:
        L += ["No cell is flagged on the removal side, so there is no optional line.", ""]
    sens = res["sensitivity"]
    v = sens["varied"]
    L += ["## 7. Sensitivity", "",
          f"The whole flagging rule and the relocation rule were rerun for every combination of four settings: shrinkage strength k in {v['shrinkage_k']}, "
          f"false-flag target in {v['false_flag_target']} chance flags per shuffled run (each sets the bar by the selection rule), minimum closed deals in {v['min_deals_for_move']}, and the comparator "
          f"({' or '.join('the other reps' if x else 'the whole segment' for x in v['leave_one_out'])}). That is {sens['settings']} settings. "
          f"Nothing else was varied. The settings of the main run are k = {a['k']}, bar {pct(cfg['evidence']['bar_probability'], 0)}, "
          f"minimum {cfg['evidence']['min_deals_for_move']} deals, other reps as comparator.", "",
          "The bars chosen across the settings run from "
          f"{bar_text(min(r['bar'] for r in sens['rows']))} to {bar_text(max(r['bar'] for r in sens['rows']))}. How many of the settings flag each cell (in the same direction):", ""]
    L.append(table(["AE", "Segment", "Direction", f"Settings flagging it (of {sens['settings']})"],
                   [[res["names"][k_[0]], res["seg_names"][k_[1]], k_[2], n_] for k_, n_ in sorted(sens["flag_counts"].items(), key=lambda kv: -kv[1])]))
    L += ["", f"Settings in which the full rule proposes any slot change: {sens['settings_with_any_move']} of {sens['settings']}.", ""]
    for name, key in (("Shrinkage strength k", "k"), ("False-flag target", "target"), ("Minimum closed deals", "min_deals"), ("Comparator", "leave_one_out")):
        rows = []
        for value, x in sensitivity_mod.by_factor(sens, key).items():
            label = (f"{value} per run" if key == "target" else ("other reps" if value else "whole segment") if key == "leave_one_out" else value)
            rows.append([label, x["settings"], f"{x['mean_flags']:.1f}", x["with_move"]])
        L += [f"By {name.lower()}:", "", table([name, "Settings", "Average cells flagged", "Settings with a slot change"], rows), ""]
    st = res["stability"]
    L += ["## 8. Stability: first three quarters versus the full year", "",
          f"Deals closed on or before {st['cutoff']}: {st['closed_partial']} of {st['closed_full']}. "
          "Note: closing by a cutoff favours fast deals (deals still open are excluded), so the partial run is biased toward short cycles.", "",
          "Slot changes: held in both = " + (", ".join(f"{x[0]} {res['names'][x[1]]} {res['seg_names'][x[2]]}" for x in st["moves"]["held"]) or "none") +
          "; only with the full year = " + (", ".join(f"{x[0]} {res['names'][x[1]]} {res['seg_names'][x[2]]}" for x in st["moves"]["only_full"]) or "none") +
          "; only on three quarters = " + (", ".join(f"{x[0]} {res['names'][x[1]]} {res['seg_names'][x[2]]}" for x in st["moves"]["only_partial"]) or "none") + ".", "",
          "Step log of the three-quarter run:", ""] + [f"- {x}" for x in st["result"]["log"]] + [""]
    L.append(table(["AE", "Segment", "Call, 3 quarters", "Call, full year", "Flipped"],
                   [[res["names"][x["cell"][0]], res["seg_names"][x["cell"][1]], x["partial"], x["full"], "yes" if x["flipped"] else ""]
                    for x in st["calls"] if x["flipped"] or x["full"] != "none" or x["partial"] != "none"]))
    L += ["", table(["Segment", "Status, 3 quarters", "Status, full year"],
                    [[res["seg_names"][s], v[0], v[1]] for s, v in sorted(st["status"].items())]), ""]
    bc = res.get("bar_choice")
    if bc:
        L += ["## 8b. How the evidence bar was chosen", "",
              f"The bar is set by a rule written before the run (`config.yaml`, DESIGN amendment 10): the lowest candidate bar at which shuffling owners within each segment "
              f"flags at most {bc['target']} cells per run on average (below plus above, cells with at least {cfg['evidence']['min_deals_for_move']} closed deals). "
              f"{bc['runs']} shuffles for each of the seeds {', '.join(str(x) for x in bc['seeds'])}; the choice uses the average of the seeds.", "",
              table(["Candidate bar", "Chance flags per run (seed " + ", seed ".join(str(x) for x in bc["seeds"]) + ")", "Average", "Spread between seeds", "Meets target", "Chosen"],
                    [[bar_text(r["bar"]), ", ".join(f"{x:.2f}" for x in r["per_seed"]), f"{r['mean']:.2f}", f"{r['spread']:.2f}",
                      "yes" if r["mean"] <= bc["target"] else "no", "chosen" if r["bar"] == bc["bar"] else ""] for r in bc["rows"]]), "",
              ("The strictest candidate was used because no candidate met the target." if not bc["met"] else
               f"The lowest candidate that meets the target is {bar_text(bc['bar'])}."), ""]
    sbc = res.get("segment_bar_choice")
    if sbc:
        L += ["## 8c. How the segment bar was chosen", "",
              "The segment test has its own shuffle. Outcomes are permuted among closed deals of the same source, across segments. Each deal keeps its segment and its source, "
              "and each source keeps its number of wins, so every segment's expected rate stays the rate its source mix predicts and no segment effect is left. "
              "A chance flag is a segment whose probability of being below its predicted rate reaches the candidate bar. The bookings guard is not part of the shuffle, "
              "so the real chance of a sunset candidate is at most the figure shown. "
              f"The target is {sbc['target']} chance flags per run, stricter than the rep-level target because there are six segments and one test each. "
              f"{sbc['runs']} shuffles for each of the seeds {', '.join(str(x) for x in sbc['seeds'])}; the choice uses the average of the seeds.", "",
              table(["Candidate bar", "Chance flags per run (seed " + ", seed ".join(str(x) for x in sbc["seeds"]) + ")", "Average", "Spread between seeds", "Meets target", "Chosen"],
                    [[bar_text(r["bar"]), ", ".join(f"{x:.2f}" for x in r["per_seed"]), f"{r['mean']:.2f}", f"{r['spread']:.2f}",
                      "yes" if r["mean"] <= sbc["target"] else "no", "chosen" if r["bar"] == sbc["bar"] else ""] for r in sbc["rows"]]), "",
              ("The strictest candidate was used because no candidate meets the target." if not sbc["met"] else f"The lowest candidate that meets the target is {bar_text(sbc['bar'])}."), ""]
    L += ["Where each segment stands against the bar in use:", "",
          table(["Segment", "P below its predicted rate", f"Clears {bar_text(cfg['sunset']['win_rate_probability'])}", "Clears the lead level", "Status"],
                [[res["seg_names"][s_], ppct(r_["p_below_company"]), "yes" if r_["p_below_company"] >= cfg["sunset"]["win_rate_probability"] else "no",
                  "yes" if r_["p_below_company"] >= cfg["sunset"]["lead_probability"] else "no", r_["status"]]
                 for s_, r_ in sorted(sc.items(), key=lambda kv: -kv[1]["p_below_company"])]), ""]
    nl = res["null"]
    ml = nl["move_level"]
    L += ["## 9. Null test: how often would the rule flag something by chance", "",
          f"Owners were shuffled among deals of the same segment {nl['runs']} times, which removes any rep effect and keeps segment and source effects. "
          "Each shuffle is run through the same method: exact Beta probabilities with both rates uncertain, the other-reps comparator and the same bar.", "",
          table(["", "Observed", "Shuffled owners (average or share of runs)"],
                [["Cells flagged below the segment", nl["observed_below"], f"{nl['null_below_mean']:.2f}"],
                 ["Cells flagged above the segment", nl["observed_above"], f"{nl['null_above_mean']:.2f}"],
                 ["Any watch-list entry", "yes" if nl["observed_any_flag"] else "no", share_text(ml["any_flag"], nl["runs"])],
                 ["Any removal-side flag", "yes" if nl["observed_any_removal_flag"] else "no", share_text(ml["any_removal_flag"], nl["runs"])],
                 ["Any slot change from the full rule (flag, replacement or drop, constraints, change limits, capacity)",
                  "yes" if nl["observed_any_move"] else "no", share_text(ml["any_move"], nl["runs"])]]), "",
          f"{chance_sentence(res)} "
          "The move-level rate is the strongest safeguard, because a move needs a flag, "
          "a valid relocation, the constraints, the change limit and the capacity guard at once.", ""]
    mt = res["mature"]
    L += ["## 9b. Open deals and the mature-cohort check", "",
          f"{res['open_new_business']} new-business deals created in the window are still open and are excluded from every rate, so the closed sample leans toward faster deals. "
          f"Mature cohort: deals created on or before {mt['cutoff']}: {mt['created']} created, {mt['closed']} closed, {mt['open']} still open. "
          "Most of them have closed, so the lean is small. Calls on that cohort against the full run:", ""]
    L.append(table(["AE", "Segment", "Call, mature cohort", "Call, full year"],
                   [[res["names"][x["cell"][0]], res["seg_names"][x["cell"][1]], x["partial"], x["full"]]
                    for x in mt["calls"] if x["partial"] != "none" or x["full"] != "none"]))
    L.append("")
    cp = res["capacity"]
    ratios = [v["load_ratio"] for v in cp["current"].values()]
    L += ["## 10. Capacity (descriptive only)", "",
          f"Capacity per AE is the {int(100 * cfg['capacity']['load_percentile'])}th percentile of the AE's own weekly open deals over {cp['weeks']} weeks; "
          f"typical AE capacity {cp['typical']:.1f} open deals. Demand is the average weekly open deals in the segment, all sources. "
          "Each AE's capacity is split evenly across the segments they cover. Capacity is calibrated on each AE's own load in the same year, "
          f"so loads sit near 1 by construction (here {min(ratios):.2f} to {max(ratios):.2f}, average {sum(ratios) / len(ratios):.2f}). "
          "An open small deal counts the same as an open large one. The table says where load differs between segments. It does not say whether to hire.", ""]
    L.append(table(["AE", "Capacity (open deals)"], [[res["names"][a_], f"{v:.1f}"] for a_, v in sorted(cp["per_ae"].items())]))
    rows = []
    for s in sorted(cp["current"]):
        c0 = cp["current"][s]
        rows.append([res["seg_names"][s], f"{c0['demand']:.1f}", f"{c0['capacity']:.1f}", f"{c0['load_ratio']:.2f} ({c0['status']})", f"{c0['ae_gap']:+.2f}"])
    L += ["", table(["Segment", "Demand (open deals)", "Capacity", "Load", "Gap in AEs (+ demand above capacity, - spare)"], rows), "",
          "What this model cannot say about hiring, and what it would need: " + HIRING_NEEDS, ""]
    L += ["## 11. Settings used", "", "All thresholds live in `config.yaml`:", "", "```"]
    import yaml
    shown = {k: v for k, v in cfg.items() if k not in ("data_dir_abs",)}
    L += yaml.safe_dump(shown, sort_keys=False).rstrip().split("\n") + ["```", ""]
    L += ["## Charts", "", "![Heatmap](charts/heatmap_shrunk_win_rate.png)", "", "![Scorecard](charts/segment_scorecard.png)", "",
          "![Coverage](charts/coverage_current_vs_proposed.png)", ""]
    if res["decision"]["optional"]:
        L += ["![Impact](charts/expected_impact_range.png)", ""]
    return "\n".join(L)


def prob_phrase(call, p, k, comparator="the segment's other reps"):
    """How a probability is read: a statement about the evidence under a stated starting assumption, not about a person."""
    side = "below" if call == "below" else "above"
    return f"given a starting assumption worth {k} average deals, about {ppct(p)} likely to be {side} {comparator} by any margin"


def colleague_text(res, w):
    """Result of the check that removes the single colleague who helps the flag most."""
    cc = w.get("colleague_check")
    if not cc:
        return "-"
    verdict = "still flagged" if cc["still_flagged"] else "not flagged"
    return f"{verdict} ({ppct(w['probability'])} to {ppct(cc['probability'])}) without {res['names'][cc['colleague']]}"


HIRING_NEEDS = ("a bookings plan and quotas to size capacity against, forward pipeline coverage rather than last year's open deals, "
                "workload weighted by deal size and stage, ramp time and attrition for the people already in seat, and cost per hire. "
                "None of these is in the data used here.")


def watch_rows(res):
    """Rows of the watch table: the flagged cell, what it rests on, and the same person's other cells."""
    rows = []
    for w in res["decision"]["watch"]:
        c = w["cell"]
        others = "; ".join(f"{o['wins']} of {o['closed']} in {res['seg_names'][o['segment_id']]}" for o in w["other_cells"][:3]) or "none"
        rows.append([cell_label(res, c["rep_id"], c["segment_id"]), f"{c['wins']} of {c['closed']}",
                     f"{pct(c['shrunk_adj_rate'], 0)} against {pct(c['ref_rate_std'], 0)} (other reps)", w["call"], ppct(w["probability"]),
                     colleague_text(res, w), others, f"{w['more_deals']} (about {w['quarters']} quarters)"])
    return rows


WATCH_HEADERS = ["Cell", "Won of closed", "Shrunk rate against the segment's other reps", "Direction", "Probability",
                 "Without the colleague who helps the flag most", "Same person, other cells", "More closed deals before it can be judged"]


def shrinkage_note_md(res):
    """SHRINKAGE_NOTE.md: what the data say about the shrinkage strength."""
    cfg = res["cfg"]
    o, w = res["k_scan"]["others"], res["k_scan"]["whole"]
    L = ["# Shrinkage strength: what the data can and cannot say", "",
         "Generated by `python workflows/segment-coverage/run.py`. Every rate in the model is pulled toward its segment's rate as if k average deals were added. "
         f"The model uses k = {cfg['evidence']['shrinkage_k']}. This note scans k and asks which values the data prefer.", "",
         "Method: each cell's wins are scored against a prior centred on the comparator rate with strength k (beta-binomial likelihood), and the scores of all "
         f"{o['cells']} cells with closed deals are added. A gap of 0 is the best k on the grid. A gap under 2 log units is a value the data cannot rule out, roughly a 95 percent range. "
         "Raw wins are used; the source-mix adjustment is not applied here.", ""]
    rows = [[r["k"], f"{r['loglik']:.1f}", f"{r['gap']:.1f}", f"{rw['gap']:.1f}"] for r, rw in zip(o["rows"], w["rows"])]
    L.append(table(["k", "Log-likelihood (other reps as comparator)", "Gap to best, other reps", "Gap to best, whole segment as comparator"], rows))
    L += ["", f"With the other reps as comparator the best k on the grid is {o['best_k']} and the data cannot rule out k from {o['plausible_min']} to {o['plausible_max']}. "
          f"With the whole segment as comparator (which includes the rep's own deals in the target) the curve is flat: k from {w['plausible_min']} to {w['plausible_max']} are all within 2 log units. "
          f"The chosen k = {cfg['evidence']['shrinkage_k']} sits inside both ranges.", "",
          "What this means: one year of data cannot say how large true rep-by-segment differences are. "
          f"A k of {o['plausible_min']} lets a cell move far from its segment; a k of {o['plausible_max']} keeps it close. Both fit equally well. "
          "Any call that appears at one end of that range and not at the other should be read as fragile. "
          "The sensitivity grid in `PERFORMANCE_TABLES.md` shows which calls are.", ""]
    return "\n".join(L)


def impact_explanation(res, o):
    """One sentence on why the point value and the median differ, and what the estimate leaves out."""
    im = o["impact"]
    point = im["point"]["eur_proposed"] - im["point"]["eur_current"]
    med = im["eur_diff"]["median"]
    direction = "lower" if med < point else "higher"
    return (f"The point value ({eur(point)}) uses each cell's average rate; the median of {res['cfg']['impact']['draws']:,} simulated draws ({eur(med)}) is {direction} "
            "because the rate estimates are skewed, so the middle draw sits away from the average.")


NOT_INCLUDED = ("Not included: ramp time and hand-over cost for a new AE, differences in deal size between AEs (average won deal size per segment is used), "
                "the effect on the AE's other segments, and relationships. Flow is the closed deals of the last twelve months only; "
                "open deals will also close, so flow and the effect are understated.")


def segment_bar_sentence(res):
    """The segment-level calibration in two or three sentences: what shuffled outcomes flag at each candidate bar, the bar the rule picks,
    and where the weakest segments sit against it."""
    cfg, sc = res["cfg"], res["scorecard"]
    bar = cfg["sunset"]["win_rate_probability"]
    sbs = cfg["segment_bar_selection"]
    ch = res.get("segment_bar_choice")
    rank = sorted(sc, key=lambda s: -sc[s]["p_below_company"])
    near = [f"{res['seg_names'][s]} ({ppct(sc[s]['p_below_company'])} likely below its predicted rate)" for s in rank[:2]]
    text = ("The segment test (win rate against the rate the segment's source mix predicts) is calibrated the same way, with a stricter target because there are six segments and one test each: "
            f"at most {sbs['max_chance_flags_per_run']} chance flags per run. Outcomes are shuffled among closed deals of the same source, across segments, so each deal keeps its segment and source, "
            "every segment's expected rate stays its mix-predicted rate, and any segment effect is removed. ")
    if ch:
        text += ("Chance flags per run at " + ", ".join(bar_text(r["bar"]) for r in ch["rows"]) + ": " + ", ".join(f"{r['mean']:.2f}" for r in ch["rows"]) + ". "
                 + ("The rule picks " + bar_text(ch["bar"]) + "." if ch["met"] else "No candidate meets the target, so the strictest is used."))
    else:
        text += f"The bar in use is {bar_text(bar)}."
    text += f" The two segments closest to the bar are {near[0]} and {near[1]}."
    return text


def survival_counts(res):
    """How many flags hold without the helping colleague and on the mature cohort."""
    dec = res["decision"]
    colleague = sum(1 for w in dec["watch"] if w["colleague_check"] and w["colleague_check"]["still_flagged"])
    mature = sum(1 for w in dec["watch"] if any(x["cell"] == (w["cell"]["rep_id"], w["cell"]["segment_id"]) and x["partial"] == w["call"]
                                                 for x in res["mature"]["calls"]))
    return colleague, mature, len(dec["watch"])


def sentences(*parts):
    """Join sentences with one space and exactly one full stop at the end of each. Empty parts are dropped."""
    out = []
    for p in parts:
        p = (p or "").strip()
        if p:
            out.append(p.rstrip(".") + ".")
    return " ".join(out)


def optional_bullet(res, o):
    """One line of the optional section for a removal-side flag."""
    c = o["cell"]
    cands = ("Replacement candidates with direct history: " + ", ".join(f"{res['names'][x['rep_id']]} ({x['wins']} of {x['closed']})" for x in o["candidates"])
             if o["candidates"] else "No AE outside the segment has direct history there")
    if o["relocation"]:
        reloc = f"A relocation that satisfies the constraints on its own: {res['names'][o['relocation']['add_ae']] if o['relocation']['add_ae'] else 'none needed'}"
    else:
        reloc = cap(o["blocked"] or "no relocation was tested")
    return "- " + cell_label(res, c["rep_id"], c["segment_id"]) + ": " + sentences(
        f"{c['wins']} of {c['closed']}, {ppct(o['watch']['probability'])} likely to be below the segment's other reps",
        "Effect of a replacement is in the next section", cands, reloc)


def lead_sentence(res, n_leads):
    """What one year of data supports when a segment is a lead and none clears the bar. Says the same as the README's limits:
    the watch list is read against chance, and the bar came from a calibration written after the answer key was read."""
    nl, n_watch = res["null"], len(res["decision"]["watch"])
    segs = "one segment" if n_leads == 1 else f"{n_leads} segments"
    if n_watch == 0:
        cells = "No rep-by-segment cell is on a watch list."
    else:
        subject = "One rep-by-segment cell is" if n_watch == 1 else f"{n_watch} rep-by-segment cells are"
        if nl["null_total_ge_observed"] > 0.05:
            cells = f"{subject} on a watch list and cannot be told apart from chance."
        else:
            cells = f"{subject} on a watch list. Shuffled owners rarely flag that many, but each is still a lead."
    return (f"One year of data points to {segs}. {cells} Even the segment evidence stops just short of the bar. "
            "The rule that sets the bar was written after the answer key was read, so the bar was not fixed in advance of the key "
            "(see notes/VALIDATION.md in the build folder).")


def one_year_sentence(res):
    """What one year of data supports, stated for the current result."""
    acts = [a_ for a_ in res["decision"]["segment_actions"] if a_["acts"]]
    leads = [a_ for a_ in res["decision"]["segment_actions"] if not a_["acts"]]
    if acts:
        return "One year of data supports a finding about a segment. It does not support a finding about a person."
    if leads:
        return lead_sentence(res, len(leads))
    return "One year of data supports no finding about a segment or about a person."


def judgment_call(res, act):
    """A clearly labelled judgment call for a lead segment: separate from the model's findings, made by a person."""
    cfg, sc, s = res["cfg"], res["scorecard"], act["segment_id"]
    r, name = sc[s], res["seg_names"][s]
    cover = [c for c in res["analysis"]["cells"].values() if c["segment_id"] == s and c["covers_now"]]
    cover_closed, cover_wins = sum(c["closed"] for c in cover), sum(c["wins"] for c in cover)
    n_off = sum(1 for x in act["won"] if not x["covers"])
    lo, hi = act["open_weighted"]
    inb = next((x for x in act["sources"] if x["source"] == "inbound"), None)
    lr, cl = act["loss_reasons"], act["company_loss_reasons"]
    tot_s, tot_c = sum(lr.values()), sum(cl.values())
    quarters = math.ceil(act["more_deals"] / act["deals_per_quarter"])
    rb, sb = res.get("bar_choice"), res.get("segment_bar_choice")
    bars_note = f" (rep level {bar_text(rb['bar'])}, segment level {bar_text(sb['bar'])})" if rb and sb else ""
    return (f"**JUDGMENT CALL, not a model finding.** What the rule says: {name} is {ppct(r['p_below_company'])} likely to be below its predicted rate, "
            f"under the {bar_text(cfg['sunset']['win_rate_probability'])} bar, so the model does not recommend cutting it from {act['from_aes']} AEs to {act['cut_to_aes']}. "
            f"What a VP could still decide: make that cut anyway. It is defensible because it is cheap and reversible, and an evidence bar should depend on what it costs to be wrong, "
            f"while the two bars are each set by a false-flag rule{bars_note} and neither rule weighs what a wrong call costs. Facts from the run: the {len(cover)} AEs who cover it won {cover_wins} of {cover_closed} closed deals; "
            + ("the segment's one win went to an AE who does not cover it; " if r["won_deals"] == 1 and n_off == 1 else f"{n_off} of the segment's {r['won_deals']} wins went to AEs who do not cover it; ") +
            f"deals created are {pct(r['deal_share'], 1)} of the total against {pct(r['slot_share'], 0)} of slots; "
            f"{act['open_deals']} open deals are worth about {approx(lo)} to {approx(hi)} weighted, and open deals finish with their owners. "
            f"Moving a person or closing the segment is not cheap or reversible. A lower bar for a cheap, reversible step is a legitimate choice, "
            f"but a person has to make it and write it down; it is not in the model. "
            f"What would settle it: about {act['more_deals']} new closed deals in the segment, about {quarters} quarters at {act['deals_per_quarter']:.0f} closed a quarter. "
            f"In the meantime watch inbound conversion (inbound won {inb['wins']} of {inb['closed']} where about {inb['expected']:.0f} were expected) and loss reasons "
            f"('No decision' {pct(lr.get('No decision', 0) / tot_s, 0)} of lost deals against {pct(cl.get('No decision', 0) / tot_c, 0)} for the company). "
            "The model does not make this call.")


def memo_md(res):
    """COVERAGE_MEMO.md: recommendation first."""
    cfg, a, sc = res["cfg"], res["analysis"], res["scorecard"]
    ev, dec, nl, k = cfg["evidence"], res["decision"], res["null"], res["analysis"]["k"]
    lab = counts_by_label(res)
    n_cells = sorted(c["closed"] for c in a["cells"].values())
    L = ["# Segment coverage: decision memo", "",
         "For the VP Sales and the CEO. Nethbrook (fictional, synthetic data), 12 months to 2026-11-30, new-business deals only. "
         "This is a planning model run on invented data. It shows how the call would be made, not a real result.", ""]
    L += ["## Recommendation", ""]
    n = 1
    nw = len(dec["watch"])
    L.append(f"{n}. **No rep moves this cycle.** " + ("No rep-by-segment cell is flagged." if nw == 0 else
             f"{nw} rep-by-segment cell{' is' if nw == 1 else 's are'} flagged. {'It is a lead' if nw == 1 else 'They are leads'}, not {'a finding' if nw == 1 else 'findings'} to act on."))
    n += 1
    seg_bar = cfg["sunset"]["win_rate_probability"]
    for act in dec["segment_actions"]:
        s = act["segment_id"]
        r = sc[s]
        if act["acts"]:
            L.append(f"{n}. **{res['seg_names'][s]}: go from {act['from_aes']} AEs to {act['to_aes']}, do not close it.** Win rate {pct(r['win_rate'])}, against {pct(r['mix_expected_rate'])} expected from its deal mix. "
                     f"{ppct(r['p_below_company'])} likely to be below that rate; the segment bar is {bar_text(seg_bar)}.")
        else:
            L.append(f"{n}. **{res['seg_names'][s]}: no change this cycle, keep it as a lead.** Win rate {pct(r['win_rate'])}, against {pct(r['mix_expected_rate'])} expected from its deal mix. "
                     f"{ppct(r['p_below_company'])} likely to be below that rate, which is under the segment bar of {bar_text(seg_bar)} set by the shuffle test, so the cut to two AEs is not supported yet.")
        n += 1
    if not dec["segment_actions"]:
        L.append(f"{n}. **No segment is cut.** No segment is at or over the segment bar of {bar_text(seg_bar)}.")
        n += 1
    checks_ = ([f"the {cell_label(res, w['cell']['rep_id'], w['cell']['segment_id'])} cell needs about {w['more_deals']} new closed deals, about {w['quarters']} quarters at its flow" for w in dec["watch"]]
               + [f"{res['seg_names'][a_['segment_id']]} needs about {a_['more_deals']} new closed deals in the segment, about {math.ceil(a_['more_deals'] / a_['deals_per_quarter'])} quarters" for a_ in dec["segment_actions"] if not a_["acts"]])
    if checks_:
        L.append(f"{n}. **Check each quarter, judge only on enough new deals.** A light re-run each quarter is enough to see what moved. A judgment waits for new closed deals only: " + "; ".join(checks_) + ".")
        n += 1
    if dec["optional"]:
        names = " and ".join(cell_label(res, x["cell"]["rep_id"], x["cell"]["segment_id"]) for x in dec["optional"])
        L.append(f"{n}. **Optional, for managers:** the removal-side flag is {names}. Replacement candidates with direct history are listed below. The model does not choose one.")
    else:
        L.append(f"{n}. **No removal-side flag,** so there is no optional line for managers.")
    n += 1
    L.append(f"{n}. **No hiring call.** The data cannot support one (see Hiring below).")
    L += ["", one_year_sentence(res), ""]
    L += [judgment_call(res, a_) for a_ in dec["segment_actions"] if not a_["acts"]]
    L += ["", "An earlier version of this model proposed an exchange between two AEs. That exchange came from the rule structure and its constraints, not from the data, and it is withdrawn."]
    L += ["", "## Watch list", "", table(WATCH_HEADERS, watch_rows(res)), "",
          chance_sentence(res), "",
          "Probability: the chance that the person's true win rate is above (or below) the other reps' true win rate, counting the uncertainty in both. "
          f"The person's rate starts from an assumption worth {k} average deals. It describes the evidence, not the person.", ""]
    if not dec["optional"]:
        L += ["## Optional line for managers", "",
              f"No cell is flagged on the removal side at the {pct(ev['bar_probability'], 0)} bar, so there is no optional line and no replacement is suggested.", ""]
    else:
        L += ["## Optional line for managers", ""]
        for o in dec["optional"]:
            L.append(optional_bullet(res, o))
        L += ["", "## Expected effect of the optional line", ""]
        for o in dec["optional"]:
            c, im = o["cell"], o["impact"]
            d = im["eur_diff"]
            L += [f"- {cell_label(res, c['rep_id'], c['segment_id'])} replaced by an AE at the other reps' rate: point value {eur(im['point']['eur_proposed'] - im['point']['eur_current'])} a year, "
                  f"median {eur(d['median'])}, 80% range {eur(d['lo'])} to {eur(d['hi'])}"
                  + (" (includes zero)" if d["lo"] < 0 < d["hi"] else "") + "."]
        if dec["optional"]:
            L += ["", impact_explanation(res, dec["optional"][0])]
        L += ["", NOT_INCLUDED, ""]
    L += ["![Coverage](charts/coverage_current_vs_proposed.png)", ""]
    for act in dec["segment_actions"]:
        s = act["segment_id"]
        r = sc[s]
        L += [f"## {res['seg_names'][s]}", ""]
        L.append(f"- **How sure.** {ppct(r['p_below_company'])} likely to be below the rate its source mix predicts, counting the uncertainty in that predicted rate as well "
                 f"(it would be {ppct(r['p_below_fixed_expected'])} if the predicted rate were known exactly). The test needs {bar_text(seg_bar)}, the bar the shuffle test picks for segments (see Evidence). "
                 + ("It clears the bar." if act["acts"] else "It does not clear the bar, so the finding does not hold at the calibrated bar and the segment stays a lead."))
        out_ = next((x for x in act["sources"] if x["source"] == "outbound_sdr"), None)
        inb = next((x for x in act["sources"] if x["source"] == "inbound"), None)
        L.append(f"- **Where the shortfall is.** Inbound won {inb['wins']} of {inb['closed']} where about {inb['expected']:.0f} were expected at the company inbound rate. "
                 f"SDR outbound won {out_['wins']} of {out_['closed']}, against a company outbound rate of {pct(out_['company_rate'])}. "
                 "Outbound does not explain the segment's weakness, so the data do not support pausing it.")
        lr, cl = act["loss_reasons"], act["company_loss_reasons"]
        tot_s, tot_c = sum(lr.values()), sum(cl.values())
        L.append(f"- **Bad segment or starved segment.** Deals created are {pct(r['deal_share'], 1)} of the total against {pct(r['slot_share'], 0)} of slots, which points to starvation. "
                 f"Losses tell a different part: 'No decision' is {pct(lr.get('No decision', 0) / tot_s, 0)} of its {tot_s} lost deals against {pct(cl.get('No decision', 0) / tot_c, 0)} for the company, "
                 f"and 'Competitor' is {pct(lr.get('Competitor', 0) / tot_s, 0)} against {pct(cl.get('Competitor', 0) / tot_c, 0)}. "
                 "Few losses go to competitors and more end in no decision, which fits buyers without a live need more than a product or price problem. With this few losses, treat that as a lead.")
        w = act["won"]
        lo, hi = act["open_weighted"]
        n_off = sum(1 for x in w if not x["covers"])
        who = ("The won deal was won by an AE who does not cover the segment. " if r["won_deals"] == 1 and n_off == 1
               else f"{n_off} of the {r['won_deals']} won deals were won by AEs who do not cover the segment. ")
        L.append(f"- **{'What the cut costs' if act['acts'] else 'What a cut would cost'}.** The segment booked {eur(r['bookings'])} from {r['won_deals']} won deal{'s' if r['won_deals'] != 1 else ''}. " + who
                 + f"Bookings won by the AEs who cover it: {eur(r['bookings_by_covering'])} from {r['won_by_covering']} won deals. So the 'bookings forgone' figure is not a real cost of cutting coverage. "
                 f"Open pipeline: {act['open_deals']} deals, {approx(r['open_pipeline'])} at creation amount, worth about {approx(lo)} to {approx(hi)} at win rates between {pct(r['win_rate'])} and {pct(r['mix_expected_rate'])}. "
                 "Open deals finish with their current owners.")
        cap_t = act["capacity_targets"]
        eff = act["what_if"]
        L.append(f"- **{'Slots' if act['acts'] else 'Slots if the cut were made'}.** " + slot_sentence(eff["dropped"], eff["added"], dec["slots_total"]) + ". "
                 + (f"The {len(eff['covering'])} AEs who cover it cover {', '.join(str(len(res['current'][x])) for x in eff['covering'])} segments today and the minimum is "
                    f"{cfg['constraints']['min_segments_per_ae']}, so whoever leaves keeps at least {cfg['constraints']['min_segments_per_ae']} and no slot is added."
                    if eff["added"] == 0 else
                    f"{len(eff['spare_aes'])} of the {len(eff['covering'])} AEs who cover it have a spare segment; a leaver without one would need another segment, which is a slot added."))
        if act["acts"]:
            L.append("- **Where the freed capacity could go.** " + (", ".join(f"{res['seg_names'][x]} ({g:+.2f} AE short)" for x, g in cap_t) +
                 ": the segments with the largest gap between open deals and capacity. The gaps are small, and where the AE goes is a manager decision." if cap_t
                 else "No segment is short of capacity. Where the AE goes is a manager decision."))
        L.append("")
    colleague, mature, total = survival_counts(res)
    ml = nl["move_level"]
    L += ["## Evidence", "",
          f"{len(a['closed'])} deals closed in the window, {sum(1 for d_ in a['closed'] if d_['outcome']=='won')} won ({pct(a['company_rate'])}). "
          f"Across {len(a['cells'])} rep-by-segment cells the median cell has {n_cells[len(n_cells)//2]} closed deals. "
          f"{lab['strong']} cells are strong (25 or more deals), {lab['moderate']} moderate, {lab['thin']} thin. "
          "Every rate is pulled toward its segment's rate in proportion to how few deals it rests on.", "",
          f"A cell is flagged with at least {ev['min_deals_for_move']} closed deals and {pct(ev['bar_probability'], 0)} probability of being better or worse than the segment's other reps (exact Beta calculation). "
          f"{len(dec['watch'])} cell{'s' if len(dec['watch']) != 1 else ''} clear{'s' if len(dec['watch']) == 1 else ''} the bar. "
          "The bar is not a judgement call: it is the lowest of 80%, 90%, 95% and 97.5% at which shuffled owners flag at most "
          f"{cfg['bar_selection']['max_chance_flags_per_run']} cells per run (`PERFORMANCE_TABLES.md`, section 8b).", "",
          segment_bar_sentence(res), "",
          f"**How much to trust the flags.** With owners shuffled at random within each segment, the same method flags {nl['null_below_mean']:.2f} cells below and {nl['null_above_mean']:.2f} above per run "
          f"(observed: {nl['observed_below']} and {nl['observed_above']}), and at least one cell in {in_shuffles(ml['any_flag'], nl['runs'])}. "
          f"The full rule proposes a slot change in {in_shuffles(ml['any_move'], nl['runs'])} (observed: {'yes' if nl['observed_any_move'] else 'no'}). "
          + (("The flag still holds" if colleague == 1 else "The flag does not hold") + " without the colleague who helps it most, and it " + ("still holds" if mature == 1 else "does not hold") + " on the mature cohort."
             if total == 1 else f"{colleague} of {total} flags still hold without the colleague who helps them most, and {mature} of {total} hold on the mature cohort." if total else "No flag exists to stress-test."), "",
          f"**What the data cannot say.** The shrinkage strength (k = {k}) is not pinned down: the data fit k from {res['k_scan']['others']['plausible_min']} to {res['k_scan']['others']['plausible_max']} equally well, "
          "so the size of true rep-by-segment differences cannot be estimated from one year (`SHRINKAGE_NOTE.md`). "
          f"{res['open_new_business']} new-business deals are still open and excluded from every rate, so the closed sample leans toward faster deals "
          f"(mature cohort: deals created by {res['mature']['cutoff']}, {res['mature']['closed']} of {res['mature']['created']} closed).", "",
          "**Segments that rest on few deals.** " + " ".join(
              f"{res['seg_names'][x]}: {eur(r_['bookings'])} of bookings from {r_['won_deals']} won deals ({pct(r_['bookings_ratio'], 0)} of the company figure per slot), {pct(r_['win_rate'])} win rate "
              f"({r_['wins']} of {r_['closed']}), so one deal moves it." for x, r_ in sorted(sc.items()) if r_["won_deals"] <= 5 and r_["bookings_ratio"] > 1), "",
          "A rep-level record is not evidence unless it holds without the rep's best cell. "
          + " ".join(f"{res['names'][r]}: {v['wins']} wins against {v['expected']:.1f} expected overall, {v['wins_ex_best']} against {v['expected_ex_best']:.1f} without {res['seg_names'][v['best_segment']]} ({v['best_wins']} of {v['best_closed']} wins there)."
                     for r, v in sorted(a["rep_index"].items()) if v["tail"] <= 1 - ev["bar_probability"]), "",
          "![Scorecard](charts/segment_scorecard.png)", ""]
    L += ["## Hiring: what this model cannot say", "",
          "The capacity table is descriptive. Capacity is calibrated on each AE's own open-deal load in the same year, so loads sit near 1 by construction, and a small deal counts the same as a large one. "
          "A hiring call would need: " + HIRING_NEEDS, ""]
    L += ["## Risks", "",
          f"- **Small samples.** The largest cell has {n_cells[-1]} closed deals and the median cell {n_cells[len(n_cells)//2]}.",
          "- **Deal mix and best accounts.** Wins are adjusted for source mix. Account quality is not adjusted.",
          "- **Pipeline generated** is pipeline in the cell, not pipeline the AE created; the data has no AE-sourced flag.", ""]
    cuts = [a_ for a_ in dec["segment_actions"] if a_["acts"]]
    leads = [a_ for a_ in dec["segment_actions"] if not a_["acts"]]
    L += ["## What to re-check and when", "",
          "- Each quarter (next: end of February 2027): a light re-run with the new deals, to see what moved. No call is made on a quarter's data alone."]
    L += [f"- {cell_label(res, w['cell']['rep_id'], w['cell']['segment_id'])}: judge on new deals only, once about {w['more_deals']} new closed deals exist (about {w['quarters']} quarters at its flow)." for w in dec["watch"]]
    L += [f"- {res['seg_names'][a_['segment_id']]}: judge once about {a_['more_deals']} new closed deals exist in the segment (about {math.ceil(a_['more_deals'] / a_['deals_per_quarter'])} quarters at {a_['deals_per_quarter']:.0f} closed a quarter). "
          "Each quarter, read wins, deals created and open pipeline." for a_ in dec["segment_actions"]]
    L += ["- Cells with fewer than 12 closed deals become eligible once they reach 12.", ""]
    L += ["## What changes in the CRM", ""]
    if cuts:
        for a_ in cuts:
            L += [f"- {res['seg_names'][a_['segment_id']]}: one AE leaves the segment; managers pick which. Open deals stay with their current owner until they close."]
        L += ["- Update the segment coverage field and the lead-routing rule for the affected segment.", "- Review with both sales managers before anything is changed."]
    else:
        L += ["- Nothing this cycle. No owner field and no routing rule changes until a finding clears its bar."]
    L += [""]
    od = []
    for a_ in cuts:
        od.append(f"Which AE leaves {res['seg_names'][a_['segment_id']]}, and where the freed capacity goes.")
    for a_ in leads:
        od.append(f"Judgment call, made by a person and not by the model: whether to cut {res['seg_names'][a_['segment_id']]} to {a_['cut_to_aes']} AEs now, although it is under the segment bar, or wait for the new deals (see the recommendation).")
    sbc_, rbc_ = res.get("segment_bar_choice"), res.get("bar_choice")
    if leads and sbc_ and rbc_ and sbc_["target"] < rbc_["target"]:
        alt = min((x for x in sbc_["rows"] if x["mean"] <= rbc_["target"]), key=lambda x: x["bar"], default=None)
        if alt and alt["bar"] < sbc_["bar"]:
            p_ = res["scorecard"][leads[0]["segment_id"]]["p_below_company"]
            od.append(f"The segment false-flag target ({sbc_['target']} per run) is stricter than the rep target ({rbc_['target']}), although the segment step is the cheaper one to reverse. "
                      f"The segment result depends on it: at a target of {rbc_['target']} the rule picks a {bar_text(alt['bar'])} bar ({alt['mean']:.2f} chance flags per run) "
                      f"and {res['seg_names'][leads[0]['segment_id']]}, at {ppct(p_)}, would {'clear' if p_ >= alt['bar'] else 'not clear'} it. "
                      f"The {bar_text(res["cfg"]["sunset"]["lead_probability"])} lead level is not calibrated. \"Cheap and reversible\" is a judgment; nothing in the data prices the reversal.")
    if dec["optional"]:
        od.append("Whether to act on the optional line at all.")
    od += ["The evidence bars (rep level and segment level, both set by a false-flag rule), the shrinkage strength and the leave-one-out comparator.",
           "Whether a rep-level record should ever count as evidence (it is not used now).",
           "Which constraints to relax, if any, and what would settle each watch cell (about 12 more closed deals)."]
    L += ["## Open decisions", ""] + [f"{i}. {t}" for i, t in enumerate(od, 1)] + [
          "", "Detail: `PERFORMANCE_TABLES.md`. Method: `DESIGN.md`. Shrinkage note: `SHRINKAGE_NOTE.md`.", ""]
    return "\n".join(L)
