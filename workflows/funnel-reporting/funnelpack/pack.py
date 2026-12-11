"""Assemble the weekly pack. Every figure goes through Facts, and every number comes from the analysis modules."""
import datetime as dt

from . import changes, cohorts, cal, economics, freshness, funnel, leaks, metrics
from .dictionary import load_dictionary
from .facts import Facts, pct1, pct0, num, eur, days, ratio, months_, eur_day
from .load import STAGES, WON

THIN = "†"  # dagger


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return out


def mlabel(months):
    return cal.label(months[0]) if len(months) == 1 else "%s to %s" % (cal.label(months[0]), cal.label(months[-1]))


class Pack:
    def __init__(self, ds):
        self.ds = ds
        self.ctx = ds.ctx
        self.f = Facts()
        self.t = {}   # the tables, kept for the consistency checks and charts
        self.lines = []

    # -- helpers
    def fact(self, fid, raw, fmt, section):
        return self.f.show(fid, raw, fmt, section)

    def add(self, *ls):
        self.lines.extend(ls)

    # -- sections
    def header(self):
        ctx, ds = self.ctx, self.ds
        mature = ctx.mature
        n_mature = len(ctx.cohort(mature))
        S = "Header"
        self.add("# Weekly funnel pack, Monday %s" % ds.pack_date, "")
        expected = len(freshness.expected_mondays(ctx.cfg["window_start"], ds.fresh["latest_snapshot"]))
        self.add("Data as of %s. Weekly snapshots: %s of %s present, latest %s."
                 % (ctx.as_of, self.fact("snapshots", ds.fresh["snapshots"], num, S),
                    self.fact("snapshots_expected", expected, num, S), ds.fresh["latest_snapshot"]), "")
        self.add("Population: %s new-business deals created from %s to %s (inbound, outbound_sdr, partner). "
                 "%s expansion deals are left out of every rate. Pre-window and legacy rows are left out because the lost deals "
                 "before the window are missing."
                 % (self.fact("nb_deals", len(ctx.nb), num, S), ctx.cfg["window_start"], ctx.cfg["window_end"],
                    self.fact("expansion_deals", len(ctx.expansion), num, S)), "")
        self.add("Maturity age: %s. A creation month is mature when its last day plus %s is on or before %s. "
                 "Mature creation months: %s, %s deals."
                 % (self.fact("maturity_days", ctx.maturity_days, lambda x: "%d days" % x, S),
                    self.fact("maturity_days", ctx.maturity_days, lambda x: "%d days" % x, S), ctx.as_of,
                    mlabel(mature), self.fact("mature_deals", n_mature, num, S)), "")
        self.add("**Read this first.** Every win rate in this pack is computed on mature creation months only. "
                 "A cohort created last month has mostly not closed, so its win rate looks terrible and means nothing. "
                 "That is the most common mistake in funnel reporting. Section 3 shows the size of it on this data.", "")

    def headline(self):
        ctx = self.ctx
        S = "Headline"
        rows = changes.headline(ctx, self.ds.prior_snapshot)
        self.t["headline"] = rows
        (cs, ce), (ps, pe) = ctx.periods()
        cp = ctx.cohort_periods()
        self.add("## 1. Headline metrics", "")
        self.add("Date-anchored rows compare %s to %s with %s to %s. The win rate rows compare creation months %s with %s, "
                 "because only mature months may carry a win rate. A change is called only when both periods have at least %d deals, "
                 "the move is at least %d%% and it clears the noise test. Otherwise the pack says no clear change. "
                 "Both win rates count a deal that is still open as not won, so they are lower than a won over closed figure."
                 % (cs, ce, ps, pe, mlabel(cp[0]) if cp else "n/a", mlabel(cp[1]) if cp else "n/a",
                    ctx.cfg["change_guard"]["min_deals"], round(100 * ctx.cfg["change_guard"]["min_relative_change"])), "")
        fmts = {"count": num, "EUR": eur, "share": pct1, "days": days, "EUR per day": eur_day, "ratio": ratio}
        out = []
        for r in rows:
            fmt = fmts[r["unit"]]

            def val(x, tag):
                if x is None:
                    return "n/a"
                if hasattr(x, "value"):
                    x = x.value
                if isinstance(x, dict):
                    x = x["ratio"]
                return self.fact("h_%s_%s" % (r["key"], tag), x, fmt, S)
            cur, pri = val(r["current"], "cur"), val(r["prior"], "prior")
            if r["verdict"]:
                verdict = r["verdict"].text
                basis = "%s and %s deals" % (num(r["cur_n"]), num(r["prior_n"]))
                if r["key"] in ("win_rate_count", "win_rate_value") and cp:
                    basis += ", creation months %s and %s" % (mlabel(cp[0]), mlabel(cp[1]))
            else:
                verdict = "not tested"
                basis = r["note"]
            out.append([r["label"], cur, pri, verdict, basis])
        self.add(*table(["Metric", "This period", "Prior period", "Change", "Basis"], out))
        self.add("")
        vel = next(r for r in rows if r["key"] == "velocity")
        min_deals = ctx.cfg["change_guard"]["min_deals"]
        tested_quiet = [r for r in rows if r["key"] == "opps" and r["verdict"] and not r["verdict"].called]
        too_few = [r for r in rows if r["key"] in ("avg_deal", "cycle") and r["verdict"]
                   and min(r["cur_n"], r["prior_n"]) < min_deals]
        quiet_rest = [r for r in rows if r["key"] in ("avg_deal", "cycle") and r["verdict"] and r not in too_few
                      and not r["verdict"].called]
        if vel["current"] and vel["prior"]:
            self.add("Sales velocity rose %s-fold (%s to %s) while none of its four inputs shows a called change. Win rate is held at one "
                     "pooled figure for both periods, so it cannot move. %s input(s) show no clear change on enough deals. %s input(s) "
                     "(average deal size, cycle length) rest on fewer than %s won deals in the smaller period and are untested, which is "
                     "not the same as unchanged. Velocity carries no test of its own, so on its own it would read as a large move. "
                     "See the step to cut in the README."
                     % (self.fact("velocity_fold", round(vel["current"] / vel["prior"], 1), lambda x: "%.1f" % x, S),
                        self.fact("h_velocity_prior", vel["prior"], eur_day, S), self.fact("h_velocity_cur", vel["current"], eur_day, S),
                        self.fact("velocity_quiet_inputs", len(tested_quiet) + len(quiet_rest), num, S),
                        self.fact("velocity_untested_inputs", len(too_few), num, S), self.fact("velocity_min_deals", min_deals, num, S)), "")
        stopped = [r for r in rows if r["verdict"] is not None and r["verdict"].looked_big and not r["verdict"].called]
        stopped.sort(key=lambda r: (-abs(r["verdict"].relative), r["key"]))
        self.t["stopped"] = stopped
        if stopped:
            tested = len([r for r in rows if r["verdict"]])
            self.add("**Where the guard stopped a false alarm.** %d of the %d rows with a change test moved by %d%% or more. "
                     "None cleared the guard. Read the count with care. The rows are not independent: the three source mix rows add to "
                     "100%%, and average deal size and cycle length use the same won deals. The three largest moves:"
                     % (len(stopped), tested, round(100 * ctx.cfg["change_guard"]["min_relative_change"])), "")
            body = []
            for r in stopped[:3]:
                fmt = fmts[r["unit"]]
                cur = r["current"].value if hasattr(r["current"], "value") else r["current"]
                pri = r["prior"].value if hasattr(r["prior"], "value") else r["prior"]
                body.append([r["label"], "%+.0f%%" % (100 * r["verdict"].relative), "%s against %s" % (fmt(cur), fmt(pri)),
                             "%s and %s" % (num(r["cur_n"]), num(r["prior_n"])), r["verdict"].reason])
            self.add(*table(["Metric", "Apparent move", "Figures", "Deals", "Why it is not a change"], body))
            self.add("")
        else:
            self.add("No tested row looked like a change that the guard then stopped.", "")

    def funnel(self):
        ctx, ds = self.ctx, self.ds
        S = "Funnel"
        months = ctx.mature
        rows = funnel.funnel_table(ctx, months)
        self.t["funnel"] = rows
        self.add("## 2. Stage funnel", "")
        self.add("Mature creation months %s. Conversion is deals that reached the next stage over deals that reached this stage. "
                 "%s marks a stage that fewer than %d deals reached." % (mlabel(months), THIN, ctx.cfg["thin_cell_min_entered"]), "")
        out = []
        for r in rows:
            i = r["index"]
            out.append([r["stage"], self.fact("f_reached_%d" % i, r["reached"], num, S) + (THIN if r["thin"] else ""),
                        self.fact("f_adv_%d" % i, r["advanced"], num, S),
                        self.fact("f_rate_%d" % i, r["rate"], pct1, S),
                        "n/a" if r["median_days"] is None else "%.0f (%d passes)" % (r["median_days"], r["passes"]),
                        self.fact("f_lost_%d" % i, r["lost_here"], num, S), self.fact("f_open_%d" % i, r["open_here"], num, S)])
        won = funnel.won_row(ctx, months)
        out.append([WON, self.fact("mature_won", won["reached"], num, S), "", "", "", "", ""])
        self.add(*table(["Stage", "Reached", "Moved on", "Conversion", "Median days in stage", "Lost here", "Still open here"], out))
        wr = metrics.win_rate_count(ctx, months)
        self.t["win_rate_pooled"] = wr
        n_open, n_stale = funnel.stale_open(ctx, months)
        self.t["stale"] = (n_open, n_stale)
        self.add("")
        self.add("Win rate (by count) over these months: %s of %s deals, %s. Win rate (by value): %s."
                 % (self.fact("mature_won", wr.num, num, S), self.fact("mature_deals", wr.den, num, S),
                    self.fact("win_rate_pooled", wr.value, pct1, S),
                    self.fact("win_rate_value_pooled", metrics.win_rate_value(ctx, months).value, pct1, S)), "")
        self.add("Open deals in these months: %s, of which %s have had no stage change for %d days or more. "
                 "They stay open and count as not won. After the maturity age they are the part of the cohort that may never close."
                 % (self.fact("open_mature", n_open, num, S), self.fact("stale_mature", n_stale, num, S), ctx.cfg["stale_open_days"]), "")
        moves = metrics.stage_moves_out_of_order(ctx, ctx.cohort(months))
        self.t["moves"] = moves
        self.add("Skipped stages: %s. Backward moves: %s. Repeated stages: %s. Deals with stage history out of time order: %s. "
                 "These are counted from the stage history and never hidden. A skipped stage still counts as reaching the skipped stage."
                 % (self.fact("moves_skipped", moves["skipped"], num, S), self.fact("moves_backward", moves["backward"], num, S),
                    self.fact("moves_repeated", moves["repeated"], num, S), self.fact("anomalies", len(ds.anomalies), num, S)), "")
        self.add("![Stage funnel](charts/stage_funnel.png)", "")
        getters = funnel.dimension_getters(ctx, ds.segments)
        for dim, title in (("segment", "By segment"), ("source", "By source"), ("rep", "By account executive")):
            g, lab = getters[dim]
            data = funnel.by_dimension(ctx, months, g, lab)
            self.t["by_" + dim] = data
            self.add("**%s.** Win rate is by count. Total row is the funnel above." % title, "")
            body = []
            for e in data:
                body.append(self._dim_row(e, S + " " + dim, e["label"]))
            tot_conv = [metrics.stage_conversion(ctx, months, i) for i in funnel.TRANSITIONS]
            total = {"label": "All", "deals": len(ctx.cohort(months)), "conv": tot_conv, "win_rate": wr, "key": "all"}
            body.append(self._dim_row(total, S + " " + dim, "**All**", fid_total=True))
            self.add(*table([dim.capitalize() if dim != "rep" else "Account executive", "Deals", "Won", "Win rate (by count)"]
                            + ["%s to %s" % (STAGES[i], funnel.stage_label(i + 1)) for i in funnel.TRANSITIONS], body))
            self.add("")

    def _dim_row(self, e, section, label, fid_total=False):
        wr = e["win_rate"]
        cells = [label]
        if fid_total:
            cells += [self.fact("mature_deals", e["deals"], num, section), self.fact("mature_won", wr.num, num, section),
                      self.fact("win_rate_pooled", wr.value, pct1, section)]
        else:
            cells += [num(e["deals"]), num(wr.num), pct1(wr.value)]
        for c in e["conv"]:
            cells.append(("n/a" if c.value is None else pct0(c.value)) + (THIN if c.den < self.ctx.cfg["thin_cell_min_entered"] else ""))
        return cells

    def cohort(self):
        ctx = self.ctx
        S = "Cohorts"
        rows = cohorts.cohort_table(ctx)
        self.t["cohort"] = rows
        ex = cohorts.maturity_example(ctx)
        self.t["example"] = ex
        self.add("## 3. Cohort view and the maturity point", "")
        self.add("Each row is a creation month. Each column is months since creation. A cell is the share of that month's deals "
                 "that were won by the end of that month. Cells in italics are younger than the maturity age of %s, so they are still rising. "
                 "Plain cells are past it. Blank cells have not happened yet."
                 % self.fact("maturity_days", ctx.maturity_days, lambda x: "%d days" % x, S), "")
        body = []
        for r in rows:
            cells = [cal.label(r["month"]) + ("" if r["mature"] else " (not mature)"), num(r["created"])]
            for c in r["cells"]:
                if c is None:
                    cells.append("")
                else:
                    t = pct1(c["rate"].value)
                    cells.append(t if c["settled"] else "*%s*" % t)
            body.append(cells)
        self.add(*table(["Creation month", "Deals"] + ["M%d" % k for k in range(cohorts.MAX_AGE + 1)], body))
        self.add("")
        self.add("![Cohort heat table](charts/cohort_heat.png)", "")
        young = ex["young_months"]
        self.add("**Worked example.** The last three creation months (%s) hold %s deals and %s have been won, so the figure a dashboard "
                 "would show today is %s. The mature months (%s) give %s of %s, which is %s. The gap is %s points, and it is only age: "
                 "the same formula, applied to deals that have had time to close."
                 % (mlabel(young), self.fact("young_deals", ex["naive"].den, num, S), self.fact("young_won", ex["naive"].num, num, S),
                    self.fact("young_naive", ex["naive"].value, pct1, S), mlabel(ctx.mature),
                    self.fact("mature_won", ex["matured"].num, num, S), self.fact("mature_deals", ex["matured"].den, num, S),
                    self.fact("win_rate_pooled", ex["matured"].value, pct1, S),
                    self.fact("maturity_gap", round(100 * (ex["matured"].value - ex["naive"].value), 1), lambda x: "%.1f" % x, S)), "")
        self.add("Taking every month of the window together, as a naive report does, gives %s (%s of %s). That is %s points under the "
                 "matured figure, and it moves every week as young cohorts age."
                 % (self.fact("all_created_naive", ex["all_created"].value, pct1, S), num(ex["all_created"].num), num(ex["all_created"].den),
                    "%.1f" % (100 * (ex["matured"].value - ex["all_created"].value))), "")
        self.add("![Naive against matured win rate by creation month](charts/naive_vs_matured.png)", "")
        late = [d for d in ctx.cohort(ctx.mature) if d.outcome == "won" and (d.close - d.created).days > ctx.maturity_days]
        self.add("The maturity age is read from the data (the 90th percentile of days to close over deals that have closed). Open deals "
                 "are missing from that sample, so the age is biased low. Check: %s of the %s won deals in the mature months took longer "
                 "than the maturity age to win, so the matured figure still creeps up a little as late closers arrive."
                 % (self.fact("late_wins", len(late), num, S), self.fact("mature_won", ex["matured"].num, num, S)), "")

    def leaks(self):
        ctx = self.ctx
        S = "Leaks"
        res = leaks.find_leaks(ctx)
        self.t["leaks"] = res
        top = leaks.top_by_family(res, ctx.cfg["leaks"]["top_n"])
        self.add("## 4. Leak finder", "")
        self.add("Cells where conversion is furthest below the rest of the funnel, ranked by gap in points times the open pipeline "
                 "now sitting there (EUR at stake). For a step, EUR at stake is the open value that would have moved one step further at the rate "
                 "of the rest. It is not expected revenue. The end to end table is closer to revenue. A cell needs at least %d deals reaching the step and a gap of at least %d points. %s cells were too thin and are "
                 "not ranked. %s cells were tested." % (ctx.cfg["leaks"]["min_entered"], round(100 * ctx.cfg["leaks"]["min_gap"]), self.fact("leak_thin", res["thin"], num, S),
                                                       self.fact("leak_tested", res["tested"], num, S)), "")
        names = {"segment": "Segment", "source": "Source"}

        def label(fam, key):
            out = []
            for a, k in zip(fam, key):
                out.append(self.ds.segments.get(k, k) if a == "segment" else k)
            return " and ".join(out)
        titles = {("segment",): "By segment", ("source",): "By source", ("segment", "source"): "By segment and source"}
        for fam in leaks.FAMILIES:
            self.add("**%s, step by step.**" % titles[fam], "")
            body = []
            for r in top[fam]:
                body.append([label(fam, r["key"]), r["step"], "%s of %s" % (num(r["cell"].num), num(r["cell"].den)), pct0(r["cell"].value),
                             pct0(r["rest"].value), "%.0f" % (100 * r["gap"]), num(r["open_deals"]), eur(r["open_value"]), eur(r["at_stake"])])
            if not body:
                self.add("No cell with enough deals sits below the rest.", "")
                continue
            self.add(*table(["Cell", "Step", "Moved on", "Cell rate", "Rest rate", "Gap (points)", "Open deals", "Open value", "At stake"], body))
            self.add("")
        e2e = res["end_to_end"][:ctx.cfg["leaks"]["top_n"] + 3]
        self.add("**End to end.** The same test on the whole funnel, Discovery to Closed Won.", "")
        body = []
        for r in e2e:
            body.append([label(r["family"], r["key"]), "%s of %s" % (num(r["cell"].num), num(r["cell"].den)), pct1(r["cell"].value),
                         pct1(r["rest"].value), "%.1f" % (100 * r["gap"]), num(r["open_deals"]), eur(r["open_value"]), eur(r["at_stake"])])
        self.add(*table(["Cell", "Won of created", "Cell win rate", "Rest win rate", "Gap (points)", "Open deals", "Open value", "At stake"], body))
        self.add("")
        self.add("Read the sample next to each row. A step with 20 deals moves by 5 points for every deal. "
                 "Open deals and value are all new-business deals now sitting at that step, including deals created before the window.", "")

    def sources(self):
        ctx = self.ctx
        S = "Sources"
        self.add("## 5. Sources and their economics", "")
        (cs, ce), (ps, pe) = ctx.periods()
        rows = self.t["headline"]
        mixrows = [r for r in rows if r["key"].startswith("mix_")]
        n_cur = self.t["headline"][0]["current"]
        body = []
        for r in mixrows:
            s = r["key"][4:]
            c, p = r["current"], r["prior"]
            body.append([s, self.fact("mix_cur_n_" + s, int(c.num), num, S), self.fact("h_mix_%s_cur" % s, c.value, pct1, S),
                         num(p.num), pct1(p.value)])
        body.append(["Total", self.fact("h_opps_cur", n_cur, num, S), "100.0%", self.fact("h_opps_prior", self.t["headline"][0]["prior"], num, S), "100.0%"])
        self.t["mix_table"] = body
        self.add("Opportunities created, %s to %s against %s to %s." % (cs, ce, ps, pe), "")
        self.add(*table(["Source", "This period", "Share", "Prior period", "Share"], body))
        self.add("")
        eco = economics.source_economics(ctx)
        self.t["economics"] = eco
        if eco is None:
            self.add("Spend data is unavailable (%s). Cost per opportunity, cost per won deal and payback are not shown." % self.ds.spend_note, "")
            return
        self.add("Economics use mature creation months %s with exactly one valid spend row. Payback uses a gross margin of %d%% (an assumption). "
                 "Spend is channel spend only, with no sales pay, tools or overhead, so cost per won deal and payback are lower than a fully loaded figure. "
                 "The spend file is generated for this build from deal volumes, so cost per opportunity follows the volumes by construction. "
                 "%s marks fewer than %d won deals." % (mlabel(ctx.mature), round(100 * ctx.cfg["economics"]["gross_margin"]), THIN,
                                                        ctx.cfg["economics"]["min_won_for_cost_per_won"]), "")
        body = []
        for r in eco:
            if not r["months"]:
                body.append([r["source"], "none", "", "", "", "", "", "", ""])
                continue
            body.append([r["source"], ", ".join(cal.label(m) for m in r["months"]), eur(r["spend"]), num(r["opps"]), eur(r["cost_per_opp"]),
                         num(r["won"]) + (THIN if r["thin"] else ""), eur(r["cost_per_won"]), eur(r["avg_won"]), months_(r["payback"])])
        self.add(*table(["Source", "Months used", "Spend", "Opportunities", "Cost per opportunity", "Won", "Cost per won deal",
                         "Average won deal", "Payback"], body))
        self.add("")
        dropped = [(r["source"], m) for r in eco for m in r["dropped"]]
        issues = [p for p in ctx.spend.problems]
        if issues:
            self.add("Spend problems found: " + "; ".join("%s %s (%s)" % (s, cal.label(m), why) for s, m, why in issues)
                     + ". Months inside the mature window that were dropped: "
                     + (", ".join("%s %s" % (s, cal.label(m)) for s, m in dropped) or "none") + ".", "")
        if ctx.spend.exact_repeats:
            self.add("Rows repeated with the same value and counted once: "
                     + "; ".join("%s %s" % (s, cal.label(m)) for s, m, n in ctx.spend.exact_repeats) + ".", "")

    def definitions(self):
        entries = load_dictionary()
        self.add("## 6. Definitions used", "")
        self.add("Full text, with populations and exclusions, in [METRIC_DICTIONARY.md](METRIC_DICTIONARY.md).", "")
        body = [["`%s`" % e["name"], e["definition"], e["owner"]] for e in entries]
        self.add(*table(["Metric", "Definition", "Owner"], body))
        self.add("")

    def quality(self):
        ds = self.ctx and self.ds
        S = "Data quality"
        q = ds.quarantined
        by = {}
        for x in q:
            by[x.file] = by.get(x.file, 0) + 1
        self.add("## Data quality", "")
        self.add("Rows quarantined (see `out/quarantine.csv`): %s. %s" % (
            self.fact("quarantined", len(q), num, S),
            "By file: " + ", ".join("%s %d" % (k, v) for k, v in sorted(by.items())) + "." if by else "None from the shared files."), "")
        self.add("Freshness check passed: latest snapshot %s, %s weekly snapshots, none missing." % (ds.fresh["latest_snapshot"], ds.fresh["snapshots"]), "")

    def build(self):
        self.header()
        self.headline()
        self.funnel()
        self.cohort()
        self.leaks()
        self.sources()
        self.definitions()
        self.quality()
        return "\n".join(self.lines).rstrip() + "\n"

    def summary(self):
        """Headline numbers of the run, all taken from what the pack shows."""
        ex = self.t["example"]
        top = self.t["leaks"]["end_to_end"][0]
        rows = {r["key"]: r for r in self.t["headline"]}
        return {
            "maturity_days": self.ctx.maturity_days,
            "mature_months": len(self.ctx.mature),
            "mature_deals": int(ex["matured"].den),
            "win_rate_matured_pct": round(100 * ex["matured"].value, 1),
            "win_rate_naive_young_pct": round(100 * ex["naive"].value, 1),
            "opportunities_this_period": rows["opps"]["current"],
            "rows_stopped_by_guard": len(self.t["stopped"]),
            "rows_tested": len([r for r in self.t["headline"] if r["verdict"]]),
            "changes_called": len([r for r in self.t["headline"] if r["verdict"] and r["verdict"].called]),
            "leak_cells_ranked": len(self.t["leaks"]["rows"]) + len(self.t["leaks"]["end_to_end"]),
            "leak_cells_thin": self.t["leaks"]["thin"],
            "top_end_to_end_leak": "/".join(top["key"]),
            "quarantined_rows": len(self.ds.quarantined),
        }
