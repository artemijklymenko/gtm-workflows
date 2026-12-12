"""FLOW.md, the summary numbers, and the step-to-cut table."""
import re
from collections import Counter
from datetime import timedelta
from pathlib import Path

from .analysis import distribution, exception_waits, order_facts, pct
from .config import BUILD, dt, hours

# A judgement, not a measurement. The table below gives the facts it rests on.
CUT_JUDGED = "ACCOUNT_NOT_FOUND"
CUT_REASON = ("It never holds an order, and every row it raised was closed by someone acknowledging it, with nothing changed on the order. "
              "The other rules closed by acknowledgement alone each point to money or a vendor follow-up (a refund, a reprint, a return, a tracking number) that someone must act on.")


def cut_table(store):
    """Per exception rule: rows raised, whether it blocks the order, rows closed by acknowledgement alone."""
    rows = []
    for r in store.q("SELECT code, MAX(blocking) blocking, COUNT(*) n, SUM(CASE WHEN resolution LIKE 'acknowledged by%' THEN 1 ELSE 0 END) ack FROM exceptions GROUP BY code ORDER BY code"):
        rows.append((r["code"], r["n"], "yes" if r["blocking"] else "no", r["ack"]))
    rows.sort(key=lambda r: (r[2] == "yes", -r[3], r[0]))
    return rows


def f1(x):
    return "n/a" if x is None else f"{x:.1f}"


def build(cfg, store, vendor, facts, res, ignore_mode, as_of):
    paths = Counter(f["path"] for f in facts)
    n = len(facts)
    clean = lambda r: r["path"] in ("straight_through", "auto_fixed")
    d_sub_clean = distribution(facts, "paid_at", "first_submitted_at", clean)
    d_sub_all = distribution(facts, "paid_at", "first_submitted_at")
    d_ship_clean = distribution(facts, "paid_at", "shipped_at", clean)
    d_ship_all = distribution(facts, "paid_at", "shipped_at")
    waits = exception_waits(store, as_of)
    ch, cm = (int(x) for x in cfg["sim"]["cutoff"].split(":"))
    to_cut, after_cut = [], []
    for r in facts:
        if clean(r) and r["paid_at"] and r["first_submitted_at"]:
            p_, sub = dt(r["paid_at"]), dt(r["first_submitted_at"])
            cut = p_.replace(hour=ch, minute=cm, second=0)
            if p_ > cut:
                cut += timedelta(days=1)
            to_cut.append(hours(p_, cut))
            after_cut.append(hours(cut, sub))
    n_exc = sum(v["n"] for v in waits.values())
    top3 = sum(sorted((v["n"] for v in waits.values()), reverse=True)[:3])
    states = Counter(f["state"] for f in facts)
    cut = cut_table(store)
    calls = store.one("SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN ok=0 THEN 1 ELSE 0 END),0) bad FROM calls")
    batches = store.one("SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN n_lines>0 THEN 1 ELSE 0 END),0) files, COALESCE(SUM(n_lines),0) lines FROM batches")
    n_hold = store.one("SELECT COUNT(DISTINCT key) n FROM holding_log")["n"]
    n_lookup = store.one("SELECT COUNT(*) n FROM lines WHERE via_lookup=1")["n"]
    per = vendor.jobs_per_key()
    rc = Counter(r["check_name"] for r in store.q("SELECT check_name FROM recon"))
    rows_wait = {c: v for c, v in waits.items()}
    s = {
        "orders": n, "straight_through": paths["straight_through"], "auto_fixed": paths["auto_fixed"], "needed_a_person": paths["needed_a_person"], "cancelled_by_buyer": paths["cancelled_by_buyer"], "not_paid": paths["not_paid"],
        "share_no_person": round(100 * (paths["straight_through"] + paths["auto_fixed"]) / n, 1) if n else 0.0,
        "share_straight": round(100 * paths["straight_through"] / n, 1) if n else 0.0,
        "sub_clean_n": d_sub_clean["n"], "sub_clean_median_h": round(d_sub_clean["median"], 1) if d_sub_clean["n"] else None, "sub_clean_p90_h": round(d_sub_clean["p90"], 1) if d_sub_clean["n"] else None,
        "ship_clean_n": d_ship_clean["n"], "ship_clean_median_h": round(d_ship_clean["median"], 1) if d_ship_clean["n"] else None, "ship_clean_p90_h": round(d_ship_clean["p90"], 1) if d_ship_clean["n"] else None,
        "sub_clean_wait_for_cutoff_median_h": round(pct(to_cut, 50), 1), "sub_clean_after_cutoff_median_h": round(pct(after_cut, 50), 1),
        "exceptions": n_exc, "exceptions_top3_share": round(100 * top3 / n_exc, 1) if n_exc else 0.0, "exceptions_open": sum(v["open"] for v in waits.values()),
        "batch_files": int(batches["files"]), "batch_lines": int(batches["lines"]), "vendor_calls": calls["n"], "vendor_call_failures": int(calls["bad"]), "holding_list_lines": n_hold, "lines_found_by_lookup": n_lookup,
        "max_jobs_per_key": max(per.values()) if per else 0, "max_jobs_per_key_ignoring_mode": ignore_mode["max_jobs_per_key"], "control_max_jobs_per_key": ignore_mode["control"]["max_jobs_per_key"], "control_keys_doubled": ignore_mode["control"]["keys_with_more_than_one_job"], "control_jobs": ignore_mode["control"]["jobs"], "orders_shipped": states["shipped"],
        "recon_findings": sum(rc.values()), "alerts": store.one("SELECT COUNT(*) n FROM alerts")["n"],
        "refused_transitions": store.one("SELECT COUNT(*) n FROM refused")["n"], "autofix_applied": store.one("SELECT COUNT(*) n FROM fixes WHERE applied=1")["n"], "autofix_skipped": store.one("SELECT COUNT(*) n FROM fixes WHERE applied=0")["n"],
        "cut_unit": CUT_JUDGED, "cut_fires": next(c for c in cut if c[0] == CUT_JUDGED)[1], "cut_acknowledged": next(c for c in cut if c[0] == CUT_JUDGED)[3],
    }
    L = ["# Flow report", "",
         f"Run on the synthetic data, as of {cfg['as_of']}. All times are on the simulated clock (15-minute ticks, a 14:00 daily cut-off, vendor delays drawn from the ranges in `config.yaml`). They describe the simulation, not a real process.", "",
         "## Orders by final path", "",
         "A path is decided in this order: any exception row (a person had to act) first, then cancelled by the buyer, then never paid, then auto-fixed, then straight through.", "",
         "| Path | Orders | Share of all orders |", "|---|---|---|"]
    names = {"straight_through": "Straight through", "auto_fixed": "Auto-fixed, no person", "needed_a_person": "Needed a person", "cancelled_by_buyer": "Cancelled by the buyer, no exception", "not_paid": "Not paid"}
    for k in ("straight_through", "auto_fixed", "needed_a_person", "cancelled_by_buyer", "not_paid"):
        L.append(f"| {names[k]} | {paths[k]} | {100 * paths[k] / n:.1f}% |")
    L += ["", f"{s['share_no_person']}% of the {n} orders needed no person (straight through plus auto-fixed). Orders still in flight on {cfg['as_of']} count in their path so far.", "",
          "## Time from payment, on the simulated clock", "",
          "Orders with no exception only, then all orders. Hours, nearest-rank percentiles. The wait for the daily cut-off is most of the time to submission, by design: a paid order waits for the next batch. No comparison with any manual process is made or implied. Payment to shipped is mostly the vendor delay ranges in `config.yaml`.", "",
          "| Measure | Orders | Median | 90th percentile | Longest |", "|---|---|---|---|---|"]
    for name, d in (("Payment to vendor submission, no exception", d_sub_clean), ("Payment to vendor submission, all", d_sub_all), ("Payment to shipped, no exception", d_ship_clean), ("Payment to shipped, all", d_ship_all)):
        L.append(f"| {name} | {d['n']} | {f1(d['median'])} | {f1(d['p90'])} | {f1(d['max'])} |")
    L += ["", f"For orders with no exception, the median wait from payment to the next {cfg['sim']['cutoff']} cut-off is {s['sub_clean_wait_for_cutoff_median_h']} hours. The median from the cut-off to the recorded submission is {s['sub_clean_after_cutoff_median_h']} hours.", "",
          "## Exceptions by reason", "", "The waits below are set by the scripted answer delays in `inputs/resolutions.jsonl`. They describe the simulation. They are not a result about any support team.", "",
          "| Reason code | Owner | Raised | Closed | Open at the end | Median hours waited (closed) | Longest open, hours |", "|---|---|---|---|---|---|---|"]
    for c, v in sorted(rows_wait.items(), key=lambda kv: (-kv[1]["n"], kv[0])):
        L.append(f"| {c} | {v['owner']} | {v['n']} | {v['resolved']} | {v['open']} | {f1(pct(v['waits'], 50))} | {f1(max(v['open_waits']) if v['open_waits'] else None)} |")
    L += ["", f"Three reasons make up {s['exceptions_top3_share']}% of the {n_exc} exceptions. People answer on the delays in `inputs/resolutions.jsonl`, which are generated, so the waits describe those delays and not real support teams.", "",
          "## Vendor side", "",
          f"- Batch files cut: {s['batch_files']}, carrying {s['batch_lines']} lines in total (a redriven line is counted each time it is cut).",
          f"- Vendor calls: {calls['n']}, of which {int(calls['bad'])} failed (unreachable, or the answer was lost).",
          f"- Lines that went to the holding list at some point: {n_hold}.",
          f"- Lines recorded as submitted after a restart or a lost answer, found by looking the key up: {n_lookup}.",
          f"- Most vendor jobs for one key, with a vendor that honours keys: {s['max_jobs_per_key']}.",
          f"- The same run against a vendor that ignores keys: most jobs for one key {ignore_mode['max_jobs_per_key']}, orders shipped {ignore_mode['orders_shipped']}, exceptions {ignore_mode['exceptions']}.",
          f"- Negative control: the same keys-ignored run with the lookup before a resend switched off. Most jobs for one key {ignore_mode['control']['max_jobs_per_key']}, {ignore_mode['control']['keys_with_more_than_one_job']} keys with more than one job, {ignore_mode['control']['jobs']} jobs for {ignore_mode['control']['keys']} keys. The pipeline's lookup, not the vendor stand-in, is what keeps the count at one.", "",
          "## Reconciliation findings, all days", "", "| Check | Findings | Still open at the end |", "|---|---|---|"]
    for c in sorted(rc):
        L.append(f"| {c} | {rc[c]} | {store.one('SELECT COUNT(*) n FROM recon WHERE check_name=? AND open=1', (c,))['n']} |")
    L += ["", "## Monitor alerts", "", "| Signal | Started | Cleared | Detail |", "|---|---|---|---|"]
    for a in store.q("SELECT * FROM alerts ORDER BY id"):
        L.append(f"| {a['signal']} | {a['started_at']} | {a['cleared_at'] or 'still open'} | {a['detail']} |")
    L += ["", "## The step to cut, as a judgement", "",
          "This is a judgement, not a score. Counting how often a rule fires says little about what it protects, so the table gives the facts a reader needs to disagree. Only rules that do not block the order are candidates, because a blocking rule stops a bad order from reaching the vendor.", "",
          "| Reason code | Rows raised | Blocks the order | Closed by acknowledgement alone |", "|---|---|---|---|"]
    for u, f_, b_, a_ in cut:
        L.append(f"| {u} | {f_} | {b_} | {a_} |")
    L += ["", f"Judgement: cut {CUT_JUDGED}. {CUT_REASON}", ""]
    return "\n".join(L), s
