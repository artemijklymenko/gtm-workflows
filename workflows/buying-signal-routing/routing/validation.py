"""Compare the pipeline with the answer file. Only this module and the generator read the answer file."""
from collections import Counter, defaultdict
from datetime import datetime
from unittest import mock

from . import experiments as exp_mod
from . import lookahead, suppress
from .backtest import HALF_SPLIT, evaluate_group, first_alert_per_account, hit, last_unit_date, new_business_dates
from .common import REPO_ROOT, daterange, parse_ts, read_csv
from .context import Context
from .reports import SYNTH, num, pct, pfmt, reasons, table

ORDER = ["do_not_contact", "existing_customer", "open_deal", "too_old"]


def load_truth(answer_dir):
    rows = read_csv(answer_dir / "signals_truth.csv")
    return {int(t["row_number"]): t for t in rows}


def truth_conditions(t):
    conds = []
    if str(t["true_dnc"]) == "1":
        conds.append("do_not_contact")
    if str(t["true_customer"]) == "1":
        conds.append("existing_customer")
    if str(t["true_open_deal"]) == "1":
        conds.append("open_deal")
    if str(t["is_stale"]) == "1":
        conds.append("too_old")
    return conds


def intake_section(dec, T):
    planted = Counter()
    got = defaultdict(Counter)
    for n, t in T.items():
        r = t["malformed_reason"]
        if not r:
            continue
        planted[r] += 1
        d = dec[n]
        got[r]["same" if (d["final_stage"] == "intake" and d["reason"] == r) else ("other" if d["final_stage"] == "intake" else "missed")] += 1
    unplanted = Counter(d["reason"] for n, d in dec.items() if d["final_stage"] == "intake" and not T[n]["malformed_reason"])
    rows = [[r, planted[r], got[r]["same"], got[r]["other"], got[r]["missed"]] for r in sorted(planted)]
    rows.append(["all", sum(planted.values()), sum(g["same"] for g in got.values()), sum(g["other"] for g in got.values()), sum(g["missed"] for g in got.values())])
    return rows, unplanted


def match_section(dec, T, queue):
    by_variant = defaultdict(Counter)
    tot = Counter()
    cand = {q["row_number"]: q for q in queue}
    in_cands = 0
    for n, d in dec.items():
        t = T[n]
        if d["final_stage"] == "intake":
            continue
        true = t["true_account_id"]
        v = t["name_variant"]
        if d["match_status"] == "matched":
            kind = "matched_right" if d["account_id"] == true else ("matched_wrong" if true else "matched_non_account")
        elif d["match_status"] == "ambiguous":
            kind = "queued" if true else "queued_non_account"
            q = cand[n]
            if true and (true in q["candidates"] or q["domain_account"] == true):
                in_cands += 1
        else:
            kind = "no_account_missed" if true else "no_account_right"
        by_variant[v][kind] += 1
        tot[kind] += 1
    return by_variant, tot, in_cands


def dedupe_section(dec, T, raw_events, window_hours):
    cnt = Counter()
    missed_why = Counter()
    for n, t in T.items():
        if str(t["is_second_report"]) != "1" or t["malformed_reason"]:
            continue
        d = dec[n]
        if d["final_stage"] in ("intake", "matching"):
            cnt["left_before_dedupe"] += 1
        elif d["final_stage"] == "dedupe":
            link = T[d["duplicate_of_row"]]
            cnt["found" if link["event_id"] == t["event_id"] else "wrong_link"] += 1
        else:
            cnt["missed"] += 1
            orig = next((m for m, x in T.items() if x["event_id"] == t["event_id"] and str(x["is_second_report"]) != "1" and not x["malformed_reason"]), None)
            if orig is None or dec[orig]["final_stage"] in ("intake", "matching"):
                missed_why["original never reached dedupe"] += 1
            else:
                gap = abs((raw_events[n] - raw_events[orig]).total_seconds()) / 3600
                missed_why["event times more than %d hours apart" % window_hours if gap > window_hours else "other"] += 1
    false_merge = Counter()
    for n, d in dec.items():
        if d["final_stage"] != "dedupe":
            continue
        a, b = T[n], T[d["duplicate_of_row"]]
        if a["event_id"] == b["event_id"]:
            continue
        if a["burst_id"] and a["burst_id"] == b["burst_id"]:
            false_merge["inside a planted burst (intended)"] += 1
        elif d["account_id"] != a["true_account_id"] or dec[d["duplicate_of_row"]]["account_id"] != b["true_account_id"]:
            false_merge["after a wrong account match"] += 1
        else:
            false_merge["two distinct events on the true account"] += 1
    bursts = defaultdict(lambda: Counter())
    for n, t in T.items():
        if t["burst_id"] and not t["malformed_reason"]:
            d = dec[n]
            bursts[t["burst_id"]]["rows"] += 1
            if d["final_stage"] not in ("intake", "matching") and d["account_id"]:
                bursts[t["burst_id"]]["reached"] += 1
            if d["final_stage"] not in ("intake", "matching", "dedupe"):
                bursts[t["burst_id"]]["kept"] += 1
            if d["final_stage"] == "alert":
                bursts[t["burst_id"]]["alerts"] += 1
    return cnt, missed_why, false_merge, bursts


def suppression_section(dec, T):
    right, wrong_match = Counter(), Counter()
    recent = 0
    for n, d in dec.items():
        if d["final_stage"] in ("intake", "matching", "dedupe") or not d["account_id"]:
            continue
        t = T[n]
        conds = truth_conditions(t) if t["true_account_id"] else []
        exp = next((c for c in ORDER if c in conds), None)
        suppressed = d["final_stage"] == "suppression"
        why = d["reason"] if suppressed else None
        bucket = right if d["account_id"] == t["true_account_id"] else wrong_match
        if suppressed and why == "recently_alerted":
            recent += 1
            bucket["recently_alerted (state, not in the answer file)"] += 1
        elif suppressed and exp == why:
            bucket["suppressed, same reason"] += 1
        elif suppressed and exp is not None:
            bucket["suppressed, different reason"] += 1
        elif suppressed:
            bucket["suppressed with no true reason (error)"] += 1
        elif exp is not None:
            bucket["passed although a true reason applied (error)"] += 1
        else:
            bucket["passed, none applied"] += 1
    bad_alerts = Counter()
    for n, d in dec.items():
        if d["final_stage"] != "alert":
            continue
        t = T[n]
        if not t["true_account_id"]:
            bad_alerts["alert on a company that is not an account"] += 1
        elif d["account_id"] != t["true_account_id"]:
            bad_alerts["alert on the wrong account"] += 1
        else:
            for c in truth_conditions(t):
                bad_alerts["alert although " + c] += 1
    return right, wrong_match, bad_alerts


def routing_section(result, T):
    c = Counter()
    for a in result["alerts"]:
        t = T[a["row"]]
        if not t["true_account_id"] or a["account_id"] != t["true_account_id"]:
            continue
        state = t["true_owner_state"]
        if state:
            c[f"owner {state}: alert went to someone else"] += int(a["receiver"] != t["true_owner"])
            c[f"owner {state}: alert went to the away owner (error)"] += int(a["receiver"] == t["true_owner"])
        else:
            c["owner available: owner received it"] += int(a["receiver"] == t["true_owner"])
            c["owner available: someone else received it (error)"] += int(a["receiver"] != t["true_owner"])
    return c


def effect_section(R, T, gcfg):
    cfg, bt, dec = R["cfg"], R["backtest"], {d["row"]: d for d in R["result"]["decisions"]}
    nb = new_business_dates(R["ctx"], cfg)
    last = last_unit_date(cfg)
    win = cfg["backtest"]["outcome_window_days"]
    funnel = defaultdict(Counter)
    split = defaultdict(lambda: defaultdict(Counter))
    for n, t in T.items():
        if t["malformed_reason"] or t["planted_kind"] != "tied" or str(t["is_second_report"]) == "1":
            continue
        d, f = dec[n], funnel[t["true_type"]]
        f["tied signals"] += 1
        if d["account_id"] == t["true_account_id"]:
            f["auto-matched to the right account"] += 1
            if d["final_stage"] not in ("dedupe",):
                f["survived dedupe"] += 1
            if d["final_stage"] in ("scoring", "routing", "alert"):
                f["survived suppression"] += 1
            if d["final_stage"] == "alert":
                f["alerted"] += 1
    for n, d in dec.items():
        if d["final_stage"] in ("scoring", "routing", "alert") and d["account_id"]:
            day = datetime.fromisoformat(d["arrived_at"]).date()
            if day > last:
                continue
            t = T[n]
            kind = "tied" if t["planted_kind"] == "tied" else "not tied"
            split[d["type"]][kind]["n"] += 1
            split[d["type"]][kind]["hits"] += int(hit(nb.get(d["account_id"], []), day, win))
    return funnel, split


def tied_split(R, T):
    """Alerts in the evaluation window, split by whether the generator tied them to a deal in the shared data on the alerted account.

    A tied alert is a signal the generator placed before a real new-business deal on the same account. Rows: one per type
    and one for all. Each has the tied count and hits, and the not-tied group evaluated like any other group."""
    cfg, bt = R["cfg"], R["backtest"]
    last = last_unit_date(cfg)
    nb = new_business_dates(R["ctx"], cfg)
    win = cfg["backtest"]["outcome_window_days"]
    units = {"tied": [], "not tied": []}
    for a in R["result"]["alerts"]:
        day = a["arrived_at"].date()
        if day > last:
            continue
        t = T[a["row"]]
        kind = "tied" if (t["planted_kind"] == "tied" and a["account_id"] == t["true_account_id"]) else "not tied"
        units[kind].append((a["account_id"], day, a["type"]))
    rows = {}
    for g in ["all"] + list(cfg["signal_types"]):
        sel = (lambda u: True) if g == "all" else (lambda u, g=g: u[2] == g)
        tied = [u for u in units["tied"] if sel(u)]
        other = [u for u in units["not tied"] if sel(u)]
        tied_hits = sum(hit(nb.get(a, []), d, win) for a, d, _ in tied)
        ev = evaluate_group(other, bt["pools"], bt["bands"], cfg, f"alerts-not-tied:{g}")
        rows[g] = {"tied": len(tied), "tied_hits": tied_hits, "other": ev, "all": bt["alerts"][g]}
    return rows


def tied_bases(R, T, funnel):
    """The bases on which 'tied' is counted, each with its count and a one-line definition.

    Tied rows are rows of the answer file whose planted kind is tied (the generator placed the signal before a real new-business
    deal on the true account). Rows with a planted defect never reach the pipeline as signals, and second reports are repeats of
    a first report. `funnel` comes from `effect_section`."""
    last = last_unit_date(R["cfg"])
    win = R["cfg"]["backtest"]["outcome_window_days"]
    dec = {d["row"]: d for d in R["result"]["decisions"]}
    tied = {n: t for n, t in T.items() if t["planted_kind"] == "tied"}
    passed = {n: t for n, t in tied.items() if not t["malformed_reason"]}
    first = {n: t for n, t in passed.items() if str(t["is_second_report"]) != "1"}
    alerted = [n for n in passed if dec[n]["final_stage"] == "alert"]
    in_window = [a for a in R["result"]["alerts"] if a["arrived_at"].date() <= last and T[a["row"]]["planted_kind"] == "tied" and a["account_id"] == T[a["row"]]["true_account_id"]]
    return [
        ("All tied rows written by the generator", len(tied), "Every row of the answer file with planted kind tied, malformed rows and second reports included."),
        ("Tied rows that passed intake", len(passed), "The row above without the rows that carry a planted defect (they are rejected and never become signals). Second reports are still in."),
        ("Tied first reports that passed intake", len(first), "The row above without second reports (a second report repeats an event that another feed already reported)."),
        ("Tied rows that became an alert", len(alerted), "Tied rows that passed intake whose final stage is an alert, on whatever account the match chose."),
        ("Tied first reports that became an alert on the right account", sum(f["alerted"] for f in funnel.values()), "First reports that were auto-matched to the true account and ended as an alert (the Alerted column of the funnel below)."),
        (f"Tied alerts with a full {win}-day outcome window", len(in_window), f"Alerts on the true account of a tied signal that arrived on or before {last.isoformat()}, so that the outcome window is not cut off. This is the base of the backtest tables."),
    ]


def tied_by_half(R, T):
    """Tied alerts and all alerts in the evaluation window, for each half of the year."""
    from .backtest import half_of
    last = last_unit_date(R["cfg"])
    out = {"first half": [0, 0], "second half": [0, 0]}
    for a in R["result"]["alerts"]:
        day = a["arrived_at"].date()
        if day > last:
            continue
        t = T[a["row"]]
        h = half_of(day)
        out[h][1] += 1
        out[h][0] += int(t["planted_kind"] == "tied" and a["account_id"] == t["true_account_id"])
    return out


def planted_fate(R, T):
    """Where every tied signal ended: one line per final place, and who blocked the ones suppressed as recently alerted.

    Tied rows are all planted rows tied to a deal in the shared data, second reports included, malformed rows excluded (they never reach the
    pipeline as signals). A blocker is the latest alert on the same account, in arrival order, before the blocked signal."""
    dec = {d["row"]: d for d in R["result"]["decisions"]}
    alerts = defaultdict(list)
    for a in sorted(R["result"]["alerts"], key=lambda a: (a["arrived_at"], a["row"])):
        alerts[a["account_id"]].append(a)
    fate, blockers = Counter(), Counter()
    for n, t in T.items():
        if t["planted_kind"] != "tied" or t["malformed_reason"]:
            continue
        d = dec[n]
        if d["final_stage"] in ("matching", "suppression", "dedupe"):
            key = f"{d['final_stage']}: {d['reason']}"
        elif d["final_stage"] == "scoring":
            key = "scoring: below_threshold"
        elif d["final_stage"] == "alert":
            key = "alert"
        else:
            key = f"{d['final_stage']}: {d['reason']}"
        fate[key] += 1
        if d["reason"] == "recently_alerted":
            prior = [a for a in alerts[d["account_id"]] if (fmt(a["arrived_at"]), a["row"]) <= (d["arrived_at"], n)]
            b = prior[-1] if prior else None
            if b is None:
                blockers["no earlier alert found"] += 1
            else:
                tied_b = T[b["row"]]["planted_kind"] == "tied" and b["account_id"] == T[b["row"]]["true_account_id"]
                blockers[(b["type"], tied_b)] += 1
    return fate, blockers


def fmt(ts):
    return ts.isoformat(timespec="seconds")


def match_by_feed(dec, T, result):
    """Auto-match precision per feed, wrong-account alerts per feed, and the queue workload."""
    feeds = defaultdict(Counter)
    for n, d in dec.items():
        if d["match_status"] != "matched":
            continue
        feeds[d["feed"]]["auto"] += 1
        feeds[d["feed"]]["right"] += int(d["account_id"] == T[n]["true_account_id"])
    alert_feed = defaultdict(Counter)
    for a in result["alerts"]:
        alert_feed[a["feed"]]["alerts"] += 1
        alert_feed[a["feed"]]["wrong"] += int(a["account_id"] != T[a["row"]]["true_account_id"])
    queue = Counter("a company that is not an account" if not T[q["row_number"]]["true_account_id"] else "a real account" for q in result["queue"])
    return feeds, alert_feed, queue


def account_level_overlap(R, T):
    """For each type: of the accounts in its account-level test (first alert of that type per account), how many also have
    a tied alert of another type in the evaluation window."""
    last = last_unit_date(R["cfg"])
    tied_accts = defaultdict(set)
    for a in R["result"]["alerts"]:
        t = T[a["row"]]
        if a["arrived_at"].date() <= last and t["planted_kind"] == "tied" and a["account_id"] == t["true_account_id"]:
            tied_accts[a["account_id"]].add(a["type"])
    out = {}
    for typ in R["cfg"]["signal_types"]:
        first = first_alert_per_account([(a["account_id"], a["arrived_at"].date(), a["type"]) for a in R["result"]["alerts"] if a["type"] == typ and a["arrived_at"].date() <= last])
        out[typ] = (len(first), sum(1 for u in first if tied_accts.get(u[0], set()) - {typ}))
    return out


def experiment_metrics(result, T, base_result=None):
    """Answer-file side of an experiment: planted signals that reach an alert, and alerts on a wrong account."""
    tied_rows = {n for n, t in T.items() if t["planted_kind"] == "tied" and not t["malformed_reason"]}
    alert_rows = {a["row"] for a in result["alerts"]}
    wrong = sum(1 for a in result["alerts"] if a["account_id"] != T[a["row"]]["true_account_id"])
    out = {"tied_reach": len(tied_rows & alert_rows), "tied_total": len(tied_rows), "wrong_account": wrong}
    if base_result is not None:
        base_rows = {a["row"] for a in base_result["alerts"]}
        out.update(lost=len(base_rows - alert_rows), gained=len(alert_rows - base_rows), tied_lost=len((base_rows - alert_rows) & tied_rows),
                   tied_gained=len((alert_rows - base_rows) & tied_rows))
    return out


def experiments_md(R, answer_dir, gcfg):
    """reports/EXPERIMENTS.md: each experiment alone against the baseline. Needs the answer file, so it is written here."""
    cfg, base = R["cfg"], R["result"]
    T = load_truth(answer_dir)
    P = cfg["backtest"]["permutations"]
    bv = exp_mod.volume_metrics(base, R["ctx"], cfg)
    bm = experiment_metrics(base, T)
    bw = R["backtest"]["alerts"]["all"]
    out = ["# Experiments: one rule changed at a time", "", SYNTH, "",
           "Rebuilt by `python workflows/buying-signal-routing/run.py`.", "",
           "Each experiment changes one switch in a copy of the config, runs the pipeline again on the same signals, and compares with the unchanged baseline. Each hypothesis, with the ranges that would make it hold, was written and committed before the experiment was run (`CHANGELOG.md` entry 26, `routing/experiments.py`). Every result is in-sample, on synthetic data. Neither change is applied to `config.yaml`. Both are for the owner to decide. The planted-signal counts need the answer file, so this page is written by the validation step.", "",
           "A measure counts as worse when volume, digest items, repeat alerts or wrong-account alerts rise, or when fewer planted signals reach an alert or fewer alerts open a deal. The volume measures assume that fewer alerts are better, which this data cannot say. A hit rate that rises because the removed alerts were the noise type is circular.", ""]
    rows_by = [("Alerts", bv["alerts"], lambda e: e["volume"]["alerts"]),
               ("Alerts per rep per day (mean over 2,920 rep-days)", f"{bv['mean_per_rep_day']:.3f}", lambda e: f"{e['volume']['mean_per_rep_day']:.3f}"),
               ("Most alerts on one rep-day before the cap", bv["max_pre_cap"], lambda e: e["volume"]["max_pre_cap"]),
               ("Digest items", bv["digest_items"], lambda e: e["volume"]["digest_items"]),
               ("Repeat alerts (within 14 days of an earlier alert on the account)", bv["repeat_alerts"], lambda e: e["volume"]["repeat_alerts"])]
    ems = []
    for e in R["experiments"]:
        m = experiment_metrics(e["result"], T, base)
        ems.append(m)
    rows = [[lab, num(b) if isinstance(b, int) else b] + [num(f(e)) if isinstance(f(e), int) else f(e) for e in R["experiments"]] for lab, b, f in rows_by]
    rows.append([f"Tied rows that passed intake and reach an alert (of {num(bm['tied_total'])})", bm["tied_reach"]] + [m["tied_reach"] for m in ems])
    rows.append(["Alerts on a wrong account or a non-account", bm["wrong_account"]] + [m["wrong_account"] for m in ems])
    rows.append(["Alerts lost against the baseline (of them planted)", "none"] + [f"{m['lost']} ({m['tied_lost']})" for m in ems])
    rows.append(["Alerts gained against the baseline (of them planted)", "none"] + [f"{m['gained']} ({m['tied_gained']})" for m in ems])
    def rate(g):
        return pct(g["hits"] / g["n"]) if g["n"] else "n/a"
    rows.append(["Hit rate of all alerts in the evaluation window, in-sample", f"{num(bw['hits'])} of {num(bw['units'])} ({pct(bw['rate'])})"] +
                [f"{num(e['cmp']['kept']['hits'] + e['cmp']['added']['hits'])} of {num(e['cmp']['kept']['n'] + e['cmp']['added']['n'])} ({pct((e['cmp']['kept']['hits'] + e['cmp']['added']['hits']) / (e['cmp']['kept']['n'] + e['cmp']['added']['n']))})" for e in R["experiments"]])
    rows.append(["Hit rate of the alerts removed, in-sample", "none"] + [f"{e['cmp']['removed']['hits']} of {e['cmp']['removed']['n']} ({rate(e['cmp']['removed'])})" for e in R["experiments"]])
    rows.append(["Hit rate of the alerts added, in-sample", "none"] + [f"{e['cmp']['added']['hits']} of {e['cmp']['added']['n']} ({rate(e['cmp']['added'])})" for e in R["experiments"]])
    out += ["## Side by side", "", table(["Measure", "Baseline"] + [f"{e['spec']['id']}: {e['spec']['title']}" for e in R["experiments"]], rows), "",
            "Hit rates cover alerts in the evaluation window only (arrivals up to the last date with a full outcome window). A removed or added alert is matched by account and day.", ""]
    for e, m in zip(R["experiments"], ems):
        spec, c, vol = e["spec"], e["cmp"], e["volume"]
        added_rate = 100 * c["added"]["hits"] / c["added"]["n"] if c["added"]["n"] else float("nan")
        kept_rate = c["kept"]["hits"] / c["kept"]["n"] if c["kept"]["n"] else float("nan")
        metrics = {"alerts_change": vol["alerts"] - bv["alerts"], "alerts_change_pct": 100 * (vol["alerts"] - bv["alerts"]) / bv["alerts"],
                   "wrong_account_change": m["wrong_account"] - bm["wrong_account"], "tied_reach_change": m["tied_reach"] - bm["tied_reach"],
                   "mean_per_rep_day": vol["mean_per_rep_day"], "digest_items": vol["digest_items"], "repeat_alerts": vol["repeat_alerts"],
                   "added_rate": added_rate, "kept_rate_minus_base": 100 * (kept_rate - bw["rate"])}
        rows = []
        for metric, lo, hi, words in spec["checks"]:
            val = metrics[metric]
            ok = lo <= val <= hi
            shown = f"{val:.3f}" if metric == "mean_per_rep_day" else (f"{val:.1f}" if isinstance(val, float) else val)
            rows.append([words, f"{lo:g} to {hi:g}", shown, "held" if ok else "did not hold"])
        held = sum(1 for r in rows if r[3] == "held")
        worse, better = [], []
        def cmp_line(label, new, old, lower_is_better, fmt="{:g}"):
            if new == old:
                return
            (better if (new < old) == lower_is_better else worse).append(f"{label} {fmt.format(old)} to {fmt.format(new)}")
        cmp_line("alerts per rep per day", round(vol["mean_per_rep_day"], 3), round(bv["mean_per_rep_day"], 3), True, "{:.3f}")
        cmp_line("most alerts on one rep-day before the cap", vol["max_pre_cap"], bv["max_pre_cap"], True)
        cmp_line("digest items", vol["digest_items"], bv["digest_items"], True)
        cmp_line("repeat alerts", vol["repeat_alerts"], bv["repeat_alerts"], True)
        cmp_line("wrong-account alerts", m["wrong_account"], bm["wrong_account"], True)
        cmp_line("planted signals that reach an alert", m["tied_reach"], bm["tied_reach"], False)
        if m["tied_lost"]:
            worse.append(f"{m['tied_lost']} alert(s) that the baseline sent on a planted signal are gone")
        new_hits, new_n = c["kept"]["hits"] + c["added"]["hits"], c["kept"]["n"] + c["added"]["n"]
        cmp_line("alerts in the window that opened a deal", new_hits, bw["hits"], False)
        cmp_line("in-sample hit rate of all alerts", round(100 * new_hits / new_n, 1), round(100 * bw["rate"], 1), False, "{:.1f}%")
        circular_held = sum(1 for r in rows if r[3] == "held" and "(circular" in r[0])
        out += [f"## Experiment {spec['id']}: {spec['title']}", "", f"Change: {spec['plain']}", "", "Hypothesis, written before the run:", ""]
        out += [f"- {h}" for h in spec["hypothesis"]] + ["",
                "The ranges were written with the baseline numbers in view, so they were not blind. The hypotheses and the results were committed minutes apart (`CHANGELOG.md` entries 26 and 27).", ""]
        if spec["id"] == "a":
            out += [f"Wording corrected after the run (`CHANGELOG.md` entry 32): the line on alerts per rep per day first said \"about a third of the baseline\", which is {bv['mean_per_rep_day'] / 3:.3f} and sits outside the range of 0.15 to 0.30 that was checked. The line now states the range. The ranges were not changed.", ""]
        out += [
                table(["Check", "Range", "Result", "Verdict"], rows), "",
                f"{held} of {len(rows)} checks held." + (f" Of those, {circular_held} {'is' if circular_held == 1 else 'are'} circular and shows nothing about better alerts." if circular_held else ""), "",
                f"Worse than the baseline: {'; '.join(worse) or 'nothing'}.", "",
                f"Better than the baseline: {'; '.join(better) or 'nothing'}.", "",
                f"Alerts on planted signals: {m['tied_lost']} lost against the baseline, {m['tied_gained']} gained. Alerts overall: {m['lost']} lost, {m['gained']} gained.", "",
                f"To watch: {spec['worse_to_watch']}", "",
                "In-sample, on synthetic data, not applied to `config.yaml`, and for the owner to decide.", ""]
    return "\n".join(out)


def lookahead_section(R):
    cfg, ctx, raw = R["cfg"], R["ctx"], R["raw"]
    cuts = [datetime(2026, 3, 15).date(), datetime(2026, 6, 30).date(), datetime(2026, 9, 15).date()]
    rows = []
    for cut in cuts:
        bad, n = lookahead.check(ctx, raw, cfg, cut)
        rows.append(["real pipeline", cut.isoformat(), num(lookahead.mutated_future_differs(ctx, raw, cut)), num(n), len(bad)])
    leaks = [("customer flag read from end-of-data outcomes", suppress, "is_customer", lambda c, a, d: any(x["outcome"] == "won" for x in c.deals_by_account.get(a, []))),
             ("do-not-contact date ignored", suppress, "is_dnc", lambda c, a, d: a in c.dnc)]
    for label, mod, name, fn in leaks:
        with mock.patch.object(mod, name, fn):
            bad, n = lookahead.check(ctx, raw, cfg, cuts[0])
        rows.append([f"leaky: {label}", cuts[0].isoformat(), num(lookahead.mutated_future_differs(ctx, raw, cuts[0])), num(n), len(bad)])
    with mock.patch.object(Context, "known", lambda self, acct, day: True):
        bad, n = lookahead.check(ctx, raw, cfg, cuts[0])
    rows.append(["leaky: accounts created later can be matched", cuts[0].isoformat(), num(lookahead.mutated_future_differs(ctx, raw, cuts[0])), num(n), len(bad)])
    return rows


def build(R, answer_dir, gcfg):
    cfg, result = R["cfg"], R["result"]
    P = cfg["backtest"]["permutations"]
    T = load_truth(answer_dir)
    dec = {d["row"]: d for d in result["decisions"]}
    raw_events = {}
    for n, r in enumerate(R["raw"], start=1):
        try:
            raw_events[n] = parse_ts(r["event_at"])
        except (ValueError, TypeError):
            pass
    out = ["# Validation against the answer file", "", SYNTH, "",
           "The answer file is `answer/signals_truth.csv`, written by the generator. The pipeline never reads it: a test fails if any pipeline code opens it. This page compares the two, with exact counts. "
           "Rebuilt by `python workflows/buying-signal-routing/run.py`.", "",
           "The suppression truth is computed by the generator with plain scans over the shared tables, written separately from the pipeline's rules, but from the same definitions. So the suppression check finds implementation errors, not wrong definitions.", ""]
    # 1 intake
    rows, unplanted = intake_section(dec, T)
    out += ["## 1. Intake", "", table(["Planted defect", "Rows", "Rejected, same reason", "Rejected, other reason", "Not rejected"], rows), "",
            f"Rejected rows with no planted defect: {num(sum(unplanted.values()))} ({reasons(unplanted)}).", ""]
    # 2 matching
    by_v, tot, in_c = match_section(dec, T, result["queue"])
    heads = ["Name variant", "Rows", "Auto-matched, right account", "Auto-matched, wrong account", "Queued for a person", "No account"]
    rows = []
    for v in sorted(by_v):
        c = by_v[v]
        rows.append([v, num(sum(c.values())), c["matched_right"], c["matched_wrong"] + c["matched_non_account"], c["queued"] + c["queued_non_account"], c["no_account_missed"] + c["no_account_right"]])
    rows.append(["all", num(sum(tot.values())), tot["matched_right"], tot["matched_wrong"] + tot["matched_non_account"], tot["queued"] + tot["queued_non_account"], tot["no_account_missed"] + tot["no_account_right"]])
    auto = tot["matched_right"] + tot["matched_wrong"] + tot["matched_non_account"]
    out += ["## 2. Matching", "",
            "For `non_account` rows the right answer is 'No account'. For all others it is the true account. 'No account' for a real account is a missed match. A queued row is not an error, it is the rule working; the table says how many rows needed a person.", "",
            table(heads, rows), "",
            f"- Auto-matched: {num(auto)}. Right: {num(tot['matched_right'])}. Wrong account: {num(tot['matched_wrong'])}. Companies that are not accounts matched to an account: {num(tot['matched_non_account'])}. Precision of auto-matches: {pct(tot['matched_right'] / auto)}.",
            f"- Real accounts queued for a person: {num(tot['queued'])}, of which the right account was among the candidates or the domain: {num(in_c)}. Real accounts not found (`no_account`): {num(tot['no_account_missed'])}.",
            f"- Companies that are not accounts: {num(tot['no_account_right'])} correctly unmatched, {num(tot['queued_non_account'])} queued for a person, {num(tot['matched_non_account'])} matched to an account by mistake.",
            "- A wrong domain on a website row with no company name cannot be seen by the rule. Those rows are the main source of wrong matches.", ""]
    feeds, afeed, queue = match_by_feed(dec, T, result)
    rows = []
    for f in sorted(feeds):
        a = afeed[f]
        rows.append([f, num(feeds[f]["auto"]), num(feeds[f]["right"]), pct(feeds[f]["right"] / feeds[f]["auto"]), num(a["alerts"]), num(a["wrong"]), pct(a["wrong"] / a["alerts"]) if a["alerts"] else "n/a"])
    n_alerts = len(result["alerts"])
    wrong_alerts = sum(c["wrong"] for c in afeed.values())
    weeks = len(list(daterange(cfg["window"]["start"], cfg["window"]["end"]))) / 7
    site = "site_analytics"
    wd = gcfg["feeds"][site]["variants"]["wrong_domain"]
    out += ["### Matching by feed, and what an alert on the wrong account costs", "",
            table(["Feed", "Auto-matched", "Right account", "Precision", "Alerts", "Alerts on a wrong account or a non-account", "Share of the feed's alerts"], rows), "",
            f"- Alert level: {num(wrong_alerts)} of {num(n_alerts)} alerts ({pct(wrong_alerts / n_alerts)}) sit on a wrong account or on a company that is not an account. {num(afeed[site]['wrong'])} of them are website visits, {pct(afeed[site]['wrong'] / afeed[site]['alerts'])} of the {num(afeed[site]['alerts'])} alerts from the website feed.",
            f"- Precision differs by feed: {pct(feeds[site]['right'] / feeds[site]['auto'])} on the website feed, and {pct(min(feeds[f]['right'] / feeds[f]['auto'] for f in feeds if f != site))} or better on each of the others.",
            f"- The precision mostly restates a generator setting: {pct(wd, 0)} of website rows are planted with a wrong domain and no company name (`generator_config.yaml`). The rule cannot see them. Real feeds have no such setting, and the number says little about them.",
            f"- Queue workload: {num(len(result['queue']))} rows a year for a person, about {len(result['queue']) / weeks:.1f} a week. {num(queue['a company that is not an account'])} of them ({pct(queue['a company that is not an account'] / len(result['queue']))}) are companies that are not accounts.", ""]
    # 3 dedupe
    cnt, why, fm, bursts = dedupe_section(dec, T, raw_events, cfg["dedupe"]["window_hours"])
    tested = cnt["found"] + cnt["wrong_link"] + cnt["missed"]
    out += ["## 3. Duplicates", "",
            table(["Second report of an event", "Rows"], [["found, linked to its own first report", cnt["found"]], ["removed, linked to a different event", cnt["wrong_link"]],
                                                          ["missed (passed dedupe)", cnt["missed"]], ["left earlier (intake, queue or unmatched), not testable", cnt["left_before_dedupe"]]]), "",
            f"Of {num(tested)} second reports that reached dedupe, {num(cnt['found'])} were found and {num(cnt['missed'])} missed. Why the misses: {reasons(why)}. The misses with event times more than {cfg['dedupe']['window_hours']} hours apart are by construction: the generator gives {pct(1 - gcfg['second_report_skew']['p_same_event_time'], 0)} of second reports an event time {gcfg['second_report_skew']['late_hours'][0]} to {gcfg['second_report_skew']['late_hours'][1]} hours from the first, against a {cfg['dedupe']['window_hours']}-hour window, so the rule cannot link them.", "",
            f"Distinct events merged by mistake: {num(fm['two distinct events on the true account'])} on the true account, and {num(fm['after a wrong account match'])} after a wrong account match (a website row with a wrong domain lands on another account and is merged with that account's own visit). Removed inside a planted burst, as intended: {num(fm['inside a planted burst (intended)'])}.", ""]
    full = [b for b, c in bursts.items() if c["reached"] == c["rows"]]
    one = [b for b in full if bursts[b]["kept"] == 1]
    out += [f"Bursts: {len(bursts)} planted. {len(full)} had every row matched to an account; of those, {len(one)} left exactly one signal after dedupe. Bursts that produced more than one alert: {sum(1 for c in bursts.values() if c['alerts'] > 1)}. Bursts that produced one alert: {sum(1 for c in bursts.values() if c['alerts'] == 1)}.", ""]
    # 4 suppression
    right, wrong, bad = suppression_section(dec, T)
    keys = sorted(set(right) | set(wrong))
    out += ["## 4. Suppression, in both directions", "",
            "Rows that reached the suppression stage, split by whether the match was right. 'Error' lines are the two directions: suppressed for no true reason, and passed although a true reason applied.", "",
            table(["Outcome", "Matched to the right account", "Matched to a wrong account or a non-account"], [[k, right[k], wrong[k]] for k in keys]), "",
            f"Alerts that should not have been sent: {reasons(bad) if bad else 'none'}.", ""]
    # 5 routing
    rc = routing_section(result, T)
    out += ["## 5. Routing", "", table(["Case", "Alerts"], [[k, v] for k, v in sorted(rc.items())]), "",
            f"Unrouted alerts: {num(len(result['unrouted']))}.", ""]
    # 6 effect
    funnel, split = effect_section(R, T, gcfg)
    bt = R["backtest"]
    rows, found = [], {}
    for typ in cfg["signal_types"]:
        planted = gcfg["types"][typ]["tied_fraction"]
        e, a = bt["eligible"][typ], bt["alerts"][typ]
        detected = e["p_value"] < 0.05 and e["lift"] > 1
        if planted > 0:
            verdict = "found" if detected else "not separable from chance"
        else:
            verdict = "false positive" if detected else "at chance, as planted"
        found[typ] = verdict
        rows.append([typ, pct(planted, 0), num(e["units"]), f"{e['lift']:.2f}", pfmt(e["p_value"], P), num(a["units"]), f"{a['lift']:.2f}", pfmt(a["p_value"], P), verdict])
    order_obs = sorted(cfg["signal_types"], key=lambda t: -bt["eligible"][t]["lift"])
    planted_pos = sorted([t for t in cfg["signal_types"] if gcfg["types"][t]["tied_fraction"] > 0], key=lambda t: -gcfg["types"][t]["tied_fraction"])
    obs_pos = sorted(planted_pos, key=lambda t: -bt["eligible"][t]["lift"])
    noise = [t for t in cfg["signal_types"] if gcfg["types"][t]["tied_fraction"] == 0]
    weakest = planted_pos[-1]
    out += ["## 6. Does the backtest rank the signal types as planted?", "",
            "Planted: a share of each type's signals was placed 3 to 40 days before a real new-business deal on the same account (`generator_config.yaml`). Two types have none, and one of them (`web_visit`) is the most frequent and scores highest in the rule on purpose. Detected means a shuffle result under 0.05 and a lift above 1. The test uses all signals that cleared suppression, which has the most signals per type. The alert columns are shown next to it.", "",
            table(["Type", "Planted tied share", "Cleared suppression", "Lift", "Chance gives this or more", "Alerts", "Lift", "Chance gives this or more", "Verdict"], rows), "",
            f"- Order of the planted types by tied share: {', '.join(planted_pos)}. Order by observed lift among them: {', '.join(obs_pos)}. Same order: {'yes' if obs_pos == planted_pos else 'no'}.",
            f"- Observed order of all five by lift: {', '.join(order_obs)}.",
            f"- Noise types: " + "; ".join(f"{t} lift {bt['eligible'][t]['lift']:.2f}, shuffle result {bt['eligible'][t]['p_value']:.3f}" for t in noise) + f". {weakest} was planted with a tied share of {pct(gcfg['types'][weakest]['tied_fraction'], 0)}: lift {bt['eligible'][weakest]['lift']:.2f}, shuffle result {bt['eligible'][weakest]['p_value']:.3f}, which is {'separable' if found[weakest] == 'found' else 'not separable'} from the noise types on this data.",
            f"- `web_visit` produces {pct(bt['alerts']['web_visit']['units'] / bt['alerts']['all']['units'], 0)} of the alerts, and its lift on alerts is {bt['alerts']['web_visit']['lift']:.2f} (shuffle result {pfmt(bt['alerts']['web_visit']['p_value'], P, 3)}).",
            "- No weight, threshold or rule was changed after these numbers were seen. Where a planted effect is not separable from chance, the rule is left as designed.", ""]
    acc, ov = bt["account_level"], account_level_overlap(R, T)
    rows = []
    for typ in ["all"] + cfg["signal_types"]:
        a, c = bt["alerts"][typ], acc[typ]
        planted = gcfg["types"][typ]["tied_fraction"] if typ != "all" else None
        flag = "all alerts" if planted is None else ("planted" if planted > 0 else "planted with no tie")
        under = c["p_value"] < 0.05 and c["lift"] > 1
        verdict = "under 0.05" if under else "not under 0.05"
        if planted == 0 and under:
            verdict += " (false positive: planted with no tie)"
        rows.append([typ, flag, num(a["units"]), pfmt(a["p_value"], P), num(c["units"]), c["hits"], f"{c['null_mean_hits']:.1f}", c["null_max_hits"], pfmt(c["p_value"], P), verdict])
    ac, al_ = acc["all"], bt["alerts"]["all"]
    noise_under = [t for t in cfg["signal_types"] if gcfg["types"][t]["tied_fraction"] == 0 and acc[t]["p_value"] < 0.05 and acc[t]["lift"] > 1]
    out += ["### The chance test: its floor and its unit", "",
            f"- A shuffle result written 'below 0.0005 (the floor of {num(P)} shuffles)' means that none of the {num(P)} shuffles reached the observed number of deals. It is the smallest value the test can give. It is not zero, and it does not say how small the chance is.",
            f"- The shuffle draws accounts from the eligible pool on the same date and fit band. It ignores that {num(al_['units'])} alerted account-days sit on {num(bt['alert_accounts'])} accounts, so alerts on one account are counted as independent.",
            f"- Account-level version: one unit per account, its first alert (or its first alert of the type), shuffled the same way. Whole rule: {num(ac['hits'])} of {num(ac['units'])} accounts opened a deal against a chance mean of {ac['null_mean_hits']:.1f} and a chance maximum of {ac['null_max_hits']}. Result: {pfmt(ac['p_value'], P)}. The whole-rule result stays at the floor, which is what the planted tied alerts give by construction.", "",
            table(["Group", "Planted", "Alert-level units", "Alert-level: chance gives this or more", "Account-level units", "Opened a deal", "Chance mean", "Chance maximum", "Account-level: chance gives this or more", "Verdict at account level"], rows), "",
            "- " + (f"At account level, {', '.join(noise_under)} falls under 0.05 although it was planted with no tie. Of the {num(ov[noise_under[0]][0])} accounts in that test, {num(ov[noise_under[0]][1])} also carry a tied alert of another type in the window. Five types are tested, and a result just under 0.05 can come up among five by chance. The alert-level test does not show it. The result for a noise type depends on the unit of the test." if noise_under else "No type that was planted with no tie falls under 0.05 at account level."), ""]
    ts = tied_split(R, T)
    halves = tied_by_half(R, T)
    srows = []
    for g in ["all"] + cfg["signal_types"]:
        r = ts[g]
        o = r["other"]
        srows.append([g, num(r["all"]["units"]), num(r["tied"]), f"{r['tied_hits']} of {r['tied']}", num(o["units"]), f"{o['hits']} of {o['units']}", pct(o["rate"]),
                      pct(o["matched_rate"]), f"{o['lift']:.2f}", pfmt(o["p_value"], P), f"{r['all']['lift']:.2f}"])
    al, ao = ts["all"], ts["all"]["other"]
    lead_max, win = gcfg["lead_days"]["max"], cfg["backtest"]["outcome_window_days"]
    expect = al["tied"] + ao["units"] * ao["matched_rate"]
    n_all = al["all"]["units"]
    planted_types = [t for t in cfg["signal_types"] if ts[t]["tied"] > 0]
    above = [t for t in planted_types if ts[t]["other"]["p_value"] < 0.05 and ts[t]["other"]["lift"] > 1]
    out += ["### What 'tied' counts", "",
            "The word 'tied' is used on six bases. A tied signal is one that the generator placed before a real new-business deal on the same account. Each count below is a different set of rows, and each sentence in the README and in this page names the one it uses.", "",
            table(["Base", "Count", "What it is"], [[a, num(b), c] for a, b, c in tied_bases(R, T, funnel)]), ""]
    out += ["### Alerts split into tied and not tied", "",
            f"A tied alert is an alert on a signal that the generator placed {gcfg['lead_days']['min']} to {lead_max} days before the creation date of a real new-business deal on the same account, and the alert is on that account. The longest lead ({lead_max} days) is shorter than the outcome window ({win} days), so a tied alert is inside the window of its own deal. It hits by construction. The not-tied group is evaluated like any other group, against comparable accounts on the same date and fit band.", "",
            table(["Type", "Alerts", "Tied alerts", "Tied: opened a deal", "Not tied alerts", "Not tied: opened a deal", "Not tied rate", "Not tied matched rate", "Not tied lift", "Not tied: chance gives this or more", "Lift on all alerts"], srows), "",
            f"- Tied alerts (base: tied alerts with a full {win}-day outcome window): {num(al['tied'])} of {num(n_all)} alerts in the window ({pct(al['tied'] / n_all)}). {num(al['tied_hits'])} of them opened a deal, by construction.",
            f"- Not tied alerts: {num(ao['units'])}. {num(ao['hits'])} opened a deal ({pct(ao['rate'])}), against {pct(ao['matched_rate'])} for matched comparable accounts. Lift {ao['lift']:.2f}, chance gives this many or more in {pfmt(ao['p_value'], P)} of the shuffles. That is the base rate.",
            f"- Check by arithmetic: tied alerts counted as hits plus every other alert at the matched comparable rate gives {expect:.0f} of {num(n_all)} ({pct(expect / n_all)}). Observed: {num(al['all']['hits'])} ({pct(al['all']['rate'])}). The whole-rule lift of {al['all']['lift']:.2f} is the share of planted signals among the alerts, written as a ratio.",
            "- Lift on the not tied alerts of the planted types: " + ", ".join(f"{t} {ts[t]['other']['lift']:.2f}" for t in planted_types) + (". " + (", ".join(above) + " has" if above else "None has") + " a shuffle result under 0.05 and a lift above 1 once the tied alerts are taken out."),
            "- Tied share of the alerts by half of the year (first half: arrivals before " + HALF_SPLIT.isoformat() + "): " + "; ".join(f"{h} {num(halves[h][0])} of {num(halves[h][1])} ({pct(halves[h][0] / halves[h][1])})" for h in ("first half", "second half")) + ". The matched rate in `reports/BACKTEST.md` falls over the same period.",
            "- What the backtest does show is narrower. The measuring code recovers a planted effect (the tied signals), it ranks the planted types in the planted order, and it finds no effect in the noise types. It does not show that the rule picks accounts that are better than the rest.", ""]
    rows = []
    for typ in cfg["signal_types"]:
        f = funnel.get(typ, Counter())
        s = split[typ]
        rows.append([typ, f["tied signals"], f["auto-matched to the right account"], f["survived dedupe"], f["survived suppression"], f["alerted"],
                     f"{s['tied']['hits']} of {s['tied']['n']}", f"{s['not tied']['hits']} of {s['not tied']['n']}"])
    tt = sum(f["tied signals"] for f in funnel.values())
    tm = sum(f["auto-matched to the right account"] for f in funnel.values())
    ts = sum(f["survived suppression"] for f in funnel.values())
    ta = sum(f["alerted"] for f in funnel.values())
    out += ["### Where the planted signals went, and how the tied signals did", "",
            "Base: tied first reports that passed intake. The last two columns are signals that cleared suppression and had a full 60-day window: tied (placed before a deal in the shared synthetic data) and not tied, with the number that opened a deal.", "",
            table(["Type", "Tied signals", "Auto-matched, right account", "Survived dedupe", "Survived suppression", "Alerted", "Tied: opened a deal", "Not tied: opened a deal"], rows), "",
            f"Of {num(tt)} tied first reports that passed intake, {num(ta)} ended as an alert on the right account ({pct(ta / tt)}). {num(tt - tm)} were not auto-matched to the right account, and {num(tm - ts)} more were removed by dedupe or suppression. Suppression removes a signal when the account already has an open deal, is a customer or is do-not-contact on the arrival date, which is the rule working as designed.", ""]
    fate, blockers = planted_fate(R, T)
    n_tied = sum(fate.values())
    order = ["matching: ambiguous", "matching: no_account", "dedupe: duplicate_cross_source", "dedupe: duplicate_same_feed", "suppression: do_not_contact",
             "suppression: existing_customer", "suppression: open_deal", "suppression: too_old", "suppression: recently_alerted", "scoring: below_threshold", "alert"]
    rows = [[k, fate[k], pct(fate[k] / n_tied)] for k in order if fate[k]] + [[k, v, pct(v / n_tied)] for k, v in sorted(fate.items()) if k not in order]
    rows.append(["all tied signals", n_tied, "100.0%"])
    behind = {}
    for k, v in blockers.items():
        typ = k[0] if isinstance(k, tuple) else k
        behind.setdefault(typ, [0, 0])
        behind[typ][0] += v
        if isinstance(k, tuple) and not k[1]:
            behind[typ][1] += v
    top = max(cfg["scoring"]["type_points"], key=cfg["scoring"]["type_points"].get)
    blocked = fate["suppression: recently_alerted"]
    out += ["### What happened to the planted signals", "",
            "Base: tied rows that passed intake (second reports included). Every one of them, and where it ended. A signal on the wrong account is counted where it ended.", "",
            table(["Where it ended", "Tied signals", "Share"], rows), "",
            f"Suppressed as recently alerted: {num(blocked)} of {num(n_tied)} tied rows that passed intake. The earlier alert on the same account that blocked each of them, by type, and how many of those earlier alerts were not themselves tied to a deal:", "",
            table(["Type of the earlier alert", "Tied signals blocked", "Earlier alert not tied"], [[k, v[0], v[1]] for k, v in sorted(behind.items(), key=lambda kv: -kv[1][0])]), "",
            f"The highest-weighted type is `{top}` ({cfg['scoring']['type_points'][top]} points) and it is the noise type. An earlier `{top}` alert blocked {num(behind.get(top, [0, 0])[0])} of the {num(blocked)} tied rows suppressed as recently alerted, and {num(behind.get(top, [0, 0])[1])} of those earlier alerts were not tied to any deal. The noise type displaces signals that matter. {num(fate['scoring: below_threshold'])} more tied rows fell below the threshold and {num(fate['matching: ambiguous'])} went to the ambiguous queue. {num(fate['alert'])} of the {num(n_tied)} tied rows that passed intake became alerts.", ""]
    # 7 look-ahead
    out += ["## 7. No-look-ahead mutation test", "",
            "Everything dated after the cut-off is changed (deals, closes, customers, accounts, do-not-contact dates, leave periods, later signals). Decisions and alert text dated on or before the cut-off are compared one by one. The three leaky lines make a rule read the future on purpose. They must fail.", "",
            table(["Pipeline", "Cut-off", "Rows changed after the cut-off", "Decisions compared", "Decisions that moved"], lookahead_section(R)), ""]
    cut = lookahead.BLIND_SPOT_CUT
    rows = []
    for f in lookahead.CURRENT_STATE_FIELDS:
        moved, n = lookahead.blind_spot(R["ctx"], R["raw"], cfg, cut, f)
        rows.append([f, cut.isoformat(), num(n), num(moved), pct(moved / n)])
    out += ["### What the mutation test does not protect", "",
            "Account owner, segment and name are current-state fields with no history in the shared data, like the fit fields (field workers and tooling). The pipeline reads them as they are today for every signal, and routing uses the current owner. The mutation test changes things by date, so it cannot reach them. The table shows the limit: each field below is changed for every account, and decisions dated on or before the cut-off move. A leak through these fields would pass the test above. The same would hold in a live run on a CRM that overwrites these fields without keeping history.", "",
            table(["Field changed for every account", "Cut-off", "Decisions compared", "Decisions that moved", "Share"], rows), ""]
    out += ["## What was set after the answer file existed", "",
            "The answer file was written by the same build as the pipeline, so none of this is blind or independent. What changed after looking at counts that involve it:", "",
            "- Matching: the score floor was applied to the real score, and an exact name now wins over a near-identical sibling. Both are in CHANGELOG 4.",
            "- Monitor thresholds were made noise-aware after the first run raised many flags on quiet feeds (CHANGELOG 10).",
            "- Type points, the alert threshold, freshness, fit and stacking were set in the design and have not changed since.", ""]
    return "\n".join(out)
