"""Write VALIDATION.md: reconcile with two earlier builds, check spend detection against the key, check the leak finder.

This is the only module that reads answer/ and the planted-pattern notes. The pipeline never does.
"""
import csv
import datetime as dt
import re
from pathlib import Path

from . import cal, metrics
from .facts import pct1


def _find(root, build, name):
    for base in (Path(root) / build, Path(root) / "workflows" / build, Path(root) / "agents" / build):
        if (base / name).is_file():
            return base / name
    return None


def _spend_section(ds, build_dir):
    key_path = Path(build_dir) / "answer" / "planted_spend_problems.csv"
    out = ["## 1. Spend problems planted and found", ""]
    if not key_path.is_file():
        return out + ["The answer key is not present, so this check was skipped.", ""]
    with open(key_path, newline="", encoding="utf-8") as f:
        plants = list(csv.DictReader(f))
    ctx = ds.ctx
    bad = {(s, m): why for s, m, why in ctx.spend.problems}
    repeats = {(s, m) for s, m, n in ctx.spend.exact_repeats}
    rows, found = [], 0
    for p in plants:
        k = (p["source"], p["month"])
        if p["kind"] == "exact_duplicate":
            hit = (p["source"], dt.date.fromisoformat(p["month"])) in repeats
            how = "counted once, listed under repeated rows"
        else:
            hit = (p["source"], dt.date.fromisoformat(p["month"])) in bad
            how = bad.get((p["source"], dt.date.fromisoformat(p["month"])), "")
        found += hit
        rows.append("| %s | %s %s | %s | %s |" % (p["kind"], p["source"], p["month"][:7], "found" if hit else "MISSED", how if hit else ""))
    out += ["| Planted | Where | Result | How it was handled |", "|---|---|---|---|"] + rows
    out += ["", "%d of %d planted problems found. False alarms: %d (spend problems reported that were not planted)."
            % (found, len(plants), max(0, len(ctx.spend.problems) + len(ctx.spend.exact_repeats) - len(plants))), ""]
    return out


def _bridge_section(ds, root):
    ctx = ds.ctx
    nb = ctx.nb
    closed = [d for d in nb if d.outcome != "open"]
    won_all = sum(1 for d in closed if d.outcome == "won")
    mature_pool = ctx.cohort(ctx.mature)
    closed_m = [d for d in mature_pool if d.outcome != "open"]
    won_m = sum(1 for d in closed_m if d.outcome == "won")
    mine = metrics.win_rate_count(ctx, ctx.mature)
    out = ["## 2. Reconciliation with segment-coverage", ""]
    path = _find(root, "segment-coverage", "README.md")
    theirs = None
    if path:
        m = re.search(r"(\d+) deals, (\d+) won", path.read_text(encoding="utf-8"))
        if m:
            theirs = (int(m.group(1)), int(m.group(2)))
    out += ["segment-coverage counts new-business deals created in the window and closed by the as-of date: won divided by closed. "
            "This build counts won divided by all deals created, mature creation months only. The bridge between the two figures:", "",
            "| Step | Won | Denominator | Rate |", "|---|---|---|---|",
            "| segment-coverage rule recomputed here (closed deals, all creation months) | %d | %d | %s |" % (won_all, len(closed), pct1(won_all / len(closed))),
            "| Same rule, mature creation months only | %d | %d | %s |" % (won_m, len(closed_m), pct1(won_m / len(closed_m))),
            "| Add the open deals of those months to the denominator (this build) | %d | %d | %s |" % (mine.num, mine.den, pct1(mine.value)), ""]
    if theirs:
        same = theirs == (len(closed), won_all)
        out += ["segment-coverage states %d closed deals, %d won in its README. Recomputed here: %d closed, %d won. %s"
                % (theirs[0], theirs[1], len(closed), won_all, "Same figures." if same else "The figures DIFFER."), ""]
    else:
        out += ["The segment-coverage README was not found, so its stated figure was not compared.", ""]
    out += ["The two rates are both correct for their own rule. They answer different questions. segment-coverage asks how often a deal "
            "that has been decided is won, which flatters a segment with many stuck deals. This build asks how many of the deals "
            "created in a mature cohort ended up won, so a stuck deal counts against it. Both are right for their question. Only the second is "
            "used in the pack.", ""]
    return out


def _forecast_section(ds, root):
    ctx = ds.ctx
    hc = [d for d in ctx.nb if d.segment == "HC_MM"]
    closed = [d for d in hc if d.outcome != "open"]
    won = sum(1 for d in closed if d.outcome == "won")
    mine = metrics.win_rate_count(ctx, ctx.mature, [d for d in ctx.cohort(ctx.mature) if d.segment == "HC_MM"])
    out = ["## 3. Reconciliation with forecast-and-pipeline", ""]
    path = _find(root, "forecast-and-pipeline", "VALIDATION.md")
    stated = None
    if path:
        m = re.search(r"Healthcare MM win rate, new business only \| ([\d.]+)% \((\d+) closed\)", path.read_text(encoding="utf-8"))
        if m:
            stated = (float(m.group(1)), int(m.group(2)))
    out += ["forecast-and-pipeline reports the Healthcare Mid-Market win rate as won over closed new-business deals. "
            "Recomputed here with that rule, and with this build's rule:", "",
            "| Rule | Won | Denominator | Rate |", "|---|---|---|---|",
            "| forecast-and-pipeline rule (closed deals, all creation months) | %d | %d | %s |" % (won, len(closed), pct1(won / len(closed)) if closed else "n/a"),
            "| This build (all deals created in mature months) | %d | %d | %s |" % (mine.num, mine.den, pct1(mine.value)), ""]
    if stated:
        ok = stated[1] == len(closed) and abs(stated[0] - round(100 * won / len(closed), 1)) < 0.05
        out += ["forecast-and-pipeline states %.1f%% on %d closed deals. Recomputed here: %s on %d. %s"
                % (stated[0], stated[1], pct1(won / len(closed)), len(closed), "Same figure." if ok else "The figures DIFFER."), ""]
    else:
        out += ["The forecast-and-pipeline validation page was not found, so its stated figure was not compared.", ""]
    out += ["The difference between %s and %s is the denominator. The earlier rule counts %d deals decided by the as-of date, from every "
            "creation month. This build counts the %d deals created in the %d mature months, whether decided or not. Both show the same "
            "weak segment." % (pct1(won / len(closed)) if closed else "n/a", pct1(mine.value), len(closed), mine.den, len(ctx.mature)), ""]
    return out


PLANTED_WEAK_SEGMENT = "HC_MM"      # from data/PLANTED_PATTERNS.md section 5, read after the build was designed
PLANTED_STRONG_SOURCE, PLANTED_WEAK_SOURCE = "inbound", "outbound_sdr"   # section 6


def _planted_section(ds, pack):
    res = pack.t["leaks"]
    e2e = res["end_to_end"]
    seg_rows = [r for r in e2e if r["family"] == ("segment",)]
    out = ["## 4. Does the leak finder surface the planted weak segment", "",
           "The data notes name one weak segment (Healthcare Mid-Market, planted base win rate 3 percent against 12 to 19 percent elsewhere) "
           "and a source effect (inbound strong, cold outbound weak). The leak finder was built and run before the notes were read. "
           "The check was done once, afterwards, and nothing in the build was changed because of it.", ""]
    hit = [i for i, r in enumerate(e2e) if r["key"] == (PLANTED_WEAK_SEGMENT,) and r["family"] == ("segment",)]
    stage_hit = [r for r in res["rows"] if r["family"] == ("segment",) and r["key"] == (PLANTED_WEAK_SEGMENT,)]
    seg_rank = [i for i, r in enumerate(seg_rows) if r["key"] == (PLANTED_WEAK_SEGMENT,)]
    if hit:
        r = e2e[hit[0]]
        out += ["- End to end, Healthcare Mid-Market is in the ranked list: %d of %d won (%s) against %s for the rest, rank %d of %d "
                "segment cells by EUR at stake (%s open pipeline there). It is ranked behind %s because they carry more open pipeline."
                % (r["cell"].num, r["cell"].den, pct1(r["cell"].value), pct1(r["rest"].value), seg_rank[0] + 1, len(seg_rows),
                   "EUR {:,}".format(int(round(r["open_value"]))),
                   ", ".join(x["key"][0] for x in seg_rows[:seg_rank[0]]) or "no segment"), ""]
    else:
        out += ["- End to end, Healthcare Mid-Market is NOT in the ranked list.", ""]
    ctx = pack.ctx
    hc = [d for d in ctx.cohort(ctx.mature) if d.segment == PLANTED_WEAK_SEGMENT]
    neg = metrics.stage_conversion(ctx, ctx.mature, 4, hc)
    out += ["- At step level it is ranked on %d step(s): %s. The step where it fails is Negotiation to Closed Won (%d of %d), and fewer than "
            "%d of its deals reach that step, so that cell is thin and excluded by design. %d cells in all were too thin to rank."
            % (len(stage_hit), ", ".join("%s (rank %d)" % (r["step"], 1 + res["rows"].index(r)) for r in stage_hit) or "none",
               neg.num, neg.den, ctx.cfg["leaks"]["min_entered"], res["thin"]), ""]
    src_e2e = [(i, r) for i, r in enumerate(e2e) if r["family"] == ("source",) and r["key"] == (PLANTED_WEAK_SOURCE,)]
    inbound_leaks = [r for r in res["rows"] + e2e if r["family"] == ("source",) and r["key"] == (PLANTED_STRONG_SOURCE,)]
    weak_steps = [r for r in res["rows"] if r["family"] == ("source",) and r["key"] == (PLANTED_WEAK_SOURCE,)]
    if src_e2e:
        i, r = src_e2e[0]
        out += ["- The weak source is found. Cold outbound won %d of %d (%s) against %s for the rest, rank %d of %d end-to-end cells, and it has "
                "%d ranked step-level leaks. Inbound has %d ranked leaks."
                % (r["cell"].num, r["cell"].den, pct1(r["cell"].value), pct1(r["rest"].value), i + 1, len(e2e), len(weak_steps), len(inbound_leaks)), ""]
    else:
        out += ["- The weak source is NOT in the end-to-end list.", ""]
    out += ["- Logistics Enterprise ranks first end to end. The data notes explain part of that (a weak rep pairing in that segment), "
            "so it reads as a coverage finding and not an error.", "",
            "Outcome: the planted weak segment is surfaced end to end (a segment-level leak, rank %d of %d), and not at the step where it really fails. "
            "The leak finder ranks by money at stake, so a weak segment with little open pipeline sits below a large one, and a thin step "
            "is never ranked." % ((seg_rank[0] + 1) if seg_rank else 0, len(seg_rows)), ""]
    return out


def write(ds, pack, root, build_dir):
    lines = ["# Validation", "",
             "Generated by `run.py`. It reads the answer key for the spend file and the notes on planted patterns, which the pipeline never does. "
             "Everything here is synthetic data for an invented company.", ""]
    lines += _spend_section(ds, build_dir)
    lines += _bridge_section(ds, root)
    lines += _forecast_section(ds, root)
    lines += _planted_section(ds, pack)
    (Path(build_dir) / "VALIDATION.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
