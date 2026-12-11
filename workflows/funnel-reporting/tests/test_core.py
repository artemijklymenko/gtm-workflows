import datetime as dt

import pytest

from fixtures import CFG, REPS, mk, ctx_for, d
from funnelpack import cal, freshness, maturity, metrics
from funnelpack.guard import Rate
from funnelpack.metrics import ImmatureCohort


def test_nearest_rank_matches_counting_definition():
    vals = [5, 1, 9, 3, 7, 2, 8, 4, 6, 10]
    for q in (0.1, 0.5, 0.9, 1.0):
        v = maturity.nearest_rank(vals, q)
        assert sum(1 for x in vals if x <= v) / len(vals) >= q
        smaller = [x for x in vals if x < v]
        assert not smaller or sum(1 for x in vals if x <= max(smaller)) / len(vals) < q


def test_maturity_uses_resolved_deals_only():
    deals = [mk("a", "2026-01-01", "won", close="2026-01-11"), mk("b", "2026-01-01", "lost", close="2026-04-11"),
             mk("c", "2026-01-01", "open")]
    assert sorted(maturity.resolved_cycle_days(deals)) == [10, 100]


def test_maturity_floor():
    deals = [mk("a", "2026-01-01", "won", close="2026-01-04")]
    assert maturity.maturity_days(deals, CFG) == CFG["maturity"]["floor_days"]


@pytest.mark.parametrize("offset,mature", [(0, True), (1, True), (-1, False)])
def test_month_maturity_boundary(offset, mature):
    month = d("2026-04-01")
    days = 100
    as_of = cal.month_end(month) + dt.timedelta(days=days + offset)
    assert maturity.is_mature(month, as_of, days) is mature


def test_mature_months_on_config():
    assert maturity.mature_months(CFG["window_start"], CFG["as_of"], 207)[-1] == d("2026-04-01")


def test_add_months_and_quarter_after():
    assert cal.add_months(d("2026-11-01"), 2) == d("2027-01-01")
    assert cal.quarter_after(d("2026-11-30")) == (d("2027-01-01"), d("2027-03-31"))
    assert cal.quarter_after(d("2026-08-31")) == (d("2026-10-01"), d("2026-12-31"))
    assert cal.quarter_after(d("2026-12-31")) == (d("2027-01-01"), d("2027-03-31"))


def small_ctx():
    deals = [mk("w1", "2026-01-05", "won", close="2026-02-10", amount=20000, stage_path=["Discovery", "Qualified"]),
             mk("l1", "2026-01-06", "lost", close="2026-05-10", amount=10000, stage_path=["Discovery"]),
             mk("o1", "2026-01-07", "open", amount=30000),
             mk("l2", "2026-01-08", "lost", close="2026-07-10", amount=40000),
             mk("n1", "2026-11-03", "open", amount=5000)]
    return ctx_for(deals)


def test_win_rate_count_and_value_are_separate_numbers():
    ctx = small_ctx()
    ctx.mature = [d("2026-01-01")]
    c = metrics.win_rate_count(ctx, [d("2026-01-01")])
    v = metrics.win_rate_value(ctx, [d("2026-01-01")])
    assert (c.num, c.den) == (1, 4) and c.value == 0.25
    assert v.value == 20000 / 100000


def test_win_rate_refuses_immature_cohort():
    ctx = small_ctx()
    with pytest.raises(ImmatureCohort, match="2026-11"):
        metrics.win_rate_count(ctx, [d("2026-11-01")])
    with pytest.raises(ImmatureCohort):
        metrics.win_rate_value(ctx, [d("2026-11-01")])


def test_cohort_won_share_by_age():
    ctx = small_ctx()
    m = d("2026-01-01")
    assert metrics.cohort_won_share(ctx, m, 0).num == 0
    assert metrics.cohort_won_share(ctx, m, 1).num == 1
    assert metrics.cohort_won_share(ctx, m).value == 0.25
    assert metrics.cohort_won_share(ctx, d("2026-11-01"), 1) is None  # december has not happened


def test_opportunities_and_pipeline_created_use_creation_amount():
    ctx = small_ctx()
    ctx.nb[0].history[0].amount = 15000
    assert metrics.opportunities_created(ctx, d("2026-01-01"), d("2026-01-31")) == 4
    assert metrics.pipeline_created(ctx, d("2026-01-01"), d("2026-01-31")) == 15000 + 10000 + 30000 + 40000


def test_expansion_and_other_cohorts_are_not_new_business():
    deals = [mk("a", "2026-01-05"), mk("b", "2026-01-05", source="expansion"), mk("c", "2026-01-05", cohort="pre_window")]
    ctx = ctx_for(deals)
    assert [x.deal_id for x in ctx.nb] == ["a"] and len(ctx.expansion) == 1


def test_average_deal_size_and_cycle_anchor_on_close_date():
    deals = [mk("a", "2026-01-05", "won", close="2026-03-05", amount=100),
             mk("b", "2026-01-05", "won", close="2026-04-05", amount=300),
             mk("c", "2026-01-05", "lost", close="2026-03-06", amount=999)]
    ctx = ctx_for(deals)
    r = metrics.average_deal_size(ctx, d("2026-03-01"), d("2026-03-31"))
    assert (r.num, r.den) == (100, 1)
    days, n = metrics.sales_cycle_days(ctx, d("2026-03-01"), d("2026-04-30"))
    assert n == 2 and days == (59 + 90) / 2


def test_source_mix_sums_to_one():
    deals = [mk("a", "2026-01-05"), mk("b", "2026-01-06", source="partner"), mk("c", "2026-01-07", source="partner")]
    mix = metrics.source_mix(ctx_for(deals), d("2026-01-01"), d("2026-01-31"))
    assert sum(r.value for r in mix.values()) == pytest.approx(1)
    assert mix["partner"].num == 2


def test_pipeline_coverage():
    ctx = ctx_for([])
    out = metrics.pipeline_coverage(ctx, [(500000, d("2027-02-01")), (900000, d("2027-05-01"))], (d("2027-01-01"), d("2027-03-31")))
    assert out["quota"] == 200000 and out["pipeline"] == 500000 and out["ratio"] == 2.5


def test_sales_velocity_hand_calculation():
    deals = [mk("a", "2026-01-05", "won", close="2026-03-05", amount=100), mk("b", "2026-01-06", "lost", close="2026-03-06")]
    ctx = ctx_for(deals)
    ctx.mature = [d("2026-01-01")]
    v = metrics.sales_velocity(ctx, d("2026-01-01"), d("2026-03-31"), [d("2026-01-01")])
    # 2 opps in 90 days, win rate 0.5, size 100, cycle 59 days
    assert v == pytest.approx((2 / 90) * 0.5 * 100 / 59)


def test_stage_moves_counted():
    skip = mk("s", "2026-01-05", stage_path=["Discovery", "Solution Fit"])
    back = mk("b", "2026-01-05", stage_path=["Discovery", "Qualified", "Discovery"])
    rep = mk("r", "2026-01-05", stage_path=["Discovery", "Qualified", "Qualified"])
    lost = mk("l", "2026-01-05", "lost", close="2026-02-01", stage_path=["Discovery", "Qualified", "Solution Fit"])
    ctx = ctx_for([skip, back, rep, lost])
    out = metrics.stage_moves_out_of_order(ctx, ctx.nb)
    assert out == {"skipped": 1, "backward": 1, "repeated": 1}


def test_skipped_stage_does_not_exceed_hundred_percent():
    skip = mk("s", "2026-01-05", stage_path=["Discovery", "Solution Fit"])
    ctx = ctx_for([skip])
    ctx.mature = [d("2026-01-01")]
    m = [d("2026-01-01")]
    for i in range(5):
        r = metrics.stage_conversion(ctx, m, i)
        assert r.value is None or r.value <= 1
    assert metrics.stage_conversion(ctx, m, 1).den == 1  # counts as having reached Qualified


def test_time_in_stage_median_over_completed_passes():
    a = mk("a", "2026-01-05", stage_path=["Discovery", "Qualified"], days_between=10)
    b = mk("b", "2026-01-05", stage_path=["Discovery", "Qualified"], days_between=30)
    c = mk("c", "2026-01-05", stage_path=["Discovery", "Qualified"], days_between=20)
    ctx = ctx_for([a, b, c])
    med, n = metrics.time_in_stage_days(ctx, "Discovery", ctx.nb)
    assert (med, n) == (20.0, 3)


def test_rate_value_none_when_empty():
    assert Rate(0, 0).value is None


# freshness
SNAPS = {d("2026-11-23") - dt.timedelta(days=7 * i): 10 for i in range(0, 52)}


def test_fresh_data_passes():
    assert freshness.check(SNAPS, d("2026-11-29"), d("2026-11-30"), CFG) == []


def test_old_snapshot_refuses():
    snaps = {k: v for k, v in SNAPS.items() if k <= d("2026-11-09")}
    probs = freshness.check(snaps, d("2026-11-29"), d("2026-11-30"), CFG)
    assert any("21 days before" in p for p in probs)
    with pytest.raises(freshness.StaleData, match="was not built"):
        freshness.require_fresh(snaps, d("2026-11-29"), d("2026-11-30"), CFG)


def test_missing_week_refuses():
    snaps = dict(SNAPS)
    del snaps[d("2026-06-15")]
    probs = freshness.check(snaps, d("2026-11-29"), d("2026-11-30"), CFG)
    assert any("missing: 2026-06-15" in p for p in probs)


def test_missing_first_week_refuses():
    snaps = dict(SNAPS)
    del snaps[d("2025-12-01")]
    assert any("2025-12-01" in p for p in freshness.check(snaps, d("2026-11-29"), d("2026-11-30"), CFG))


def test_empty_snapshot_and_stale_history():
    snaps = dict(SNAPS)
    snaps[d("2026-11-23")] = 0
    assert any("no rows" in p for p in freshness.check(snaps, d("2026-11-29"), d("2026-11-30"), CFG))
    assert any("latest stage change" in p for p in freshness.check(SNAPS, d("2026-10-01"), d("2026-11-30"), CFG))
    assert freshness.check({}, None, d("2026-11-30"), CFG)
