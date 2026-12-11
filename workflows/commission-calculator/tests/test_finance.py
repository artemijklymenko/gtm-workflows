import csv
from datetime import date
from decimal import Decimal

from helpers import deal, run, world

from commcalc.common import write_csv
from commcalc.engine import LINE_FIELDS
from commcalc.finance import ACCRUAL_FIELDS, PAYROLL_FIELDS, accrual, payable_month, payroll, reconcile

D = Decimal


def ln(**kw):
    base = {k: "" for k in LINE_FIELDS}
    base.update({"line_id": "x", "period": "2026-03", "rep_id": "R04", "rep_name": "A", "role": "Account Executive", "kind": "earn", "deal_id": "D1",
                 "amount_eur": "100.00", "needs_review": "false", "pay_not_before": "2026-05"})
    base.update(kw)
    return base


MONTHS = ["2026-03", "2026-04", "2026-05", "2026-06"]


def test_a_line_is_paid_in_its_payable_month_and_accrued_until_then():
    lines = [ln()]
    pay = payroll(lines, {}, MONTHS)
    assert [(r["pay_month"], r["net_eur"]) for r in pay] == [("2026-05", "100.00")]
    acc = {r["month_end"]: r["accrued_total_eur"] for r in accrual(lines, {}, MONTHS)}
    assert acc == {"2026-03": "100.00", "2026-04": "100.00"}


def test_gross_and_adjustments_are_split_and_netted():
    lines = [ln(), ln(line_id="a", kind="adjustment", amount_eur="-30.00", pay_not_before="2026-05"), ln(line_id="c", kind="clawback", amount_eur="-20.00", pay_not_before="2026-05"),
             ln(line_id="d", kind="dispute", amount_eur="5.00", pay_not_before="2026-05")]
    row = payroll(lines, {}, MONTHS)[0]
    assert (row["gross_commission_eur"], row["adjustments_eur"], row["net_eur"]) == ("100.00", "-45.00", "55.00")


def test_a_negative_net_is_flagged_not_paid_silently():
    row = payroll([ln(kind="clawback", amount_eur="-80.00")], {}, MONTHS)[0]
    assert row["net_eur"] == "-80.00" and "negative net" in row["flag"]


def test_review_held_lines_wait_for_an_approval():
    held = ln(needs_review="true", pay_not_before="2026-04")
    assert payable_month(held, {}) is None
    assert payable_month(held, {"D1": date(2026, 4, 20)}) == "2026-05"
    assert payable_month(held, {"D1": date(2026, 3, 2)}) == "2026-04"
    assert payroll([held], {}, MONTHS) == []
    acc = accrual([held], {}, MONTHS)
    assert all(r["held_for_review_eur"] == "100.00" and r["accrued_timing_eur"] == "0" for r in acc)
    acc = accrual([held], {"D1": date(2026, 4, 20)}, MONTHS)
    assert {r["month_end"]: (r["held_for_review_eur"], r["accrued_timing_eur"]) for r in acc} == {
        "2026-03": ("100.00", "0"), "2026-04": ("0", "100.00"), }


def test_reconciliation_catches_a_difference(tmp_path):
    lines = [ln(), ln(line_id="b", period="2026-04", amount_eur="50.00", pay_not_before="2026-06")]
    write_csv(tmp_path / "statement_lines.csv", LINE_FIELDS, lines)
    write_csv(tmp_path / "payroll_export.csv", PAYROLL_FIELDS, payroll(lines, {}, MONTHS))
    write_csv(tmp_path / "accrual.csv", ACCRUAL_FIELDS, accrual(lines, {}, MONTHS))
    rows = reconcile(tmp_path, MONTHS)
    assert all(r["status"] == "agrees" for r in rows)
    assert rows[-1]["accrual_closing_eur"] == "0"
    # tamper with the payroll file by one cent
    rows_p = list(csv.DictReader(open(tmp_path / "payroll_export.csv")))
    rows_p[0]["net_eur"] = "100.01"
    write_csv(tmp_path / "payroll_export.csv", PAYROLL_FIELDS, rows_p)
    assert any(r["status"] == "DIFFERS" for r in reconcile(tmp_path, MONTHS))


def test_everything_earned_is_paid_or_accrued_in_a_hand_built_world():
    ctx = world([deal("D1", "2026-03-10", 40000, terms="60"), deal("D2", "2026-09-15", 30000, source="outbound_sdr", sdr="R12"),
                 deal("D3", "2026-10-20", 300000)], approvals={"D3": date(2026, 11, 5)})
    led = run(ctx)
    months = ["2025-12"] + [f"2026-{m:02d}" for m in range(1, 12)]
    pay = sum((D(r["net_eur"]) for r in payroll(led.lines, ctx.approvals, months)), D(0))
    acc = sum((D(r["accrued_total_eur"]) for r in accrual(led.lines, ctx.approvals, months) if r["month_end"] == "2026-11"), D(0))
    assert pay + acc == sum((D(x["amount_eur"]) for x in led.lines), D(0))
    assert D(payroll(led.lines, ctx.approvals, months)[0]["net_eur"]) > 0


def test_net_60_deals_are_paid_a_month_later_than_net_30():
    ctx = world([deal("D1", "2026-03-10", 10000, terms="30"), deal("D2", "2026-03-10", 10000, terms="60")])
    led = run(ctx)
    first = {}
    for r in payroll(led.lines, {}, ["2026-04", "2026-05", "2026-06"]):
        first.setdefault(r["rep_id"], []).append((r["pay_month"], r["net_eur"]))
    assert first["R04"] == [("2026-05", "350.00"), ("2026-06", "350.00")]
