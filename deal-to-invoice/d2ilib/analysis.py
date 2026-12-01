"""Numbers for the reports. Everything is computed from simulation results; nothing is typed in."""
import math
from collections import Counter
from datetime import date, datetime, timedelta

from .config import FAULT_NAMES, fault_profile
from .money import D
from .reconcile import reconcile
from .sender import PERSON
from .simulate import check_invariants, deal_state, issued_at, run_pipeline

SIGNALS = ("queue_age", "error_rate", "recon_gap")


def pct(values, p):
    """Nearest-rank percentile."""
    v = sorted(values)
    return v[max(0, math.ceil(p / 100 * len(v)) - 1)] if v else None


def stats(values):
    if not values:
        return {"n": 0}
    v = sorted(values)
    return {"n": len(v), "median": pct(v, 50), "mean": sum(v) / len(v), "p90": pct(v, 90), "max": v[-1], "min": v[0]}


def has_quote(rec):
    return "no_accepted_quote" not in rec.reasons_at_close


def lag_rows(res):
    """One row per deal with an accepted quote: group (ready_at_close or waited), lag in days from close to invoice 1 created in finance (None if not issued).
    Deals without an accepted quote can never be invoiced and are not part of any lag figure."""
    rows = []
    for d, rec in sorted(res.recs.items()):
        if not has_quote(rec):
            continue
        at = issued_at(res, d)
        rows.append({"deal_id": d, "group": "ready" if rec.ready_at_close else "waited", "reasons": rec.reasons_at_close,
                     "lag_days": (at - rec.closed_at).total_seconds() / 86400 if at else None, "state": deal_state(res, d)})
    return rows


def baseline_lags(inputs, deal_ids):
    return {d: int(inputs.baseline[d]["lag_days"]) for d in deal_ids}


def lag_tables(runs, inputs, small, tick_minutes=15):
    """Lag by group for the primary run, the no-fault run and the pooled seeds, plus the baseline on all deals with a quote.

    `ready_zero` counts ready deals whose invoice 1 was stamped in the very tick of the close (lag exactly 0). That is zero by construction, not a finding:
    close times fall on the tick grid and processing takes no simulated time. `aligned` counts close times that sit exactly on the grid."""
    primary = lag_rows(runs["primary"])
    out = {"groups": {}}
    secs = [(t.hour * 60 + t.minute) * 60 + t.second for t in inputs.close_times.values()]
    out["aligned"] = {"deals": len(secs), "on_tick": sum(x % (tick_minutes * 60) == 0 for x in secs)}
    ready_pairs = [r["lag_days"] for run in [runs["primary"]] + runs["pooled"] for r in lag_rows(run) if r["group"] == "ready"]
    out["ready"] = {"zero": sum(1 for r in primary if r["group"] == "ready" and r["lag_days"] == 0),
                    "delayed": sorted(round(r["lag_days"] * 1440) for r in primary if r["group"] == "ready" and r["lag_days"]),
                    "not_issued": sum(1 for r in primary if r["group"] == "ready" and r["lag_days"] is None),
                    "pairs": len(ready_pairs), "pairs_zero": sum(1 for x in ready_pairs if x == 0),
                    "pairs_delayed": sum(1 for x in ready_pairs if x), "pairs_not_issued": sum(1 for x in ready_pairs if x is None),
                    "nofault_zero": sum(1 for r in lag_rows(runs["nofault"]) if r["group"] == "ready" and r["lag_days"] == 0),
                    "nofault_ready": sum(1 for r in lag_rows(runs["nofault"]) if r["group"] == "ready")}
    base = baseline_lags(inputs, [r["deal_id"] for r in primary])
    for g in ("ready", "waited", "all"):
        sel = [r for r in primary if g == "all" or r["group"] == g]
        pooled = [r2["lag_days"] for run in runs["pooled"] for r2 in lag_rows(run) if (g == "all" or r2["group"] == g) and r2["lag_days"] is not None]
        nofault = [r["lag_days"] for r in lag_rows(runs["nofault"]) if (g == "all" or r["group"] == g) and r["lag_days"] is not None]
        out["groups"][g] = {"deals": len(sel), "small": len(sel) < small,
                            "primary": stats([r["lag_days"] for r in sel if r["lag_days"] is not None]),
                            "not_issued": sum(1 for r in sel if r["lag_days"] is None),
                            "nofault": stats(nofault), "pooled": stats(pooled),
                            "baseline": stats([base[r["deal_id"]] for r in sel])}
    out["ready_minutes"] = stats([r["lag_days"] * 1440 for r in primary if r["group"] == "ready" and r["lag_days"] is not None])
    out["primary_rows"], out["baseline"] = primary, base
    out["pooled_seeds"] = len(runs["pooled"])
    return out


def detection(res, start, end):
    """Time from the window start, and from the first affected invoice, to the first monitor alert and the first reconciliation finding."""
    affected = sorted(e["ready_at"] for e in res.expected.values() if start <= e["ready_at"] <= end)
    first_ready = affected[0] if affected else None
    horizon = end + timedelta(days=3)          # an alert later than this is not about this window
    alerts = {s: res.monitor.first_after(s, start, horizon) for s in SIGNALS}
    recon_first = None
    for t, findings in res.recon_runs:
        if start <= t <= horizon and any(f.kind == "missing" and f.queue_state not in PERSON and res.expected[f.key]["ready_at"] >= start for f in findings):
            recon_first = t
            break
    mon_first = min([t for t in alerts.values() if t], default=None)
    def hrs(t, ref):
        return None if t is None or ref is None else (t - ref).total_seconds() / 3600
    affected_deals = len({e["deal_id"] for e in res.expected.values() if start <= e["ready_at"] <= end})
    return {"window": (start, end), "affected_invoices": len(affected), "affected_deals": affected_deals, "first_ready": first_ready, "alerts": alerts, "monitor_first": mon_first, "recon_first": recon_first,
            "monitor_from_start_h": hrs(mon_first, start), "monitor_from_ready_h": hrs(mon_first, first_ready),
            "recon_from_start_h": hrs(recon_first, start), "recon_from_ready_h": hrs(recon_first, first_ready),
            "alert_hours_in_window": {s: sum(1 for t, sig, _ in res.monitor.alerts if sig == s and start <= t <= end + timedelta(days=3)) for s in SIGNALS},
            "alert_hours_outside": {s: sum(1 for t, sig, _ in res.monitor.alerts if sig == s and not (start <= t <= end + timedelta(days=3))) for s in SIGNALS},
            "first_ready_after_start_h": hrs(first_ready, start),
            "recon_read_failures": res.recon_failed}


def period_facts(res, crm, cfg):
    """Facts about billed periods in the primary run: the shortest ones, how many invoices are created in finance at close for a future date, and a
    worked one-day stub (a deal in this data, billed from the last day of March: the first invoice covers one day)."""
    from datetime import timedelta as _td
    from .builder import build_invoices
    items = []
    for k, i in sorted(res.sender.items.items()):
        p = i.payload
        days = (date.fromisoformat(p["period_end"]) - date.fromisoformat(p["period_start"])).days + 1
        items.append((days, D(p["net"]), p["deal_id"], p["period_no"], p["period_count"]))
    items.sort(key=lambda x: (x[0], x[2], x[3]))
    snap = res.finance.snapshot()
    per_deal = Counter(i["deal_id"] for i in snap)
    out = {"shortest": items[:3], "invoices": len(snap), "scheduled": sum(1 for i in snap if i["status"] == "scheduled"),
           "most_per_deal": max(per_deal.values()) if per_deal else 0, "example": None}
    for d, rec in sorted(res.recs.items()):
        if rec.ready_at is None:
            continue
        q = res.store.lines(crm.quote_by_deal[d]["quote_id"])
        rec_lines = [ln for ln in q if ln["kind"] == "recurring"]
        freq = rec_lines[0]["billing_frequency"] if rec_lines else ""
        if freq in ("monthly", "quarterly") and cfg["builder"]["prorate_first_period"][freq]:
            start = date(2026, 3, 31)
            inv = build_invoices(d, crm, res.store, cfg, start - _td(days=cfg["builder"]["service_start_offset_days"]))[0]
            days = (date.fromisoformat(inv["period_end"]) - date.fromisoformat(inv["period_start"])).days + 1
            out["example"] = {"deal": d, "freq": freq, "start": start.isoformat(), "days": days, "net": D(inv["net"]), "periods": inv["period_count"]}
            break
    return out


def detection_spread(dets):
    """Spread of the detection times over several runs of the same scenario. A run with no invoice that became ready inside the window has no traffic and nothing to detect."""
    def col(key):
        v = sorted(d[key] for d in dets if d[key] is not None)
        return {"n": len(v), "min": v[0] if v else None, "median": pct(v, 50) if v else None, "max": v[-1] if v else None}
    return {"runs": len(dets), "with_traffic": sum(1 for d in dets if d["affected_invoices"]), "affected": col("affected_invoices"),
            "monitor_from_start_h": col("monitor_from_start_h"), "monitor_from_ready_h": col("monitor_from_ready_h"),
            "recon_from_start_h": col("recon_from_start_h"), "recon_from_ready_h": col("recon_from_ready_h"),
            "first_ready_after_start_h": col("first_ready_after_start_h")}


def all_window_alerts(res, windows):
    """Alert-hours per signal inside any known fault window (plus 3 days to recover) and outside all of them."""
    def inside(t):
        return any(a <= t <= b + timedelta(days=3) for a, b in windows)
    return {s: (sum(1 for t, sig, _ in res.monitor.alerts if sig == s and inside(t)), sum(1 for t, sig, _ in res.monitor.alerts if sig == s and not inside(t))) for s in SIGNALS}


def readiness(res):
    rows = res.fix_rows
    recs = res.recs
    by_reason = Counter(r["reason"] for r in rows)
    by_owner = Counter(r["owner_role"] for r in rows)
    waits = [(r["resolved_at"] - r["opened_at"]).total_seconds() / 3600 for r in rows if r["resolved_at"]]
    quoted = {d: r for d, r in recs.items() if has_quote(r)}
    deal_waits = [(rec.ready_at - rec.closed_at).total_seconds() / 3600 for rec in quoted.values() if not rec.ready_at_close and rec.ready_at]
    ready = sum(r.ready_at_close for r in recs.values())
    return {"deals": len(recs), "ready_at_close": ready, "ready_share_pct": 100 * ready / len(recs) if recs else 0.0,
            "fix_deals": sum(not r.ready_at_close for r in recs.values()),
            "no_quote_deals": len(recs) - len(quoted), "quoted_deals": len(quoted),
            "quoted_ready": sum(r.ready_at_close for r in quoted.values()), "quoted_fix": sum(not r.ready_at_close for r in quoted.values()),
            "rows": len(rows), "quoted_rows": sum(1 for r in rows if r["reason"] != "no_accepted_quote"),
            "by_reason": dict(sorted(by_reason.items(), key=lambda x: (-x[1], x[0]))), "by_owner": dict(sorted(by_owner.items())),
            "row_wait_h": stats(waits), "deal_wait_h": stats(deal_waits),
            "reasons_per_deal": dict(sorted(Counter(len(r.reasons_at_close) for r in recs.values()).items())),
            "warned_deals": sum(1 for r in recs.values() if r.warnings), "warnings": sorted((d, w[0], w[1]) for d, r in recs.items() for w in r.warnings)}


def amount_comparison(crm, cfg, deal_ids):
    """The deal amount against the quote values, on the raw shared data, for deals with an accepted quote.

    `amount_eur` is an annual recurring value (data/README.md). The quote total adds the term and the one-time lines, so it is expected to differ.
    Counts are given for the quote total (the comparison the review made) and for the quote's annual recurring value (the one the data ties to the deal)."""
    c = cfg["report"]
    ab, pc, tol = D(str(c["compare_abs_eur"])), D(str(c["compare_pct"])), D(str(cfg["gate"]["deal_amount_check"]["tolerance_pct"]))
    out = {"deals": len(deal_ids), "total_gt_abs": 0, "total_gt_pct": 0, "annual_gt_abs": 0, "annual_gt_pct": 0, "annual_gt_tol": 0,
           "term_not_12": 0, "with_one_time": 0, "worst_total": None}
    for d in deal_ids:
        q, amount = crm.quote_by_deal[d], D(crm.deals[d]["amount_eur"])
        total, annual = D(q["total_contract_value_eur"]), D(q["net_annual_recurring_eur"])
        out["total_gt_abs"] += abs(total - amount) > ab
        out["total_gt_pct"] += abs(total - amount) > amount * pc / 100
        out["annual_gt_abs"] += abs(annual - amount) > ab
        out["annual_gt_pct"] += abs(annual - amount) > amount * pc / 100
        out["annual_gt_tol"] += abs(annual - amount) > amount * tol / 100
        out["term_not_12"] += q["term_months"] != "12"
        out["with_one_time"] += D(q["one_time_total_eur"]) > 0
        if out["worst_total"] is None or abs(total - amount) > out["worst_total"][0]:
            out["worst_total"] = (abs(total - amount), d, amount, total, q["term_months"])
    return out


def chaos_matrix(cfg, crm, inputs, store_factory, workdir, honors=True):
    """Run every fault profile at every chaos seed against a finance stand-in that honors idempotency keys (honors=True) or ignores them.
    Returns one row per profile."""
    out = []
    for profile in [[n] for n in FAULT_NAMES] + [FAULT_NAMES]:
        label = profile[0] if len(profile) == 1 else "all faults together"
        agg = {"profile": label, "honors": honors, "runs": 0, "held": 0, "violations": 0, "states": Counter(), "stats": Counter(), "found_by_key": 0,
               "created_min": None, "created_max": 0, "sender_dups": 0, "delivery_extras": 0, "recon_dups": 0, "dead_lettered": 0}
        for seed in cfg["chaos"]["seeds"]:
            r = run_pipeline(cfg, crm, inputs, store_factory, workdir, seed=seed, faults=fault_profile(cfg, profile), name="chaos", honors=honors)
            v = check_invariants(r)
            agg["runs"] += 1
            agg["held"] += not v
            agg["violations"] += len(v)
            for d in r.recs:
                agg["states"][deal_state(r, d)] += 1
            for k, n in r.finance.stats.items():
                agg["stats"][k] += n
            agg["found_by_key"] += sum(1 for i in r.sender.items.values() if i.how == "found_by_key")
            c = r.finance.stats["created"]
            agg["created_min"] = c if agg["created_min"] is None else min(agg["created_min"], c)
            agg["created_max"] = max(agg["created_max"], c)
            agg["dead_lettered"] += r.sender.stats["dead_lettered"]
            logs = [r.finance.creations(k) for k in r.sender.items]
            agg["sender_dups"] += sum(max(0, x.count("request") - 1) for x in logs)
            agg["delivery_extras"] += sum(x.count("duplicate_delivery") for x in logs)
            snap = r.finance.snapshot()
            found = reconcile(r.expected, snap, r.t_end, cfg, r.sender.queue_states())
            agg["recon_dups"] += sum(int(f.detail.split()[0]) - 1 for f in found if f.kind == "duplicate")
        out.append(agg)
    return out


def retry_window_days(cfg):
    """Longest time from the first send attempt to the last attempt the sender can still make for one item: the first budget, the wait to the first
    daily redrive (at most a day), the remaining redrives one day apart, and the last budget. An upper bound from config, not a measurement."""
    c = cfg["sender"]
    budget = sum(min(c["backoff_cap_minutes"], c["backoff_base_minutes"] * c["backoff_factor"] ** (a - 1)) for a in range(1, c["max_attempts"]))
    return (2 * budget + 1440 * cfg["dlq"]["max_redrives"]) / 1440


def headline(cfg, scope, rd, lag, det_o, det_w, matrix, gate_v, recon_v, primary, cmp, spread_o=None, spread_w=None, spread_m=None, pf=None):
    """The numbers the README quotes."""
    from collections import OrderedDict
    s = OrderedDict()
    s["closed-won deals in the shared data"] = scope["won_all"]
    s["closed-won deals in the window (all enter the pipeline)"] = scope["won_in_window"]
    s["deals with an accepted quote"] = scope["with_accepted_quote"]
    s["deals with no accepted quote"] = rd["no_quote_deals"]
    s["ready at close"] = rd["ready_at_close"]
    s["ready at close, percent of the window deals"] = f1(rd["ready_share_pct"])
    s["in the fix queue at close"] = rd["fix_deals"]
    s["in the fix queue at close, with an accepted quote"] = rd["quoted_fix"]
    s["fix-queue rows"] = rd["rows"]
    s["fix-queue rows, deals with an accepted quote"] = rd["quoted_rows"]
    s["deal amount against quote: deals compared"] = cmp["deals"]
    s["deal amount against quote total: differs by more than 1 EUR"] = cmp["total_gt_abs"]
    s["deal amount against quote total: differs by more than 10 percent"] = cmp["total_gt_pct"]
    s["deal amount against quote annual recurring: differs by more than 1 EUR"] = cmp["annual_gt_abs"]
    s["deal amount against quote annual recurring: differs by more than 10 percent"] = cmp["annual_gt_pct"]
    s["deal amount against quote annual recurring: above the check tolerance"] = cmp["annual_gt_tol"]
    s["deal amount check warnings at ready"] = rd["warned_deals"]
    for r, n in rd["by_reason"].items():
        s[f"fix-queue rows, {r}"] = n
    g = lag["groups"]
    s["ready: deals"] = g["ready"]["deals"]
    s["ready: invoiced in the tick of the close (zero by construction), one seed"] = lag["ready"]["zero"]
    s["ready: delayed by a fault, one seed"] = len(lag["ready"]["delayed"])
    s["ready: not issued by the end (finance rejection), one seed"] = lag["ready"]["not_issued"]
    s["ready: longest delay by a fault, minutes, one seed"] = max(lag["ready"]["delayed"], default=0)
    s["ready: deal runs delayed by a fault, pooled seeds"] = lag["ready"]["pairs_delayed"]
    s["ready: deal runs, pooled seeds"] = lag["ready"]["pairs"]
    s["close times on the 15-minute tick"] = lag["aligned"]["on_tick"]
    s["close times in all"] = lag["aligned"]["deals"]
    s["waited: deals"] = g["waited"]["deals"]
    s["waited: pipeline median days (one seed)"] = f2(g["waited"]["primary"]["median"])
    s["waited: pipeline p90 days (one seed)"] = f2(g["waited"]["primary"]["p90"])
    s["waited: pipeline median days, no faults"] = f2(g["waited"]["nofault"]["median"])
    s["all with a quote: assumed baseline median days"] = f2(g["all"]["baseline"]["median"])
    s["all with a quote: assumed baseline p90 days"] = f2(g["all"]["baseline"]["p90"])
    s["deals not issued by the end"] = g["all"]["not_issued"]
    for k, label in (("honors", "finance honors keys"), ("ignores", "finance ignores keys")):
        m = matrix[k]
        s[f"chaos runs, {label}"] = sum(a["runs"] for a in m)
        s[f"chaos runs held, {label}"] = sum(a["held"] for a in m)
        s[f"chaos sender-caused duplicates, {label}"] = sum(a["sender_dups"] for a in m)
        s[f"chaos duplicate deliveries that made an extra invoice, {label}"] = sum(a["delivery_extras"] for a in m)
        s[f"chaos duplicates reported by reconciliation, {label}"] = sum(a["recon_dups"] for a in m)
    c = cfg["sender"]
    s["retry waits between attempts, minutes, from config"] = ", ".join(
        str(min(c["backoff_cap_minutes"], c["backoff_base_minutes"] * c["backoff_factor"] ** (a - 1))) for a in range(1, c["max_attempts"]))
    s["retry wait cap, minutes, from config"] = c["backoff_cap_minutes"]
    s["longest window in which a key must stay valid in finance (days from first attempt to last possible attempt)"] = f"{retry_window_days(cfg):.1f}"
    if pf:
        s["shortest billed period, days"] = pf["shortest"][0][0]
        s["shortest billed period, net EUR"] = pf["shortest"][0][1]
        s["invoices in finance at the end of the default run"] = pf["invoices"]
        s["of which dated in the future (scheduled)"] = pf["scheduled"]
        s["most invoices created in finance for one deal"] = pf["most_per_deal"]
        if pf["example"]:
            s["worked stub: days in the first invoice"] = pf["example"]["days"]
            s["worked stub: net EUR of the first invoice"] = pf["example"]["net"]
    s["chaos runs"] = sum(a["runs"] for m in matrix.values() for a in m)
    s["chaos runs with invariants held"] = sum(a["held"] for m in matrix.values() for a in m)
    s["outage: monitor first alert, hours after first affected invoice ready"] = f1(det_o["monitor_from_ready_h"])
    s["outage: reconciliation first finding, hours after first affected invoice ready"] = f1(det_o["recon_from_ready_h"])
    s["outage: monitor first alert, hours after the outage started"] = f1(det_o["monitor_from_start_h"])
    s["outage: reconciliation first finding, hours after the outage started"] = f1(det_o["recon_from_start_h"])
    s["outage: first affected invoice ready, hours after the outage started"] = f1(det_o["first_ready_after_start_h"])
    for tag, sp in (("outage", spread_o), ("worker stopped", spread_w), ("outage moved in 14-day steps", spread_m)):
        if sp:
            s[f"{tag}: runs with traffic in the window, of runs"] = f"{sp['with_traffic']} of {sp['runs']}"
            s[f"{tag}: monitor first alert, hours after the first affected invoice, spread over runs"] = f"{f1(sp['monitor_from_ready_h']['min'])} to {f1(sp['monitor_from_ready_h']['max'])} (median {f1(sp['monitor_from_ready_h']['median'])})"
            s[f"{tag}: monitor first alert, hours after the window start, spread over runs"] = f"{f1(sp['monitor_from_start_h']['min'])} to {f1(sp['monitor_from_start_h']['max'])} (median {f1(sp['monitor_from_start_h']['median'])})"
            s[f"{tag}: reconciliation first finding, hours after the first affected invoice, spread over runs"] = f"{f1(sp['recon_from_ready_h']['min'])} to {f1(sp['recon_from_ready_h']['max'])} (median {f1(sp['recon_from_ready_h']['median'])})"
    s["worker stopped: monitor first alert, hours after first affected invoice ready"] = f1(det_w["monitor_from_ready_h"])
    s["worker stopped: reconciliation first finding, hours after first affected invoice ready"] = f1(det_w["recon_from_ready_h"])
    s["gate: expected failures (injected detectable plus natural)"] = gate_v["expected"]
    s["gate: caught"] = gate_v["caught"]
    s["gate: missed"] = len(gate_v["missed"])
    s["gate: false alarms"] = len(gate_v["false_alarms"])
    s["gate: undetectable problems by design"] = gate_v["undetectable"]
    t = recon_v["tally"]
    s["reconciliation: injected errors"] = sum(x.get("injected", 0) for x in t.values())
    s["reconciliation: caught"] = sum(x.get("caught", 0) for x in t.values())
    s["reconciliation: missed"] = sum(x.get("missed", 0) for x in t.values())
    s["reconciliation: false alarms"] = len(recon_v["false_alarms"])
    return s


def f1(x):
    return "n/a" if x is None else f"{x:.1f}"


def f2(x):
    return "n/a" if x is None else f"{x:.2f}"
