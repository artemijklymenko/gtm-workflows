"""FLOW.md, the summary numbers, and the step-to-cut table."""
import re
from collections import Counter
from pathlib import Path

from .analysis import distribution, exception_waits, order_facts, pct
from .config import BUILD

IDENT = {  # unit -> identifiers whose lines count as its complexity
    "trim_whitespace": ["trim_whitespace", "_walk_strings"],
    "normalise_country": ["normalise_country", "country_aliases"],
    "title_case_name": ["title_case_name", "name_case_is_safe", "name_particles"],
    "upper_postcode": ["upper_postcode"],
    "PAYMENT_AMOUNT_MISMATCH": ["PAYMENT_AMOUNT_MISMATCH", "add_payment", "amount_tolerance"],
    "DUPLICATE_STAFF_NO": ["DUPLICATE_STAFF_NO"],
    "STAFF_NO_FORMAT": ["STAFF_NO_FORMAT", "staff_no_pattern"],
    "QTY_OUT_OF_RANGE": ["QTY_OUT_OF_RANGE", "qty_min", "qty_max"],
    "ACCOUNT_NOT_FOUND": ["ACCOUNT_NOT_FOUND", "known_accounts"],
    "OUT_OF_STOCK": ["OUT_OF_STOCK", "stock_override", "_stock_available", "reservations"],
    "CUSTOMS_MISSING": ["CUSTOMS_MISSING", "customs_fields"],
    "DOUBLE_PAYMENT": ["DOUBLE_PAYMENT"],
}


def _source_lines(names):
    n = 0
    for p in sorted((BUILD / "fulfil").glob("*.py")) + [BUILD / "config.yaml"]:
        if p.name in ("gen_inputs.py", "reports.py", "validation.py", "runbook.py"):
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if any(x in line for x in names):
                n += 1
    return n


GUARDS = {"QTY_OUT_OF_RANGE": "stops a value the batch builder cannot read"}


def cut_table(store):
    fires = Counter()
    for r in store.q("SELECT code, COUNT(*) n FROM exceptions GROUP BY code"):
        fires[r["code"]] = r["n"]
    for r in store.q("SELECT rule, COUNT(*) n FROM fixes WHERE applied=1 GROUP BY rule"):
        fires[r["rule"]] = r["n"]
    rows = []
    for unit, names in IDENT.items():
        lines = _source_lines(names)
        rows.append((unit, fires.get(unit, 0), lines, fires.get(unit, 0) / lines if lines else 0.0))
    rows.sort(key=lambda r: (round(r[3], 6), r[1], r[0]))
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
        "exceptions": n_exc, "exceptions_top3_share": round(100 * top3 / n_exc, 1) if n_exc else 0.0, "exceptions_open": sum(v["open"] for v in waits.values()),
        "batch_files": int(batches["files"]), "batch_lines": int(batches["lines"]), "vendor_calls": calls["n"], "vendor_call_failures": int(calls["bad"]), "holding_list_lines": n_hold, "lines_found_by_lookup": n_lookup,
        "max_jobs_per_key": max(per.values()) if per else 0, "max_jobs_per_key_ignoring_mode": ignore_mode["max_jobs_per_key"], "control_max_jobs_per_key": ignore_mode["control"]["max_jobs_per_key"], "control_keys_doubled": ignore_mode["control"]["keys_with_more_than_one_job"], "control_jobs": ignore_mode["control"]["jobs"], "orders_shipped": states["shipped"],
        "recon_findings": sum(rc.values()), "alerts": store.one("SELECT COUNT(*) n FROM alerts")["n"],
        "refused_transitions": store.one("SELECT COUNT(*) n FROM refused")["n"], "autofix_applied": store.one("SELECT COUNT(*) n FROM fixes WHERE applied=1")["n"], "autofix_skipped": store.one("SELECT COUNT(*) n FROM fixes WHERE applied=0")["n"],
        "cut_unit": next(c for c in cut if c[0] not in GUARDS)[0], "cut_fires": next(c for c in cut if c[0] not in GUARDS)[1], "cut_lines": next(c for c in cut if c[0] not in GUARDS)[2],
        "cut_lowest_measured": cut[0][0], "cut_lowest_fires": cut[0][1], "cut_lowest_lines": cut[0][2],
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
          "Orders with no exception only, then all orders. Hours, nearest-rank percentiles. The wait for the 14:00 cut-off is most of the time to submission by design.", "",
          "| Measure | Orders | Median | 90th percentile | Longest |", "|---|---|---|---|---|"]
    for name, d in (("Payment to vendor submission, no exception", d_sub_clean), ("Payment to vendor submission, all", d_sub_all), ("Payment to shipped, no exception", d_ship_clean), ("Payment to shipped, all", d_ship_all)):
        L.append(f"| {name} | {d['n']} | {f1(d['median'])} | {f1(d['p90'])} | {f1(d['max'])} |")
    L += ["", "## Exceptions by reason", "", "| Reason code | Owner | Raised | Closed | Open at the end | Median hours waited (closed) | Longest open, hours |", "|---|---|---|---|---|---|---|"]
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
    L += ["", "## Which rule earns its place least", "",
          "Complexity here is the number of lines in `fulfil/*.py` and `config.yaml` that mention the rule or fix, or its helpers. Firing is how many exception rows or applied fixes it produced. Lowest firing per line first, and on a tie the one that fired least. A rule marked as a guard is not offered as the cut, because it stops a value that the batch builder cannot read.", "",
          "| Rule or fix | Fired | Lines that mention it | Fired per line |", "|---|---|---|---|"]
    for u, f_, l_, r_ in cut:
        L.append(f"| {u}{' (guard)' if u in GUARDS else ''} | {f_} | {l_} | {r_:.2f} |")
    L.append("")
    return "\n".join(L), s
