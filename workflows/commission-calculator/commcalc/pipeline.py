"""The pipeline: inputs in, ledger, statements and finance files out. It reads no file that says what was planted."""
import shutil
from types import SimpleNamespace

from .common import load_config, month_of, months_between, write_csv
from .engine import LINE_FIELDS, evaluate_dispute
from .finance import ACCRUAL_FIELDS, PAYROLL_FIELDS, RECON_FIELDS, accrual, payroll, reconcile
from .inputs import build_context
from .ledger import run_months
from .statements import write_all

EXC_FIELDS = ["kind", "severity", "source", "key", "reason"]
DISPUTE_LOG_FIELDS = ["dispute_id", "rep_id", "filed_date", "resolved_date", "approver_role", "decision", "status", "reason", "line_id",
                      "adjustment_line_id", "adjustment_eur", "resolution_note"]
LOCK_CHECK_FIELDS = ["month", "locked_total_eur", "recomputed_total_eur", "locked_lines", "recomputed_lines", "status"]


def dispute_log(ctx, ledger):
    rows = []
    by_dispute = {ln["line_id"].split("-", 3)[3].split("-", 1)[1]: ln for ln in ledger.lines if ln["kind"] == "dispute"}
    for d in sorted(ctx.disputes, key=lambda x: x["dispute_id"]):
        status, reason = evaluate_dispute(ctx, d, ledger.by_id)
        ln = by_dispute.get(d["dispute_id"])
        rows.append({"dispute_id": d["dispute_id"], "rep_id": d.get("rep_id", ""), "filed_date": d.get("filed_date", ""),
                     "resolved_date": d.get("resolved_date", ""), "approver_role": d.get("approver_role", ""), "decision": d.get("decision", ""),
                     "status": status, "reason": reason, "line_id": d.get("line_id", ""),
                     "adjustment_line_id": ln["line_id"] if ln else "", "adjustment_eur": ln["amount_eur"] if ln else "",
                     "resolution_note": d.get("resolution_note", "")})
    return rows


def dedupe_exceptions(items):
    seen, out = set(), []
    for e in items:
        k = (e["kind"], e["severity"], e["source"], e["key"], e["reason"])
        if k not in seen:
            seen.add(k)
            out.append(e)
    return sorted(out, key=lambda e: (e["severity"] != "quarantine", e["kind"], e["source"], e["key"], e["reason"]))


def run_pipeline(build=None, out_dir=None, rebuild=False, lock=True, write=True):
    cfg = load_config(build)
    out = out_dir or (cfg["_build"] / cfg["out_dir"])
    ctx = build_context(cfg)
    ledger, info, drift, state = run_months(ctx, out, lock=lock and write, rebuild=rebuild)
    lines = ledger.lines
    months = months_between(cfg["first_statement_month"], cfg["last_month"])
    exceptions = dedupe_exceptions(ctx.exceptions)
    res = SimpleNamespace(cfg=cfg, ctx=ctx, ledger=ledger, info=info, drift=drift, state=state, exceptions=exceptions, months=months, out=out)
    res.payroll = payroll(lines, ctx.approvals, months)
    res.accrual = accrual(lines, ctx.approvals, months)
    res.disputes = dispute_log(ctx, ledger)
    if not write:
        return res
    out.mkdir(parents=True, exist_ok=True)
    if (out / "statements").exists():
        shutil.rmtree(out / "statements")
    write_all(ctx, ledger, info, out, ctx.approvals)
    write_csv(out / "statement_lines.csv", LINE_FIELDS, sorted(lines, key=lambda x: (x["period"], x["rep_id"], x["close_date"], x["deal_id"], x["token"], x["line_id"])))
    write_csv(out / "exceptions.csv", EXC_FIELDS, exceptions)
    write_csv(out / "dispute_log.csv", DISPUTE_LOG_FIELDS, res.disputes)
    write_csv(out / "payroll_export.csv", PAYROLL_FIELDS, res.payroll)
    write_csv(out / "accrual.csv", ACCRUAL_FIELDS, res.accrual)
    write_csv(out / "lock_check.csv", LOCK_CHECK_FIELDS, drift)
    res.recon = reconcile(out, months)
    write_csv(out / "reconciliation.csv", RECON_FIELDS, res.recon)
    return res
