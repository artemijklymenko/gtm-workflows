"""Finance outputs: payroll export, accrual, reconciliation. All built from the ledger lines."""
from decimal import Decimal

from .common import dec, month_of, months_between, next_month, read_csv, write_csv

PAYROLL_FIELDS = ["pay_month", "rep_id", "rep_name", "role", "gross_commission_eur", "adjustments_eur", "net_eur", "flag"]
ACCRUAL_FIELDS = ["month_end", "rep_id", "rep_name", "accrued_timing_eur", "held_for_review_eur", "accrued_total_eur"]
RECON_FIELDS = ["month", "statements_eur", "payroll_net_eur", "accrual_opening_eur", "accrual_closing_eur", "difference_eur", "status"]


def payable_month(line, approvals):
    """First payroll month a line can be paid, or None while it waits for a large-deal approval."""
    pm = line["pay_not_before"]
    if line["needs_review"] == "true":
        a = approvals.get(line["deal_id"])
        if a is None:
            return None
        pm = max(pm, next_month(month_of(a)))
    return pm


def _held_at(line, approvals, month):
    if line["needs_review"] != "true":
        return False
    a = approvals.get(line["deal_id"])
    return a is None or month_of(a) > month


def payroll(lines, approvals, months):
    rows = []
    by_pay = {}
    for ln in lines:
        pm = payable_month(ln, approvals)
        if pm is not None:
            by_pay.setdefault(pm, []).append(ln)
    for m in months:
        per = {}
        for ln in by_pay.get(m, []):
            per.setdefault(ln["rep_id"], [Decimal(0), Decimal(0), ln])
            amt = dec(ln["amount_eur"])
            if ln["kind"] == "earn":
                per[ln["rep_id"]][0] += amt
            else:
                per[ln["rep_id"]][1] += amt
        for rep in sorted(per):
            g, a, ln = per[rep]
            net = g + a
            rows.append({"pay_month": m, "rep_id": rep, "rep_name": ln["rep_name"], "role": ln["role"], "gross_commission_eur": str(g),
                         "adjustments_eur": str(a), "net_eur": str(net),
                         "flag": "negative net: recover from a later payroll, do not pay" if net < 0 else ""})
    return rows


def accrual(lines, approvals, months):
    rows = []
    for m in months:
        per = {}
        for ln in lines:
            if ln["period"] > m:
                continue
            pm = payable_month(ln, approvals)
            if pm is not None and pm <= m:
                continue
            slot = per.setdefault(ln["rep_id"], [Decimal(0), Decimal(0), ln["rep_name"]])
            amt = dec(ln["amount_eur"])
            if _held_at(ln, approvals, m):
                slot[1] += amt
            else:
                slot[0] += amt
        for rep in sorted(per):
            t, h, name = per[rep]
            if t == 0 and h == 0:
                continue
            rows.append({"month_end": m, "rep_id": rep, "rep_name": name, "accrued_timing_eur": str(t), "held_for_review_eur": str(h),
                         "accrued_total_eur": str(t + h)})
    return rows


def reconcile(out_dir, months):
    """Re-reads the three files and checks that they agree to the cent, month by month and in total."""
    stm = read_csv(out_dir / "statement_lines.csv") or []
    pay = read_csv(out_dir / "payroll_export.csv", optional=True) or []
    acc = read_csv(out_dir / "accrual.csv", optional=True) or []
    rows = []
    opening = Decimal(0)
    cum_stm = Decimal(0)
    cum_pay = Decimal(0)
    for m in months:
        s = sum((dec(r["amount_eur"]) for r in stm if r["period"] == m), Decimal(0))
        p = sum((dec(r["net_eur"]) for r in pay if r["pay_month"] == m), Decimal(0))
        closing = sum((dec(r["accrued_total_eur"]) for r in acc if r["month_end"] == m), Decimal(0))
        cum_stm += s
        cum_pay += p
        diff = opening + s - p - closing
        diff2 = cum_stm - cum_pay - closing
        total_diff = diff if diff != 0 else diff2
        rows.append({"month": m, "statements_eur": str(s), "payroll_net_eur": str(p), "accrual_opening_eur": str(opening),
                     "accrual_closing_eur": str(closing), "difference_eur": str(total_diff), "status": "agrees" if diff == 0 and diff2 == 0 else "DIFFERS"})
        opening = closing
    return rows
