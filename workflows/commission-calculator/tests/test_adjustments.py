from datetime import date
from decimal import Decimal

from helpers import REPS, deal, run, total, world

from commcalc.common import BUILD, load_config
from commcalc.crediting import clean_deals, load_reps
from commcalc.plan import load_plan

D = Decimal
R07 = {"rep_id": "R07", "name": "Ae Seven", "role": "Account Executive", "manager_id": "R02", "start_date": "2024-01-01", "annual_quota_eur": "400000"}
REPS_PLUS = REPS + [R07]


def change(cid, when, did, kind, value):
    y, m, d = map(int, when.split("-"))
    return {"change_id": cid, "recorded": date(y, m, d), "deal_id": did, "change_type": kind, "new_value": value, "note": ""}


def lines(led, **m):
    return [ln for ln in led.lines if all(ln[k] == v for k, v in m.items())]


def test_amount_correction_posts_adjustments_in_the_recording_month_and_leaves_the_original():
    ds = [deal("D1", "2026-02-10", 40000)]
    base = run(world(ds))
    led = run(world(ds, changes=[change("C1", "2026-05-12", "D1", "amount_corrected", "30000")]))
    adj = {x["rep_id"]: x for x in lines(led, kind="adjustment")}
    assert adj["R04"]["amount_eur"] == "-350.00" and adj["R04"]["period"] == "2026-05"
    assert adj["R02"]["amount_eur"] == "-100.00"
    assert adj["R04"]["ref_line_id"] == "2026-02-R04-D1-T1"
    original = [x for x in led.lines if x["period"] < "2026-05"]
    assert original == [x for x in base.lines if x["period"] < "2026-05"]


def test_amount_correction_is_computed_at_the_original_attainment_position():
    ds = [deal("D1", "2026-02-05", 30000), deal("D2", "2026-02-20", 40000)]
    led = run(world(ds, changes=[change("C1", "2026-05-12", "D2", "amount_corrected", "30000")]))
    adj = lines(led, kind="adjustment", rep_id="R04")
    assert [(x["token"], x["amount_eur"]) for x in adj] == [("T2", "-700.00")]      # T1 slice of 20,000 unchanged, T2 slice 20,000 -> 10,000
    assert adj[0]["ref_line_id"] == "2026-02-R04-D2-T2"


def test_a_correction_that_removes_a_tier_slice_reverses_it_and_one_that_adds_one_creates_it():
    ds = [deal("D1", "2026-02-05", 30000), deal("D2", "2026-02-20", 40000)]
    led = run(world(ds, changes=[change("C1", "2026-05-12", "D2", "amount_corrected", "20000")]))
    assert {(x["token"], x["amount_eur"]) for x in lines(led, kind="adjustment", rep_id="R04")} == {("T2", "-1400.00")}
    led = run(world(ds, changes=[change("C1", "2026-05-12", "D2", "amount_corrected", "90000")]))
    assert {(x["token"], x["amount_eur"]) for x in lines(led, kind="adjustment", rep_id="R04")} == {("T2", "2100.00"), ("T3", "1750.00")}
    new_total = total(run(world([deal("D1", "2026-02-05", 30000), deal("D2", "2026-02-20", 90000)])), rep_id="R04", deal_id="D2")
    assert total(led, rep_id="R04", deal_id="D2") == new_total


def test_amount_correction_adjusts_sdr_and_manager_too():
    ds = [deal("D1", "2026-02-10", 10000, source="outbound_sdr", sdr="R12")]
    led = run(world(ds, changes=[change("C1", "2026-05-12", "D1", "amount_corrected", "5000")]))
    got = {x["rep_id"]: x["amount_eur"] for x in lines(led, kind="adjustment")}
    assert got == {"R04": "-148.75", "R12": "-45.00", "R02": "-50.00"}


def test_a_correction_on_a_deal_that_was_never_paid_is_reported():
    ctx = world([deal("D1", "2026-02-10", 0)], changes=[])
    ctx.changes = [change("C1", "2026-05-12", "D1", "amount_corrected", "100")]
    assert not lines(run(ctx), kind="adjustment")


def test_same_month_change_is_applied_before_calculation_with_no_adjustment():
    cfg, plan = load_config(), load_plan(BUILD)
    reps = load_reps(REPS, [], [])
    ex = []
    out = clean_deals([("d", deal("D1", "2026-02-10", 40000))], plan, reps, cfg, ex,
                      {"D1": [change("C1", "2026-02-20", "D1", "amount_corrected", "30000")]})
    assert out[0].amount == D("30000")
    out = clean_deals([("d", deal("D1", "2026-02-10", 40000))], plan, reps, cfg, ex, {"D1": [change("C1", "2026-02-20", "D1", "reassigned", "R05")]})
    assert out[0].owner_id == "R05"


def test_reassignment_reverses_the_old_owner_and_credits_the_new_one_in_the_open_month():
    reps = REPS + [R07]
    ds = [deal("D1", "2026-02-10", 40000)]
    base = run(world(ds, reps=reps))
    led = run(world(ds, reps=reps, changes=[change("C1", "2026-05-12", "D1", "reassigned", "R05")]))
    adj = {(x["rep_id"], x["token"]): x for x in lines(led, kind="adjustment")}
    assert adj[("R04", "T1")]["amount_eur"] == "-1400.00" and adj[("R04", "T1")]["period"] == "2026-05"
    assert adj[("R05", "T1")]["amount_eur"] == "1400.00" and adj[("R05", "T1")]["quarter"] == "2026Q2"
    assert adj[("R02", "MGR")]["amount_eur"] == "-400.00" and adj[("R03", "MGR")]["amount_eur"] == "400.00"
    assert adj[("R05", "T1")]["ref_line_id"] == "2026-02-R04-D1-T1"
    assert [x for x in led.lines if x["period"] < "2026-05"] == [x for x in base.lines if x["period"] < "2026-05"]


def test_reassignment_inside_the_same_team_leaves_the_manager_alone():
    reps = REPS + [R07]
    led = run(world([deal("D1", "2026-02-10", 40000)], reps=reps, changes=[change("C1", "2026-05-12", "D1", "reassigned", "R07")]))
    assert not [x for x in lines(led, kind="adjustment") if x["token"] == "MGR"]
    assert total(led, rep_id="R02") == D("400.00")


def test_reassignment_keeps_the_sdr_line_and_net_pay_is_conserved():
    reps = REPS + [R07]
    ds = [deal("D1", "2026-02-10", 40000, source="outbound_sdr", sdr="R12")]
    led = run(world(ds, reps=reps, changes=[change("C1", "2026-05-12", "D1", "reassigned", "R05")]))
    assert total(led, rep_id="R12") == D("360.00")
    assert not lines(led, rep_id="R12", kind="adjustment")
    assert total(led, rep_id="R04") == 0
    assert total(led, rep_id="R05") == D("1190.00")     # 34,000 x 3.5%


def test_a_correction_after_a_reassignment_is_not_guessed():
    reps = REPS + [R07]
    ctx = world([deal("D1", "2026-02-10", 40000)], reps=reps,
                changes=[change("C1", "2026-05-12", "D1", "reassigned", "R05"), change("C2", "2026-06-12", "D1", "amount_corrected", "30000")])
    led = run(ctx)
    assert not [x for x in lines(led, kind="adjustment") if x["line_id"].endswith("C2")]
    assert any("adjust by hand" in e["reason"] for e in ctx.exceptions)


def test_churn_inside_six_months_reverses_everything_outstanding_on_the_deal():
    ds = [deal("D1", "2026-02-10", 10000, source="outbound_sdr", sdr="R12", account="A1")]
    churn = [{"account_id": "A1", "churn_date": date(2026, 7, 1), "known_date": date(2026, 7, 3), "source": "t"}]
    q = [{"deal_id": "D1", "sdr_id": "R12", "date": date(2026, 1, 20), "account_id": "A1"}]
    led = run(world(ds, churn=churn, qualified=q))
    claw = {x["rep_id"]: x for x in lines(led, kind="clawback")}
    assert claw["R04"]["amount_eur"] == "-297.50" and claw["R02"]["amount_eur"] == "-100.00" and claw["R12"]["amount_eur"] == "-90.00"
    assert all(x["period"] == "2026-07" for x in claw.values())
    assert total(led, rep_id="R12", token="QUAL") == D("150.00")      # the Qualified payment stays
    assert total(led, rep_id="R04") == 0 and total(led, rep_id="R02") == 0


def test_churn_after_six_months_or_before_the_deal_does_nothing():
    ds = [deal("D1", "2026-02-10", 10000, account="A1")]
    for cd in (date(2026, 8, 11), date(2026, 2, 9)):
        churn = [{"account_id": "A1", "churn_date": cd, "known_date": date(2026, 9, 1), "source": "t"}]
        assert not lines(run(world(ds, churn=churn)), kind="clawback")
    churn = [{"account_id": "A1", "churn_date": date(2026, 8, 10), "known_date": date(2026, 8, 10), "source": "t"}]
    assert lines(run(world(ds, churn=churn)), kind="clawback")             # exactly six months is inside


def test_the_same_churn_known_twice_claws_back_once():
    ds = [deal("D1", "2026-02-10", 10000, account="A1")]
    churn = [{"account_id": "A1", "churn_date": date(2026, 7, 1), "known_date": date(2026, 7, 3), "source": "a"},
             {"account_id": "A1", "churn_date": date(2026, 7, 1), "known_date": date(2026, 8, 3), "source": "b"}]
    led = run(world(ds, churn=churn))
    assert len(lines(led, kind="clawback", rep_id="R04")) == 1


def test_pre_window_deals_are_never_clawed_back():
    ds = [deal("D1", "2025-11-10", 10000, account="A1")]
    churn = [{"account_id": "A1", "churn_date": date(2026, 2, 1), "known_date": date(2026, 2, 1), "source": "t"}]
    assert not run(world(ds, churn=churn)).lines


def test_clawback_does_not_restate_attainment():
    ds = [deal("D1", "2026-02-10", 40000, account="A1"), deal("D2", "2026-03-10", 30000)]
    churn = [{"account_id": "A1", "churn_date": date(2026, 3, 1), "known_date": date(2026, 3, 1), "source": "t"}]
    led = run(world(ds, churn=churn))
    assert lines(led, deal_id="D2", rep_id="R04")[0]["attainment_before_pct"] == "40.0"


def dispute(**kw):
    d = {"dispute_id": "DSP-1", "filed_date": "2026-03-01", "rep_id": "R04", "line_id": "2026-02-R04-D1-T1", "deal_id": "D1", "reason": "r",
         "resolved_date": "2026-03-09", "approver_role": "Head of Finance", "decision": "upheld", "adjustment_eur": "50.00", "resolution_note": "n"}
    d.update(kw)
    return d


def test_an_upheld_dispute_creates_an_adjustment_line_that_points_at_the_original():
    led = run(world([deal("D1", "2026-02-10", 40000)], disputes=[dispute()]))
    ln = lines(led, kind="dispute")
    assert len(ln) == 1 and ln[0]["amount_eur"] == "50.00" and ln[0]["period"] == "2026-03"
    assert ln[0]["ref_line_id"] == "2026-02-R04-D1-T1" and ln[0]["line_id"] == "2026-03-R04-D1-DSP-1"


def test_rejected_invalid_and_open_disputes_create_no_line():
    cases = [dispute(decision="rejected", adjustment_eur=""), dispute(approver_role="Sales Manager"), dispute(line_id="2026-02-R04-D9-T1"),
             dispute(rep_id="R05"), dispute(resolved_date="2026-02-20"), dispute(resolved_date=""), dispute(resolved_date="2026-12-20"),
             dispute(decision="maybe"), dispute(adjustment_eur="0"), dispute(adjustment_eur="x"), dispute(resolved_date="31/03/2026")]
    for d in cases:
        led = run(world([deal("D1", "2026-02-10", 40000)], disputes=[d]))
        assert not lines(led, kind="dispute"), d


def test_dispute_without_a_line_id_needs_a_known_deal():
    led = run(world([deal("D1", "2026-02-10", 40000)], disputes=[dispute(line_id="", deal_id="D1")]))
    assert len(lines(led, kind="dispute")) == 1
    led = run(world([deal("D1", "2026-02-10", 40000)], disputes=[dispute(line_id="", deal_id="NOPE")]))
    assert not lines(led, kind="dispute")


def test_a_correction_after_a_full_clawback_leaves_the_deal_at_zero_and_never_below():
    ds = [deal("D1", "2026-02-10", 10000, account="A1")]
    churn = [{"account_id": "A1", "churn_date": date(2026, 3, 1), "known_date": date(2026, 3, 5), "source": "t"}]
    for value in ("8000", "12000"):
        led = run(world(ds, churn=churn, changes=[change("C1", "2026-05-03", "D1", "amount_corrected", value)]))
        assert total(led, rep_id="R04") == 0 and total(led, rep_id="R02") == 0
        assert not lines(led, kind="adjustment")


def test_a_reassignment_after_a_clawback_credits_nobody_and_is_reported():
    ds = [deal("D1", "2026-02-10", 10000, account="A1")]
    churn = [{"account_id": "A1", "churn_date": date(2026, 3, 1), "known_date": date(2026, 3, 5), "source": "t"}]
    ch = [change("C1", "2026-05-03", "D1", "reassigned", "R07")]
    w = world(ds, reps=REPS_PLUS, churn=churn, changes=ch)
    led = run(w)
    assert total(led, rep_id="R07") == 0 and not lines(led, kind="adjustment")
    assert any(e["key"] == "C1" and "clawed back" in e["reason"] for e in w.exceptions)
