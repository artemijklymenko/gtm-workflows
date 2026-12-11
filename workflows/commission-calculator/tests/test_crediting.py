from datetime import date
from decimal import Decimal

from helpers import REPS, deal, run, total, world

from commcalc.crediting import quota_for
from commcalc.common import BUILD
from commcalc.plan import load_plan


def reasons(ctx, key):
    return [e["reason"] for e in ctx.exceptions if e["key"] == key]


def test_valid_deal_is_credited():
    ctx = world([deal("D1", "2026-03-10", 20000)])
    assert list(ctx.deals) == ["D1"]


def test_zero_blank_negative_and_junk_amounts_are_quarantined():
    ctx = world([deal("D1", "2026-03-10", 0), deal("D2", "2026-03-10", ""), deal("D3", "2026-03-10", -5), deal("D4", "2026-03-10", "12k"),
                 deal("D5", "2026-03-10", "nan")])
    assert ctx.deals == {}
    assert "amount is zero" in reasons(ctx, "D1")
    assert "amount is blank" in reasons(ctx, "D2")
    assert "amount is negative" in reasons(ctx, "D3")
    assert any("not a number" in r for r in reasons(ctx, "D4"))
    assert any("not a number" in r for r in reasons(ctx, "D5"))
    assert run(ctx).lines == []


def test_no_owner_unknown_owner_and_non_ae_owner():
    ctx = world([deal("D1", "2026-03-10", 1000, owner=""), deal("D2", "2026-03-10", 1000, owner="R99"), deal("D3", "2026-03-10", 1000, owner="R12")])
    assert ctx.deals == {}
    assert "deal has no owner" in reasons(ctx, "D1")
    assert any("not a known rep" in r for r in reasons(ctx, "D2"))
    assert any("not an Account Executive" in r for r in reasons(ctx, "D3"))


def test_bad_dates_and_dates_outside_the_run():
    ctx = world([deal("D1", "", 1000), deal("D2", "2026-02-30", 1000), deal("D3", "2026-12-15", 1000), deal("D4", "2025-01-15", 1000)])
    assert ctx.deals == {}
    assert "close date is blank" in reasons(ctx, "D1")
    assert any("not a valid date" in r for r in reasons(ctx, "D2"))
    assert any("after the as-of date" in r for r in reasons(ctx, "D3"))
    assert reasons(ctx, "D4") == []        # before the attainment months: quietly out of scope


def test_open_and_lost_deals_are_ignored():
    ctx = world([deal("D1", "2026-03-10", 1000, outcome="lost"), deal("D2", "2026-03-10", 1000, outcome="open")])
    assert ctx.deals == {} and ctx.exceptions == []


def test_bad_contract_term_is_quarantined_and_bad_payment_terms_default():
    ctx = world([deal("D1", "2026-03-10", 1000, term=""), deal("D2", "2026-03-10", 1000, term="x"), deal("D3", "2026-03-10", 1000, terms="")])
    assert set(ctx.deals) == {"D3"}
    assert ctx.deals["D3"].terms_days == 30
    assert any("payment terms" in r for r in reasons(ctx, "D3"))


def test_exact_duplicate_counts_once_and_conflicting_duplicate_pays_nobody():
    a = deal("D1", "2026-03-10", 1000)
    ctx = world([a, dict(a)])
    assert list(ctx.deals) == ["D1"]
    assert any("exact duplicate" in r for r in reasons(ctx, "D1"))
    ctx = world([deal("D2", "2026-03-10", 1000), deal("D2", "2026-03-10", 2000)])
    assert ctx.deals == {}
    assert any("conflicting duplicate" in r for r in reasons(ctx, "D2"))


def test_conflicting_duplicates_do_not_depend_on_row_order():
    rows = [deal("D2", "2026-03-10", 1000), deal("D2", "2026-03-10", 2000), deal("D3", "2026-03-11", 500)]
    a = world(rows)
    b = world(list(reversed(rows)))
    assert set(a.deals) == set(b.deals) == {"D3"}


def test_deal_before_owner_start_date_is_quarantined():
    reps = [dict(r) for r in REPS]
    reps[2]["start_date"] = "2026-06-01"
    ctx = world([deal("D1", "2026-05-31", 1000)], reps=reps)
    assert ctx.deals == {}
    assert any("before the owner" in r for r in reasons(ctx, "D1"))


def test_sdr_blank_or_not_an_sdr_is_a_warning_and_the_ae_gets_all_credit():
    ctx = world([deal("D1", "2026-03-10", 10000, source="outbound_sdr", sdr=""), deal("D2", "2026-03-11", 10000, source="outbound_sdr", sdr="R05")])
    assert ctx.deals["D1"].sdr_id == "" and ctx.deals["D2"].sdr_id == ""
    assert any("no SDR id" in r for r in reasons(ctx, "D1"))
    assert any("is not an SDR" in r for r in reasons(ctx, "D2"))
    led = run(ctx)
    assert total(led, rep_id="R12") == 0
    assert all(ln["role"] != "SDR" for ln in led.lines)


def test_ae_with_no_quota_is_held_but_manager_is_paid():
    ctx = world([deal("D1", "2026-03-10", 10000, owner="R06")])
    assert ctx.deals["D1"].ae_held
    led = run(ctx)
    assert [ln["token"] for ln in led.lines] == ["MGR"]
    assert total(led, rep_id="R02") == Decimal("100.00")


def test_plan_version_is_chosen_by_close_date():
    ctx = world([deal("D1", "2026-06-30", 1000), deal("D2", "2026-07-01", 1000)])
    assert ctx.deals["D1"].plan["id"] == "v1" and ctx.deals["D2"].plan["id"] == "v2"


def test_quota_is_a_quarter_by_default_and_follows_weights():
    plan = load_plan(BUILD)
    rep = world([]).reps["R04"]
    assert quota_for(rep, "2026Q2", plan) == Decimal("100000")
    plan.quarter_weights = [Decimal("0.2"), Decimal("0.2"), Decimal("0.25"), Decimal("0.35")]
    assert quota_for(rep, "2026Q1", plan) == Decimal("80000.0")
    assert quota_for(rep, "2026Q4", plan) == Decimal("140000.00")


def test_quota_of_a_new_hire_counts_full_months_in_role():
    plan = load_plan(BUILD)
    reps = [dict(r) for r in REPS]
    reps[2]["start_date"] = "2026-07-06"
    rep = world([], reps=reps).reps["R04"]
    assert quota_for(rep, "2026Q3", plan) == Decimal("100000") * 2 / 3      # August and September
    assert quota_for(rep, "2026Q4", plan) == Decimal("100000")
    assert quota_for(rep, "2026Q2", plan) is None                            # before the start
    reps[2]["start_date"] = "2026-07-01"
    rep = world([], reps=reps).reps["R04"]
    assert quota_for(rep, "2026Q3", plan) == Decimal("100000")
