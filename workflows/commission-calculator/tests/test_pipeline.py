import csv
import re
from decimal import Decimal

from commcalc.common import BUILD

D = Decimal


def lines_of(res, **m):
    return [x for x in res.ledger.lines if all(x[k] == v for k, v in m.items())]


def exc(res, key):
    return [e["reason"] for e in res.exceptions if e["key"] == key]


def test_every_planted_deal_ends_as_planted(built):
    assert "amount is zero" in exc(built, "X0003")
    assert "amount is blank" in exc(built, "X0004")
    assert "deal has no owner" in exc(built, "X0005")
    assert any("no quota" in r for r in exc(built, "X0007"))
    assert any("conflicting duplicate" in r for r in exc(built, "X0015"))
    assert any("not a number" in r for r in exc(built, "X0016"))
    assert any("not a valid date" in r for r in exc(built, "X0017"))
    assert any("before the owner" in r for r in exc(built, "X0022"))
    assert any("after the as-of" in r for r in exc(built, "X0023"))
    for did in ("X0003", "X0004", "X0005", "X0015", "X0016", "X0017", "X0022", "X0023"):
        assert not lines_of(built, deal_id=did), did


def test_quarantined_deals_never_enter_the_ledger(built):
    quarantined = {e["key"] for e in built.exceptions if e["severity"] == "quarantine" and e["kind"] == "deal" and "no quota" not in e["reason"]}
    assert quarantined
    assert not {x["deal_id"] for x in built.ledger.lines} & quarantined


def test_ae_without_quota_has_only_the_manager_line(built):
    got = lines_of(built, deal_id="X0007")
    assert [(x["rep_id"], x["token"]) for x in got] == [("R02", "MGR")]


def test_sdr_edge_cases(built):
    assert not [x for x in lines_of(built, deal_id="X0006") if x["role"] == "SDR"]
    assert not [x for x in lines_of(built, deal_id="X0013") if x["role"] == "SDR" and x["kind"] == "earn"]
    assert [x for x in lines_of(built, deal_id="X0024") if x["role"] == "SDR"]
    qual = lines_of(built, deal_id="X0024", token="QUAL")
    assert len(qual) == 1 and qual[0]["amount_eur"] == "175.00"          # duplicate history row paid once


def test_quarter_edge_deals(built):
    a = lines_of(built, deal_id="X0001", rep_id="R05")
    b = lines_of(built, deal_id="X0002", rep_id="R05")
    assert {x["period"] for x in a} == {"2026-03"} and {x["quarter"] for x in a} == {"2026Q1"}
    assert {x["period"] for x in b} == {"2026-04"} and b[0]["attainment_before_pct"] != ""
    c = lines_of(built, deal_id="X0008", rep_id="R11")[0]["plan_version"], lines_of(built, deal_id="X0009", rep_id="R11")[0]["plan_version"]
    assert c == ("v1", "v2")


def test_new_hire_gets_ramp_top_ups_and_a_cut_quota(built):
    ramp = {x["period"]: x["amount_eur"] for x in lines_of(built, rep_id="R91", token="RAMP")}
    assert set(ramp) <= {"2026-08", "2026-09", "2026-10"} and "2026-09" in ramp
    assert D(ramp["2026-09"]) == D("3000.00")
    q3 = lines_of(built, rep_id="R91", deal_id="X0011")[0]
    assert q3["quota_eur"] == "50000.00"


def test_three_post_close_changes_become_adjustments_that_point_at_original_lines(built):
    adj = [x for x in built.ledger.lines if x["kind"] == "adjustment"]
    claw = [x for x in built.ledger.lines if x["kind"] == "clawback" and x["period"] == "2026-09"]
    by = {}
    for x in adj:
        by.setdefault(x["line_id"].rsplit("-ADJ-", 1)[1], []).append(x)
    assert set(by) == {"C01", "C02"}
    assert claw
    for x in adj + claw:
        assert x["ref_line_id"] in built.ledger.by_id, x["line_id"]
        assert built.ledger.by_id[x["ref_line_id"]]["period"] < x["period"]
        assert built.ledger.by_id[x["ref_line_id"]]["kind"] == "earn"
    months = {k: {x["period"] for x in v} for k, v in by.items()}
    assert months == {"C01": {"2026-05"}, "C02": {"2026-08"}}
    reps = {x["rep_id"] for x in by["C02"]}
    assert len(reps) >= 3                                  # old AE, new AE and at least one manager


def test_reassignment_conserves_the_deal_commission_in_the_manager_line(built):
    ch = [x for x in built.ledger.lines if x["line_id"].endswith("-ADJ-C02")]
    mgr = [x for x in ch if x["token"] == "MGR"]
    assert sum(D(x["amount_eur"]) for x in mgr) == 0


def test_natural_churn_inside_six_months_is_clawed_back(built):
    claw = {x["deal_id"] for x in built.ledger.lines if x["kind"] == "clawback"}
    assert {"D00387", "D00734"} <= claw
    for x in built.ledger.lines:
        if x["kind"] == "clawback":
            assert D(x["amount_eur"]) < 0 and x["group"] == "clawback"


def test_disputes_end_as_written(built):
    log = {d["dispute_id"]: d for d in built.disputes}
    assert [log[k]["status"] for k in sorted(log)] == ["applied", "rejected", "applied", "applied", "invalid", "invalid"]
    for k in ("DSP-01", "DSP-03", "DSP-04"):
        ln = built.ledger.by_id[log[k]["adjustment_line_id"]]
        assert ln["kind"] == "dispute" and D(ln["amount_eur"]) > 0
    assert log["DSP-01"]["adjustment_line_id"] and not log["DSP-02"]["adjustment_line_id"]
    assert "approver" in log["DSP-05"]["reason"] and "does not exist" in log["DSP-06"]["reason"]
    ln = built.ledger.by_id[log["DSP-04"]["adjustment_line_id"]]
    assert ln["ref_line_id"].endswith("-BON") and built.ledger.by_id[ln["ref_line_id"]]["token"] == "BON"


def test_large_deals_without_a_valid_approval_are_held_in_the_accrual(built):
    held = [x for x in built.ledger.lines if x["needs_review"] == "true" and x["deal_id"] not in built.ctx.approvals]
    assert held and {x["deal_id"] for x in held} >= {"D00550"}
    last = [r for r in built.accrual if r["month_end"] == "2026-11"]
    assert sum(D(r["held_for_review_eur"]) for r in last) == sum(D(x["amount_eur"]) for x in held)
    approved = [x for x in built.ledger.lines if x["needs_review"] == "true" and x["deal_id"] in built.ctx.approvals]
    assert approved


def test_every_ref_line_exists_and_ids_are_unique(built):
    ids = [x["line_id"] for x in built.ledger.lines]
    assert len(ids) == len(set(ids))
    for x in built.ledger.lines:
        if x["ref_line_id"]:
            assert x["ref_line_id"] in built.ledger.by_id


def test_months_before_the_open_month_are_locked(built):
    assert all(built.info[m]["locked"] for m in built.months if m < "2026-11")
    assert not built.info["2026-11"]["locked"]
    assert len(list((built.out / "locks").glob("*.json"))) == 11


def test_reconciliation_agrees_to_the_cent(built):
    rows = list(csv.DictReader(open(built.out / "reconciliation.csv")))
    assert len(rows) == 12 and all(r["status"] == "agrees" and D(r["difference_eur"]) == 0 for r in rows)
    stm = sum(D(r["amount_eur"]) for r in csv.DictReader(open(built.out / "statement_lines.csv")))
    pay = sum(D(r["net_eur"]) for r in csv.DictReader(open(built.out / "payroll_export.csv")))
    acc = sum(D(r["accrued_total_eur"]) for r in csv.DictReader(open(built.out / "accrual.csv")) if r["month_end"] == "2026-11")
    assert stm == pay + acc


def test_statements_add_up_to_the_lines_and_show_every_line(built):
    files = sorted((built.out / "statements").glob("*/*.md"))
    assert files
    per = {}
    for ln in built.ledger.lines:
        per.setdefault((ln["period"], ln["rep_id"]), []).append(ln)
    assert len(files) == len(per)
    for f in files:
        text = f.read_text()
        key = (f.parent.name, f.stem)
        total = sum(D(x["amount_eur"]) for x in per[key])
        m = re.search(r"\*\*Total for the month\*\* \| \*\*([\-0-9,\.]+)\*\*", text)
        assert D(m.group(1).replace(",", "")) == total, f
        for x in per[key]:
            assert x["line_id"] in text and x["explanation"] in text


def test_payroll_and_accrual_per_rep_and_month_match_the_lines(built):
    for r in built.payroll:
        assert D(r["net_eur"]) == D(r["gross_commission_eur"]) + D(r["adjustments_eur"])
    pay = {}
    for r in built.payroll:
        pay[r["rep_id"]] = pay.get(r["rep_id"], D(0)) + D(r["net_eur"])
    earned = {}
    for x in built.ledger.lines:
        earned[x["rep_id"]] = earned.get(x["rep_id"], D(0)) + D(x["amount_eur"])
    last = {r["rep_id"]: D(r["accrued_total_eur"]) for r in built.accrual if r["month_end"] == "2026-11"}
    for rep, v in earned.items():
        assert v == pay.get(rep, D(0)) + last.get(rep, D(0)), rep


def test_nothing_is_paid_before_the_month_after_it_is_earned(built):
    first_paid = {}
    for x in built.ledger.lines:
        assert x["pay_not_before"] > x["period"]


def test_the_run_is_repeatable(built, tmp_path):
    from commcalc.pipeline import run_pipeline
    again = run_pipeline(out_dir=tmp_path, rebuild=True)
    assert again.ledger.lines == built.ledger.lines
    for name in ("statement_lines.csv", "payroll_export.csv", "accrual.csv", "exceptions.csv", "dispute_log.csv", "reconciliation.csv"):
        assert (tmp_path / name).read_bytes() == (built.out / name).read_bytes(), name
    a = sorted(p.relative_to(built.out) for p in built.out.rglob("*") if p.is_file())
    b = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*") if p.is_file())
    assert a == b
    for p in a:
        assert (built.out / p).read_bytes() == (tmp_path / p).read_bytes(), p
