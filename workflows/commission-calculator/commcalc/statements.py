"""One markdown statement per rep per month."""
from decimal import Decimal

from .common import dec, fmt, pct1, write_csv
from .engine import LINE_FIELDS

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def month_name(m):
    return f"{MONTH_NAMES[int(m[5:7]) - 1]} {m[:4]}"


def render(ctx, month, rep_id, lines, info, approvals):
    rep = ctx.reps[rep_id]
    mi = info[month]
    status = f"closed and locked (lock hash {mi['sha'][:12]})" if mi["locked"] else "open, not yet closed. Amounts can still change by adjustment lines only after the close"
    earn = sum((dec(x["amount_eur"]) for x in lines if x["kind"] == "earn"), Decimal(0))
    adj = sum((dec(x["amount_eur"]) for x in lines if x["kind"] in ("adjustment", "dispute")), Decimal(0))
    claw = sum((dec(x["amount_eur"]) for x in lines if x["kind"] == "clawback"), Decimal(0))
    total = earn + adj + claw
    out = [f"# Commission statement: {rep.name} ({rep_id}), {month_name(month)}", "",
           f"Role: {rep.role}. Month status: {status}.", "",
           "This statement is the whole calculation. Each line says what it is based on and how the amount was worked out. "
           "All amounts are in EUR and each line is rounded once, half up, to the cent.", "",
           "## Summary", "", "| Item | EUR |", "|---|---:|",
           f"| Commission earned this month | {fmt(earn)} |", f"| Adjustments and resolved disputes | {fmt(adj)} |",
           f"| Clawbacks | {fmt(claw)} |", f"| **Total for the month** | **{fmt(total)}** |", ""]
    ae_lines = [x for x in lines if x["quota_eur"]]
    if ae_lines:
        quarters = sorted({x["quarter"] for x in ae_lines if x["quarter"]})
        out += ["## Quota position", "", "| Quarter | Quarterly quota | Credit at month end | Attainment |", "|---|---:|---:|---:|"]
        for q in quarters:
            quota = dec(next(x["quota_eur"] for x in ae_lines if x["quarter"] == q))
            credit = mi["state"].get(f"{rep_id}|{q}", Decimal(0))
            out.append(f"| {q} | {fmt(quota)} | {fmt(credit)} | {pct1(credit / quota)}% |")
        out.append("")
    out += ["## Lines", "", "| Line | Deal | What | Basis | Rate | Attainment | EUR | Payable from |", "|---|---|---|---:|---:|---|---:|---|"]
    for x in lines:
        att = f"{x['attainment_before_pct']}% to {x['attainment_after_pct']}%" if x["attainment_before_pct"] else ""
        rate = f"{(dec(x['rate']) * 100).normalize():f}%" if x["rate"] else ""
        basis = fmt(x["basis_eur"]) if x["basis_eur"] else ""
        pf = x["pay_not_before"] + (" (after approval)" if x["needs_review"] == "true" and x["deal_id"] not in approvals else "")
        what = x["component"].replace("_", " ") + ("" if x["kind"] == "earn" else f" ({x['kind']})")
        out.append(f"| {x['line_id']} | {x['deal_id']} | {what} | {basis} | {rate} | {att} | {fmt(x['amount_eur'])} | {pf} |")
    out += ["", "## How each line was worked out", ""]
    for x in lines:
        flag = " Held for large-deal review: payable only after an approval." if x["needs_review"] == "true" and x["deal_id"] not in approvals else ""
        ref = f" Refers to {x['ref_line_id']}." if x["ref_line_id"] and x["ref_line_id"] not in x["explanation"] else ""
        out.append(f"- `{x['line_id']}`: {x['explanation']}{ref}{flag}")
    out += ["", "## Payment timing", "",
            "A line is payable in the payroll of the month shown in the last column. Commission follows the customer's first invoice due date, "
            "and adjustments and clawbacks are payable the month after they are posted. If a line looks wrong, quote its line id in a dispute.", ""]
    return "\n".join(out)


def write_all(ctx, ledger, info, out_dir, approvals):
    stm = out_dir / "statements"
    by = {}
    for ln in ledger.lines:
        by.setdefault((ln["period"], ln["rep_id"]), []).append(ln)
    files = []
    for (m, rep), lines in sorted(by.items()):
        text = render(ctx, m, rep, lines, info, approvals)
        p = stm / m / f"{rep}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        files.append(p)
    return files
