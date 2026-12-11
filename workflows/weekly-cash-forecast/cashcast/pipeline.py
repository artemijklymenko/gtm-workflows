"""The forecast pipeline: ledger in, forecast files, worklist, early warning and reports out. It reads no planted-behaviour files."""
import json
from datetime import timedelta
from decimal import Decimal

from . import backtest as bt
from . import charts, ledger as lg, weekly, worklist as wl, warning
from . import forecast as fc
from .lateness import History
from .render import backtest_md, cash_report_md
from .ledger import ZERO
from .util import fmt_eur, mondays, write_csv

QUARANTINE_HEADER = ["file", "row", "reason"]


def pick_example(cur, hist, flags, top):
    """A late payer followed through the report: flagged now with an ordinary open invoice, else the top late payer with one."""
    open_by = {}
    for ln in cur.lines:
        if ln.invoice_id and ln.category == "invoiced_expected":
            open_by[ln.customer_id] = open_by.get(ln.customer_id, ZERO) + ln.amount
    pool = [c for c in sorted(flags) if c in open_by and hist.count(c) >= 3]
    if pool:
        return max(pool, key=lambda c: (open_by[c], c))
    for r in top:
        if r["customer_id"] in open_by:
            return r["customer_id"]
    return None


def run(cfg, inputs_dir, out_dir, reports_dir, world, write_charts=True):
    out_dir, reports_dir = lg.Path(out_dir), lg.Path(reports_dir)
    as_of = cfg["as_of"]
    L = lg.load_ledger(inputs_dir)
    write_csv(out_dir / "quarantine.csv", QUARANTINE_HEADER, [list(q) for q in L.quarantine])
    summary = {"as_of": as_of.isoformat(), "quarantined": len(L.quarantine), "invoices": len(L.invoices), "payments": sum(len(v) for v in L.payments.values()),
               "customers": len(L.contracts)}
    if not L.invoices:
        (reports_dir).mkdir(parents=True, exist_ok=True)
        (reports_dir / f"CASH_REPORT_{as_of.isoformat()}.md").write_text(
            f"# Cash report for Monday {as_of.isoformat()}\n\nNothing to forecast: the invoice file has no usable rows. "
            f"{len(L.quarantine)} row(s) were quarantined, see out/quarantine.csv.\n", encoding="utf-8")
        summary["empty"] = True
        return summary, None
    rows = bt.run(L, world, cfg)
    met = bt.metrics(rows)
    has_record = bool(rows) and all(v["wape"] is not None for v in met.values())
    method = cfg["report"]["method"]
    if method == "auto":
        method = bt.pick_method(met, 4) if has_record else "B"
    err_basis = bt.error_by_basis(L, world, cfg, method, 4) if has_record else None
    snap = L.snapshot(as_of)
    hist = History(snap, world.segment, cfg)
    fcs = {m: fc.build(L, world, cfg, as_of, m, snapshot=snap, history=hist) for m in fc.METHODS}
    cur = fcs[method]
    prev_cut = as_of - timedelta(days=7)
    prev = fc.build(L, world, cfg, prev_cut, method)
    br = weekly.bridge(prev, cur, world, L)
    age = weekly.ageing(snap, as_of, cfg["ageing_buckets"])
    top = weekly.top_late_payers(snap, hist, world, as_of, cfg["report"]["top_late_payers"])
    wrows = wl.build(snap, hist, world, cfg, as_of)
    cuts = list(mondays(cfg["window_start"], as_of))
    flag_rows, _ = warning.weekly(L, world, cfg, cuts)
    now_flags = warning.flags(snap, hist, cfg, as_of, world)
    # files
    by = cur.by_week()
    fw = []
    for i in range(cur.horizon):
        start = as_of + timedelta(days=7 * i)
        tot = sum((by[c][i] for c in fc.CATEGORIES), lg.ZERO)
        fw.append([i + 1, start.isoformat(), cur.method] + [by[c][i] for c in fc.CATEGORIES] + [tot])
    write_csv(out_dir / "forecast_by_week.csv", ["week", "week_start", "method", "invoiced_expected_eur", "invoiced_at_risk_eur",
                                                 "scheduled_not_invoiced_eur", "renewals_weighted_eur", "total_eur"], fw)
    write_csv(out_dir / "collections_worklist.csv", wl.HEADER, [[r.get(h, "") for h in wl.HEADER] for r in wrows])
    ew_rows = []
    for cid in sorted(flag_rows, key=lambda c: (c not in now_flags, flag_rows[c]["first"], c)):
        f = flag_rows[cid]
        typ, basis = hist.typical(cid)
        use = world.usage_share(world.latest_health(cid, as_of))
        ew_rows.append([cid, world.name(cid), world.customers[cid]["csm_id"], f["first"].isoformat(), f["last"].isoformat(), f["weeks"],
                        "true" if cid in now_flags else "false", f["type"], round(f["slope"], 1) if f["type"] == "trend" else "", round(f["latest"], 1), round(typ, 1) if basis == "customer" else "",
                        hist.count(cid), "" if use is None else round(use, 2), world.customers[cid]["status"]])
    write_csv(out_dir / "early_warning.csv", ["customer_id", "customer", "csm_id", "first_flagged", "last_flagged", "weeks_flagged", "flagged_now",
                                              "flag_type", "slope_days_per_invoice", "latest_lateness_days", "typical_lateness_days", "settled_invoices",
                                              "usage_share", "status_at_as_of"], ew_rows)
    write_csv(out_dir / "backtest_detail.csv", ["monday", "horizon_weeks", "variant", "forecast_eur", "actual_eur"],
              [[m.isoformat(), h, v, f, a] for m, h, v, f, a in rows])
    example = pick_example(cur, hist, now_flags, top)
    ctx = {"cfg": cfg, "method": method, "auto": cfg["report"]["method"] == "auto", "fcs": fcs, "cur": cur, "bridge": br, "ageing": age, "top": top,
           "worklist": wrows, "flag_rows": flag_rows, "now_flags": now_flags, "metrics": met, "example": example, "hist": hist, "world": world,
           "snap": snap, "basis": err_basis, "has_record": has_record, "ledger": L, "bt_rows": rows, "ew_rows": ew_rows}
    (reports_dir / "charts").mkdir(parents=True, exist_ok=True)
    (reports_dir / f"CASH_REPORT_{as_of.isoformat()}.md").write_text(cash_report_md(ctx), encoding="utf-8")
    if has_record:
        bmd, facts = backtest_md(ctx)
    else:
        bmd = ("# Backtest: how wrong the Monday number has been\n\nNo backtest could be scored: the ledger has no payments, or no Monday has a fully observed horizon. "
               "The forecast in the cash report has no track record.\n")
        facts = {"summary": {"backtest_mondays": 0}}
    (reports_dir / "BACKTEST.md").write_text(bmd, encoding="utf-8")
    if write_charts and has_record:
        h4 = met[(method, 4)]
        charts.forecast_vs_actual(rows, reports_dir / "charts/forecast_vs_actual.png", facts["chart1_title"])
        charts.error_by_horizon(met, cfg["horizons"], reports_dir / "charts/error_by_horizon.png", facts["chart2_title"])
        charts.stacked_view(cur, reports_dir / "charts/thirteen_week_view.png", facts["chart3_title"])
    summary.update(facts["summary"])
    summary.update({"method": method, "four_week_eur": str(cur.total(4)), "thirteen_week_eur": str(cur.total()),
                    "worklist_rows": len(wrows), "flagged_ever": len(flag_rows), "flagged_now": len(now_flags),
                    "bridge_closes": br["closes"]})
    ctx["summary"] = summary
    return summary, ctx
