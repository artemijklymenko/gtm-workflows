"""Compare the build's findings with the planted behaviours. Writes VALIDATION.md.

Run: python forecast-and-pipeline/validate.py
The planted values below are copied by hand from data/PLANTED_PATTERNS.md (the answer key), which was opened only
after the build was committed. Everything labelled "this build" is computed here with the library code.
"""
import copy
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from forecastlib.backtest import snapshots_in_quarter  # noqa: E402
from forecastlib.behaviour import push_rate_by_rep, wins_never_in_commit  # noqa: E402
from forecastlib.config import REPO_ROOT, load_config  # noqa: E402
from forecastlib.engine import Engine  # noqa: E402
from forecastlib.forecast import deals_due_in_quarter  # noqa: E402
from forecastlib.loader import cutoff_ts, load_data  # noqa: E402
from forecastlib.outcomes import won_in_quarter  # noqa: E402
from forecastlib.pushes import push_counts, push_rate_by_weeks  # noqa: E402
from forecastlib.quarters import parse_quarter, quarter_bounds, quarter_of  # noqa: E402
from forecastlib.reports import eur, p0, p1, table  # noqa: E402
from forecastlib.stages import completed_stays, lookup_typical, typical_table  # noqa: E402
from forecastlib.warning import build_all_units, precision_recall  # noqa: E402

FIRST_BUILD_COMMIT = "7fcd630"      # last commit before the answer key was opened


def new_business_closed(data):
    """In-window, non-expansion deals that closed (the group the answer key uses for win rates)."""
    return {k: d for k, d in data.deals.items()
            if d["cohort"] == "in_window" and d["source"] != "expansion" and d["outcome"] != "open"}


def slippage(data, engine):
    """Pattern 1."""
    pushes = engine.pushes
    counts = push_counts(pushes)
    closed = new_business_closed(data)
    pushed = [d for k, d in closed.items() if counts.get(k)]
    never = [d for k, d in closed.items() if not counts.get(k)]
    win = lambda ds: sum(d["outcome"] == "won" for d in ds) / len(ds)
    last28 = [p for p in pushes if (quarter_bounds(*quarter_of(p["from_date"]))[1] - p["from_date"]).days < 28]
    shifts = []
    for p in last28:
        if p["left_quarter"]:
            y, q = quarter_of(p["from_date"])
            nxt = (y + 1, 1) if q == 4 else (y, q + 1)
            shifts.append((p["to_date"] - quarter_bounds(*nxt)[0]).days)
    pooled = push_rate_by_weeks({d: s for d, s in data.snapshots.items() if d != data.current_date}, pushes)
    rate = lambda ws: sum(pooled[w]["pushes"] for w in ws) / sum(pooled[w]["observations"] for w in ws)
    return {"closed": len(closed), "pushed": len(pushed), "never": len(never), "share": len(pushed) / len(closed),
            "win_pushed": win(pushed), "win_never": win(never), "last28": len(last28) / len(pushes), "shifts": shifts,
            "shift_in_range": sum(1 for x in shifts if 7 <= x <= 35) / len(shifts), "shift_median": median(shifts),
            "max_pushes": max(counts.values()), "rate_early": rate(range(13, 5, -1)), "rate_late": rate(range(4, 0, -1))}


def rep_behaviour(data, engine, as_of):
    """Pattern 2."""
    ever = defaultdict(set)
    for s in data.snapshot_dates:
        for k, r in data.snapshots[s].items():
            if r["category"] == "Commit":
                ever[k].add(s)
    closed = new_business_closed(data)
    groups = {"R10": [0, 0], "others": [0, 0]}
    for k in ever:
        if k in closed:
            g = "R10" if closed[k]["owner"] == "R10" else "others"
            groups[g][0] += 1
            groups[g][1] += closed[k]["outcome"] == "won"
    neg = defaultdict(lambda: [0, 0])
    for s in data.snapshot_dates:
        for k, r in data.snapshots[s].items():
            if r["stage"] == "Negotiation":
                o = data.deals[k]["owner"]
                neg[o][0] += 1
                neg[o][1] += r["category"] == "Commit"
    wins = wins_never_in_commit(data, as_of, date(2025, 12, 1))
    others = [v for r, v in wins.items() if r != "R07"]
    w = engine.weights(as_of)["reps"]
    return {"commit": groups, "neg": {o: v[1] / v[0] for o, v in sorted(neg.items())}, "wins": wins,
            "others_never": sum(v["never"] for v in others) / sum(v["wins"] for v in others),
            "push": push_rate_by_rep(data, engine.pushes, as_of),
            "factors": {r: {c: w[(r, c)] for c in ("Commit", "Best Case", "Pipeline")} for r in ("R07", "R10")}}


def pull_ins_by_owner(data, engine, quarters):
    """Euros won in a quarter by deals that were open on the first Monday but not due in the quarter, by owner."""
    out = Counter()
    for q in quarters:
        first = snapshots_in_quarter(data, q)[0]
        due = {d["deal_id"] for d in deals_due_in_quarter(data, first)[0]}
        cut = cutoff_ts(data, first)
        for k in data.snapshots[first]:
            d = data.deals[k]
            if k not in due and won_in_quarter(d, q) and d["closed_ts"] >= cut:
                out[d["owner"]] += d["amount"]
    return out


def stalled(data, cfg, as_of):
    """Pattern 3 at several multipliers."""
    end = datetime.combine(as_of, datetime.min.time()).replace(hour=23, minute=59, second=59)
    stays = completed_stays(data, end, cfg["stage_order"])
    table_ = typical_table(stays)
    closed = new_business_closed(data)
    worst = {}
    for s in stays:
        if s["deal_id"] in closed:
            d = closed[s["deal_id"]]
            t = lookup_typical(table_, s["stage"], d["size_band"], d["source"], cfg["stalled"]["min_stays_for_split"])[0]
            worst[s["deal_id"]] = max(worst.get(s["deal_id"], 0), s["days"] / t)
    cur = Engine(data, cfg).stalled(as_of)
    rows = {}
    for m in (2.0, 3.0, 5.0):
        f = [closed[k] for k, v in worst.items() if v > m]
        o = [d for k, d in closed.items() if worst.get(k, 0) <= m]
        rows[m] = {"closed_flagged": len(f), "win_flagged": sum(d["outcome"] == "won" for d in f) / len(f),
                   "closed_rest": len(o), "win_rest": sum(d["outcome"] == "won" for d in o) / len(o),
                   "open_flagged": sum(1 for r in cur if r["ratio"] > m), "open_total": len(cur)}
    return rows


def stalled_flag_quality(data, cfg, quarters):
    """Early-warning quality of the stalled flag alone, at multiplier 2.0 and 3.0."""
    out = {}
    for m in (2.0, 3.0):
        c = copy.deepcopy(cfg)
        c["stalled"]["multiplier"] = m
        units = build_all_units(Engine(data, c), quarters)
        out[m] = precision_recall(units, 4, flag="stalled")
    return out


def segments_and_sources(data, cfg):
    """Patterns 5 and 6."""
    nb = {k: d for k, d in data.deals.items() if d["cohort"] == "in_window" and d["source"] != "expansion"}
    seg = defaultdict(lambda: [0, 0])
    for d in nb.values():
        if d["outcome"] != "open":
            seg[d["segment"]][0] += 1
            seg[d["segment"]][1] += d["outcome"] == "won"
    others = [sum(v[0] for k, v in seg.items() if k != "HC_MM"), sum(v[1] for k, v in seg.items() if k != "HC_MM")]
    src = defaultdict(lambda: [0, 0, 0, 0, []])
    for d in nb.values():
        g = src[d["source"]]
        g[0] += 1
        g[1] += any(h[2] == "Qualified" for h in data.history[d["deal_id"]])
        g[4].append(d["amount"])
        if d["outcome"] != "open":
            g[2] += 1
            g[3] += d["outcome"] == "won"
    end = datetime(2026, 12, 1)
    stays = completed_stays(data, end, cfg["stage_order"])
    med = {s: v[0] for (s, b, x), v in typical_table(stays).items() if b is None}
    ratio = defaultdict(list)
    for s in stays:
        if s["forward"] and data.deals[s["deal_id"]]["cohort"] == "in_window":
            ratio[s["source"]].append(s["days"] / med[s["stage"]])
    return {"ratio_all": {k: median(v) for k, v in ratio.items()}, "hc_share": seg and sum(1 for d in nb.values() if d["segment"] == "HC_MM") / len(nb), "hc": seg["HC_MM"],
            "others": others, "src": {k: {"closed": v[2], "win": v[3] / v[2], "reach_q": v[1] / v[0], "amount": median(v[4]),
                                         "ratio": median(ratio[k]) if k in ratio else None} for k, v in sorted(src.items())}}


def floor_sensitivity(data, cfg, quarters):
    """Mean absolute error of methods 3a and 3 with the configured rep factor limits and with 0.1 to 3.0."""
    from forecastlib.backtest import run_backtest, summarize
    out = {}
    for name, lim in (("configured", (cfg["rep_calibration"]["factor_min"], cfg["rep_calibration"]["factor_max"])), ("wide", (0.1, 3.0))):
        c = copy.deepcopy(cfg)
        c["rep_calibration"].update(factor_min=lim[0], factor_max=lim[1])
        s = summarize(run_backtest(Engine(data, c), quarters, ("rep_cal", "rep_cal_risk")))
        out[name] = {m: s[m]["mape"] for m in s}
    return out


def build():
    """Compute everything and return the markdown text."""
    cfg = load_config()
    as_of = cfg["current_state_date"]
    data = load_data(str(REPO_ROOT / cfg["data_dir"]), as_of)
    engine = Engine(data, cfg)
    quarters = [parse_quarter(q) for q in cfg["backtest_quarters"]]
    S, B = slippage(data, engine), rep_behaviour(data, engine, as_of)
    P = pull_ins_by_owner(data, engine, quarters)
    ST, SQ, SS = stalled(data, cfg, as_of), stalled_flag_quality(data, cfg, quarters), segments_and_sources(data, cfg)
    FL = floor_sensitivity(data, cfg, quarters)
    cur_mult = cfg["stalled"]["multiplier"]
    pull_total = sum(P.values())
    f = B["factors"]
    L = [
        "# Validation against the answer key", "",
        f"The analysis was built, tested and committed (last commit before this file: `{FIRST_BUILD_COMMIT}`) without opening `data/PLANTED_PATTERNS.md`. "
        "That file was opened afterwards. This page compares what the reports show with what was planted. "
        "Planted values are copied by hand from the answer key. 'This build' numbers are computed by `python forecast-and-pipeline/validate.py` "
        "with the same library code that produces the reports.", "",
        "Verdicts: **found** (the reports show it, with numbers close to the planted ones), **partly** (shown, but weakly, late, or only after a change) "
        "and **missed** (the reports did not show it).", "",
        "## Summary", "",
        table(["Pattern", "Verdict", "One line"],
              [["1. Slippage (pushes cluster at quarter end, pushed deals win less)", "found", f"Pushed share {p1(S['share'])} against 28 percent planted; pushed deals won {p1(S['win_pushed'])} against 5.4 percent planted."],
               ["2. Rep forecast behaviour (R10 over-commits, R07 sandbags)", "partly", "The track record shows R10 clearly. R07's sandbagging was not visible in the first build and was added after validation. The calibration floor kept R10 under-corrected."],
               ["3. Stalled deals", "partly", f"The first build's 2.0x stalled rule carried no signal ({p1(ST[2.0]['win_flagged'])} against {p1(ST[2.0]['win_rest'])} win rate). Changed to {cur_mult}x after validation."],
               ["4. Rep x segment fit", "missed", "Not analysed. Out of scope for the forecast. Rep factors absorb part of it."],
               ["5. Weak segment (Healthcare MM)", "partly", "Shown in the first build as 10.0 percent because expansion deals were mixed in. Fixed after validation."],
               ["6. Source effects", "found", "Win rate by source, amount and stage time match the planted values."],
               ["7 to 10. Account fit, customer health, solution demand, quote exceptions", "not relevant", "Outside this project."]]), "",
        "## 1. Slippage", "",
        table(["Measure", "This build", "Planted"],
              [["Closed new-business deals with at least one push", f"{S['pushed']} of {S['closed']} ({p1(S['share'])})", "111 of 396, 28 percent"],
               ["Win rate, pushed deals", f"{p1(S['win_pushed'])} ({S['pushed']} deals)", "5.4 percent (111 deals)"],
               ["Win rate, never-pushed deals", f"{p1(S['win_never'])} ({S['never']} deals)", "18.9 percent (285 deals)"],
               ["Pushes that start from a date in the last 28 days of a quarter", p1(S["last28"]), "55 percent (32 percent if spread evenly)"],
               ["Push rate per deal-week, 13 to 6 weeks to go, against 4 to 1", f"{p1(S['rate_early'])} against {p1(S['rate_late'])}", "Base chance 4 percent; 85 percent inside the window. Not directly comparable: the planted chance is per deal, mine is per week."],
               ["Quarter-end pushes landing 7 to 35 days after the next quarter starts", f"{p0(S['shift_in_range'])} (median {S['shift_median']:.0f} days); the rest land outside that range, not investigated", "The planted quarter-end shift is 7 to 35 days"],
               ["Most pushes on one deal", S["max_pushes"], "At most 4"]]), "",
        "What the reports showed: `PIPELINE_HEALTH.md` has the push counts, the clustering at quarter end and the win rate by push count. "
        "The match on win rate is close once expansion deals are left out. The first build included them and showed 24.3 percent for never-pushed deals and 7.0 percent for pushed ones. "
        "That is a change made after validation (CHANGELOG 12): expansion deals win far more often and are pushed less, so they blur the comparison.", "",
        "What the build could not see: the key separates a real slip (odds multiplied by 0.15) from a catch-up push by an over-optimistic rep (0.5). "
        "A snapshot shows only that the date moved, so the two cannot be told apart. The shift into the next quarter (median "
        f"{S['shift_median']:.0f} days after it starts) is in the data but the build does not use it.", "",
        "## 2. Rep forecast behaviour", "",
        table(["Measure", "This build", "Planted"],
              [["R10 closed deals ever in Commit that won", f"{B['commit']['R10'][1]} of {B['commit']['R10'][0]} ({p0(B['commit']['R10'][1] / B['commit']['R10'][0])})", "10 percent (59 deals)"],
               ["Other reps, same measure", f"{B['commit']['others'][1]} of {B['commit']['others'][0]} ({p0(B['commit']['others'][1] / B['commit']['others'][0])})", "69 percent (102 deals)"],
               ["R10 Commit won in the same quarter (the build's own measure)", "4 of 67 (6 percent), team 51 of 148 (34 percent)", "Same direction"],
               ["Share of Negotiation snapshot rows in Commit, R10 / R07 / others", f"{p0(B['neg']['R10'])} / {p0(B['neg']['R07'])} / {p0(min(v for k, v in B['neg'].items() if k not in ('R10', 'R07')))} to {p0(max(v for k, v in B['neg'].items() if k not in ('R10', 'R07')))}", "88 percent / 4 percent / up to 41 percent"],
               ["R07 wins since 2025-12-01 never in Commit", f"{B['wins']['R07']['never']} of {B['wins']['R07']['wins']} ({p0(B['wins']['R07']['share'])})", "94 percent"],
               ["Other reps, same measure", p0(B["others_never"]), "21 percent"],
               ["Pushes per 100 deal-weeks, R10 / R07 / others", f"{B['push']['R10']['per_100']:.1f} / {B['push']['R07']['per_100']:.1f} / {min(v['per_100'] for k, v in B['push'].items() if k not in ('R10', 'R07')):.1f} to {max(v['per_100'] for k, v in B['push'].items() if k not in ('R10', 'R07')):.1f}", "R10 expects dates too early and gets pushed; R07 too late"]]), "",
        "What the build found: R10's Commit record (4 of 67) is the starkest line in the track record, and the rep calibration is built to act on it. "
        "The date habit shows up as R10 having by far the highest push rate and R07 the lowest.", "",
        "What it missed or did badly:", "",
        f"- **The calibration floor under-corrected R10.** Her Commit record is 6 percent against 34 for the team, a factor of about 0.17. The floor in `config.yaml` is 0.5, so her Commit deals are weighted at "
        f"{f['R10']['Commit']['factor']:.2f} times the team rate. With limits of 0.1 to 3.0 the backtest error of method 3 goes from {p1(FL['configured']['rep_cal_risk'])} to {p1(FL['wide']['rep_cal_risk'])} and of method 3a from {p1(FL['configured']['rep_cal'])} to {p1(FL['wide']['rep_cal'])}, "
        "so the evidence for a wider floor is mixed and the floor was left alone.",
        f"- **R07's sandbagging was invisible in the first build.** R07 has {f['R07']['Commit']['n']} Commit deals on record, below the minimum, so Commit calibration falls back to the team rate. "
        f"The Best Case factor did register it ({f['R07']['Best Case']['wins']} of {f['R07']['Best Case']['n']} Best Case deals won, factor {f['R07']['Best Case']['factor']:.2f}, which is the cap), but the review pack never said so. "
        "A sandbagger's wins mostly never pass through Commit, which no category track record can show. **Post-validation change:** the review pack now has a 'wins never in Commit' column and a note per rep, and a pushes-per-100-deal-weeks column. "
        "The design page listed pushes per rep as a check, and the first build did not deliver it.",
        "- Rep calibration cannot fix a sandbagger inside the forecast number the way it can for an over-committer: a deal that never reaches Commit is only counted if Best Case or Pipeline deals are included, which is method 3 only.", "",
        "Where the date habits show up in the forecast error: the key says R07's close dates are 120 to 145 percent of the true cycle, so her deals close before the date she gives. "
        f"Of the {eur(pull_total)} won across the three backtest quarters by deals that were open on the first Monday but not due that quarter, R07 accounts for {eur(P['R07'])} ({p0(P['R07'] / pull_total)}). "
        + ("That is the largest share of any rep. " if P["R07"] == max(P.values()) else "")
        + "It belongs to the under-forecast described in `BACKTEST.md`. The build reported the effect without tracing it to a rep.", "",
        "## 3. Stalled deals", "",
        table(["Measure", "This build, 2.0x rule (first build)", f"This build, {cur_mult}x rule (now)", "Planted (5x usual)"],
              [["Closed new-business deals with a stage longer than the multiple", f"{ST[2.0]['closed_flagged']}", f"{ST[cur_mult]['closed_flagged']}", "15"],
               ["Win rate of those deals", p1(ST[2.0]["win_flagged"]), p1(ST[cur_mult]["win_flagged"]), "6.7 percent"],
               ["Win rate of all other closed deals", p1(ST[2.0]["win_rest"]), p1(ST[cur_mult]["win_rest"]), "15.3 percent"],
               ["Open deals past the multiple on 2026-11-30", f"{ST[2.0]['open_flagged']} of {ST[2.0]['open_total']}", f"{ST[cur_mult]['open_flagged']} of {ST[cur_mult]['open_total']}", "37 of 236"],
               ["Stalled flag in the early warning, at least 4 weeks ahead: flagged / precision / recall / lift",
                f"{SQ[2.0]['flagged']} / {p0(SQ[2.0]['precision'])} / {p0(SQ[2.0]['recall'])} / {SQ[2.0]['lift']:.2f}",
                f"{SQ[cur_mult]['flagged']} / {p0(SQ[cur_mult]['precision'])} / {p0(SQ[cur_mult]['recall'])} / {SQ[cur_mult]['lift']:.2f}", "-"],
               ["Memo: at the planted 5.0x, on this build's typical times", "-", f"{ST[5.0]['closed_flagged']} closed, won {p1(ST[5.0]['win_flagged'])}, {ST[5.0]['open_flagged']} open", "15 closed, 6.7 percent, 37 open"]]), "",
        "The planted stall is 6 to 12 times the usual stage time. The first build called a deal stalled at 2.0 times the typical and so flagged almost a third of open deals. "
        "On closed deals that rule separated nothing: deals past 2.0 times won as often as the rest. That is a miss the build could have caught without the key, by testing the rule on closed deals. "
        f"**Post-validation change:** the multiplier is now {cur_mult}. It was picked as the lowest multiple at which closed deals past it won less than half as often as the rest "
        "(multiples from 2.0 to 6.0 in steps of 0.5 were tried on the closed deals; 3.0 is the first with a gap that large). The choice uses outcomes of closed deals, which the build had from the start, but it was made after reading the key, so it is not an independent test.", "",
        "## 4. Rep x segment fit", "",
        "Not analysed. The key plants a win multiplier and a cycle multiplier for each rep in each segment, strong in some and weak in others. The forecast build has no rep by segment view. "
        "The effect is part of why reps' category records differ, so the rep factors absorb some of it, but a rep who is strong in one segment and weak in another gets one factor. "
        "The planted structure suggests a factor per rep and segment, but cells hold 7 to 30 closed deals and the small-sample guard would send most of them to the team rate.", "",
        "## 5. Weak segment", "",
        table(["Measure", "This build", "Planted"],
              [["Healthcare MM share of new in-window deals", p1(SS["hc_share"]), "8.7 percent"],
               ["Healthcare MM win rate, new business only", f"{p1(SS['hc'][1] / SS['hc'][0])} ({SS['hc'][0]} closed)", "3.6 percent (28 closed)"],
               ["All other segments", p1(SS["others"][1] / SS["others"][0]), "15.8 percent"],
               ["First build's table (expansion deals included)", "10.0 percent on 30 resolved, level with Logistics Enterprise", "-"]]), "",
        "The first build mixed expansion deals into the segment win rates. That hid the size of the gap and put Healthcare MM level with Logistics Enterprise instead of clearly last. "
        "Expansion deals win about half the time, so a segment with two or three of them looks better than it is. The tables now leave expansion deals out of the segment and push-count win rates (CHANGELOG 12). "
        "The forecast was not affected: segment is not a forecast input.", "",
        "## 6. Source effects", "",
        table(["Source", "Win rate, this build", "Planted", "Reached Qualified", "Planted", "Median amount", "Planted", "Stage time vs all-source median", "Planted factor"],
              [[k, f"{p1(v['win'])} ({v['closed']})", {"inbound": "23.8% (193)", "outbound_sdr": "5.0% (161)", "partner": "12.8% (47)"}.get(k, "-"),
                p0(v["reach_q"]), {"inbound": "94%", "outbound_sdr": "74%", "partner": "89%"}.get(k, "-"), eur(v["amount"]),
                {"inbound": "EUR 20,544", "outbound_sdr": "EUR 24,000", "partner": "EUR 32,232"}.get(k, "-"),
                f"{v['ratio']:.2f}", {"inbound": "0.85", "outbound_sdr": "1.10", "partner": "1.45", "expansion": "0.55"}[k]] for k, v in SS["src"].items() if k != "expansion"]
             + [["expansion (not in the key's win table)", "-", "-", "-", "-", "-", "-", f"{SS['ratio_all']['expansion']:.2f}", "0.55"]]), "",
        "Found. The win rates and amounts equal the planted values. The stage-time ratios are close to the planted source factors, which is why the typical time is split by source. "
        "The share reaching Qualified differs by a few points because this build counts all new in-window deals, open ones included.", "",
        "## 7 to 10", "",
        "Account fit, customer health, solution demand and quote exceptions have no forecasting content. Not examined.", "",
        "## Misses, in one place", "",
        "1. The stalled rule at 2.0x was too loose to mean anything. Found by the key, fixable without it. Changed after validation.",
        "2. Sandbagging (R07) and date habits per rep were not reported. Added after validation.",
        "3. Expansion deals were mixed into win-rate tables. Changed after validation.",
        "4. The calibration floor held R10 at 0.5 times the team rate. Left as designed: the sensitivity run did not give a clear case for moving it.",
        "5. Rep by segment fit was not analysed.",
        "6. A real slip cannot be told from a catch-up push in snapshot data.",
        "7. The under-forecast from deals that close earlier than their date was reported but not traced to its main source, R07's late dates.", "",
        "## What was not tuned", "",
        "The forecast, the backtest method and the weights were not changed after reading the key. Methods 1, 2, 2b and 3a give the same numbers as before; method 3 and the early-warning figures changed only because the stalled multiplier changed (see CHANGELOG 12).", ""]
    return "\n".join(L)


def main():
    """Write VALIDATION.md next to this script."""
    text = build()
    (HERE / "VALIDATION.md").write_text(text, encoding="utf-8")
    print(f"wrote {HERE / 'VALIDATION.md'}")


if __name__ == "__main__":
    main()
