import datetime as dt

import pytest

from fixtures import CFG, REPS, mk, ctx_for, d
from funnelpack import changes, cohorts, economics, funnel, leaks, metrics
from funnelpack.spend import SpendTable

FULL = ["Discovery", "Qualified", "Solution Fit", "Proposal", "Negotiation"]


def mature_ctx(deals, **kw):
    ctx = ctx_for(deals, **kw)
    ctx.mature = [d("2026-01-01"), d("2026-02-01")]
    return ctx


def pop():
    """Ten January deals: 2 won, 3 lost at Discovery, 2 lost at Proposal, 2 open at Qualified, 1 skipped to Proposal and won."""
    deals = []
    deals += [mk("w%d" % i, "2026-01-05", "won", FULL, close="2026-03-01", segment="LOG_MM", source="inbound") for i in range(2)]
    deals += [mk("ld%d" % i, "2026-01-06", "lost", ["Discovery"], close="2026-02-01", segment="FS_MM", source="partner") for i in range(3)]
    deals += [mk("lp%d" % i, "2026-01-07", "lost", ["Discovery", "Qualified", "Solution Fit", "Proposal"], close="2026-04-01",
                 segment="LOG_MM", source="outbound_sdr", owner="R05") for i in range(2)]
    deals += [mk("oq%d" % i, "2026-01-08", "open", ["Discovery", "Qualified"], segment="FS_MM", source="inbound") for i in range(2)]
    deals += [mk("sk", "2026-01-09", "won", ["Discovery", "Proposal"], close="2026-03-05", segment="LOG_MM", source="inbound")]
    return deals


def test_funnel_table_counts_by_hand():
    ctx = mature_ctx(pop())
    rows = funnel.funnel_table(ctx, [d("2026-01-01")])
    reached = [r["reached"] for r in rows]
    # Qualified: all but the 3 lost at Discovery. Solution Fit: 2 won, 2 lost at Proposal, and the deal that skipped to Proposal and won.
    assert reached == [10, 7, 5, 5, 3]
    assert [r["advanced"] for r in rows] == [7, 5, 5, 3, 3]
    assert rows[0]["lost_here"] == 3 and rows[1]["open_here"] == 2


def test_skipped_stage_counted_and_reached_semantics():
    ctx = mature_ctx(pop())
    sub = [x for x in ctx.nb if x.deal_id == "sk"]
    assert metrics.stage_moves_out_of_order(ctx, sub) == {"skipped": 2, "backward": 0, "repeated": 0}  # Discovery to Proposal, then Proposal to Closed Won
    assert ctx.reach["sk"] == 5


def test_funnel_identity_holds_on_fixture():
    ctx = mature_ctx(pop())
    rows = funnel.funnel_table(ctx, [d("2026-01-01")])
    nxt = [r["reached"] for r in rows][1:] + [3]
    for r, n in zip(rows, nxt):
        assert r["reached"] - n == r["lost_here"] + r["open_here"]


def test_by_dimension_sums_to_total():
    ctx = mature_ctx(pop())
    m = [d("2026-01-01")]
    total = funnel.funnel_table(ctx, m)
    for getter in (lambda x: x.segment, lambda x: x.source, lambda x: x.owner):
        rows = funnel.by_dimension(ctx, m, getter, lambda k: k)
        assert sum(r["deals"] for r in rows) == 10
        for i in funnel.TRANSITIONS:
            assert sum(r["conv"][i].den for r in rows) == total[i]["reached"]
            assert sum(r["conv"][i].num for r in rows) == total[i]["advanced"]


def test_thin_flag():
    ctx = mature_ctx(pop())
    assert all(r["thin"] for r in funnel.funnel_table(ctx, [d("2026-01-01")]))


def test_stale_open_counts_old_stage_changes():
    ctx = mature_ctx(pop())
    opens, stale = funnel.stale_open(ctx, [d("2026-01-01")])
    assert (opens, stale) == (2, 2)  # last change in January, as-of November


def test_stale_open_fresh_deal_is_not_stale():
    deal = mk("n", "2026-01-05", "open", ["Discovery"])
    deal.history[-1].at = dt.datetime(2026, 11, 20, 9)
    ctx = mature_ctx([deal])
    assert funnel.stale_open(ctx, [d("2026-01-01")]) == (1, 0)


def test_cohort_table_shape_and_flags():
    ctx = ctx_for(pop())
    ctx.maturity_days = 100
    rows = cohorts.cohort_table(ctx)
    jan = rows[1]
    assert jan["month"] == d("2026-01-01") and jan["created"] == 10
    assert jan["cells"][0]["rate"].num == 0
    assert jan["cells"][2]["rate"].num == 3          # won by end of March
    assert jan["cells"][2]["settled"] is False       # 59 days after January's end
    assert jan["cells"][5]["settled"] is True        # 150 days after
    assert jan["cells"][10]["rate"] is not None and jan["cells"][11] is None
    assert rows[-1]["cells"][1] is None              # December 2026 does not exist yet


def test_maturity_example_uses_young_months_only():
    ctx = ctx_for(pop() + [mk("y", "2026-11-03"), mk("y2", "2026-10-03", "won", close="2026-10-20")])
    ctx.maturity_days = 200
    ctx.mature = [m for m in ctx.months if m <= d("2026-04-01")]
    ex = cohorts.maturity_example(ctx)
    assert ex["young_months"][-1] == d("2026-11-01")
    assert ex["naive"].den == 2 and ex["naive"].num == 1
    assert ex["matured"].den == 10


def test_leaks_rank_by_euros_and_exclude_thin_cells():
    deals = []
    # segment A: 30 deals, 3 reach Qualified. segment B: 30 deals, 27 reach Qualified. segment C: 10 deals only (thin)
    for i in range(30):
        deals.append(mk("a%d" % i, "2026-01-05", "lost", ["Discovery"] if i >= 3 else ["Discovery", "Qualified"], close="2026-02-10",
                        segment="LOG_MM", source="inbound"))
    for i in range(30):
        deals.append(mk("b%d" % i, "2026-01-05", "lost", ["Discovery"] if i >= 27 else ["Discovery", "Qualified"], close="2026-02-10",
                        segment="FS_MM", source="inbound"))
    for i in range(10):
        deals.append(mk("c%d" % i, "2026-01-05", "lost", ["Discovery"], close="2026-02-10", segment="HC_MM", source="inbound"))
    deals.append(mk("open_a", "2025-12-05", "open", ["Discovery"], segment="LOG_MM", source="inbound", amount=500000))
    ctx = mature_ctx(deals)
    res = leaks.find_leaks(ctx)
    segs = [r for r in res["rows"] if r["family"] == ("segment",) and r["stage_index"] == 0]
    assert segs and segs[0]["key"] == ("LOG_MM",)
    assert all(r["cell"].den >= CFG["leaks"]["min_entered"] for r in res["rows"] + res["end_to_end"])
    assert not any(r["key"] == ("HC_MM",) for r in res["rows"])
    assert res["thin"] > 0
    assert segs[0]["open_value"] == 500000 and segs[0]["at_stake"] == pytest.approx(segs[0]["gap"] * 500000)
    assert res["rows"] == sorted(res["rows"], key=lambda r: (-r["at_stake"], -r["gap"], r["family"], r["key"], r["stage_index"]))


def test_leaks_ignore_cells_that_do_better_than_the_rest():
    deals = [mk("a%d" % i, "2026-01-05", "won", FULL, close="2026-03-01", segment="LOG_MM") for i in range(25)]
    deals += [mk("b%d" % i, "2026-01-05", "lost", ["Discovery"], close="2026-02-01", segment="FS_MM") for i in range(25)]
    res = leaks.find_leaks(mature_ctx(deals))
    assert all(r["key"] != ("LOG_MM",) for r in res["rows"] if r["family"] == ("segment",))


def test_headline_flags_nothing_on_tiny_data():
    deals = [mk("a%d" % i, "2026-10-%02d" % (i + 1)) for i in range(5)] + [mk("b%d" % i, "2026-07-%02d" % (i + 1)) for i in range(4)]
    rows = changes.headline(ctx_for(deals))
    tested = [r for r in rows if r["verdict"]]
    assert tested and not any(r["verdict"].called for r in tested)


def test_headline_calls_a_real_change():
    deals = [mk("a%d" % i, "2026-10-%02d" % (i % 28 + 1)) for i in range(300)]
    deals += [mk("b%d" % i, "2026-07-%02d" % (i % 28 + 1)) for i in range(120)]
    rows = {r["key"]: r for r in changes.headline(ctx_for(deals))}
    assert rows["opps"]["verdict"].called and rows["opps"]["current"] == 300 and rows["opps"]["prior"] == 120


def test_guard_in_action_picks_largest_stopped_move():
    deals = [mk("a%d" % i, "2026-10-%02d" % (i + 1)) for i in range(11)] + [mk("b%d" % i, "2026-07-%02d" % (i + 1)) for i in range(10)]
    rows = changes.headline(ctx_for(deals))
    top = changes.guard_in_action(rows)
    stopped = [r for r in rows if r["verdict"] and r["verdict"].looked_big and not r["verdict"].called]
    assert top is None or abs(top["verdict"].relative) == max(abs(r["verdict"].relative) for r in stopped)


def test_periods_are_calendar_quarters_back():
    ctx = ctx_for([])
    cur, prior = ctx.periods()
    assert cur == (d("2026-09-01"), d("2026-11-30")) and prior == (d("2026-06-01"), d("2026-08-31"))


def test_cohort_periods_need_four_mature_months():
    ctx = ctx_for([])
    ctx.mature = [d("2026-01-01")] * 3
    assert ctx.cohort_periods() is None
    ctx.mature = [d("2025-12-01"), d("2026-01-01"), d("2026-02-01"), d("2026-03-01")]
    assert ctx.cohort_periods() == ([d("2026-02-01"), d("2026-03-01")], [d("2025-12-01"), d("2026-01-01")])


def spend_table(values, problems=()):
    return SpendTable(values, list(problems), [], CFG["population"]["new_business_sources"], [])


def test_economics_by_hand_and_dropped_months():
    deals = [mk("i%d" % i, "2026-01-05", "won" if i < 2 else "lost", FULL, close="2026-02-20", source="inbound", amount=24000) for i in range(10)]
    deals += [mk("p1", "2026-02-05", "won", FULL, close="2026-03-20", source="partner", amount=12000)]
    sp = spend_table({("inbound", d("2026-01-01")): 5000.0, ("inbound", d("2026-02-01")): 1000.0,
                      ("partner", d("2026-01-01")): 800.0})
    ctx = mature_ctx(deals, spend=sp)
    eco = {r["source"]: r for r in economics.source_economics(ctx)}
    i = eco["inbound"]
    assert i["spend"] == 6000 and i["opps"] == 10 and i["cost_per_opp"] == 600
    assert i["won"] == 2 and i["cost_per_won"] == 3000 and i["avg_won"] == 24000
    # payback: 3000 / (24000 / 12 * 0.75)
    assert i["payback"] == pytest.approx(3000 / 1500)
    assert i["thin"] is True
    p = eco["partner"]
    assert p["months"] == [d("2026-01-01")] and p["dropped"] == [d("2026-02-01")]
    assert p["opps"] == 0


def test_economics_without_spend_table():
    assert economics.source_economics(mature_ctx([])) is None


def test_cost_per_won_refuses_immature_months():
    ctx = mature_ctx([], spend=spend_table({("inbound", d("2026-11-01")): 1.0}))
    with pytest.raises(metrics.ImmatureCohort):
        metrics.cost_per_won_deal(ctx, "inbound", [d("2026-11-01")])


def test_payback_none_without_wins():
    deals = [mk("a", "2026-01-05", "lost", FULL, close="2026-02-20", source="inbound")]
    ctx = mature_ctx(deals, spend=spend_table({("inbound", d("2026-01-01")): 100.0}))
    assert metrics.payback_months(ctx, "inbound", [d("2026-01-01")]) is None


def test_leaks_ignore_a_gap_smaller_than_the_floor():
    # 25 of 30 against 26 of 30 reaching Qualified is a gap of about 3 points: noise on a small sample, not ranked.
    def seg(prefix, name, reach):
        return [mk("%s%d" % (prefix, i), "2026-01-05", "lost", ["Discovery"] if i >= reach else ["Discovery", "Qualified"],
                   close="2026-02-10", segment=name, source="inbound") for i in range(30)]
    deals = seg("a", "LOG_MM", 25) + seg("b", "FS_MM", 26)
    deals.append(mk("open_a", "2025-12-05", "open", ["Discovery"], segment="LOG_MM", source="inbound", amount=500000))
    res = leaks.find_leaks(mature_ctx(deals))
    assert res["rows"] + res["end_to_end"] == [] or all(r["gap"] >= 0.05 for r in res["rows"] + res["end_to_end"])
    assert not any(r["stage_index"] == 0 and r["key"] in (("LOG_MM",), ("FS_MM",)) for r in res["rows"])
    # a wider gap is still ranked
    deals = seg("a", "LOG_MM", 10) + seg("b", "FS_MM", 28)
    deals.append(mk("open_a", "2025-12-05", "open", ["Discovery"], segment="LOG_MM", source="inbound", amount=500000))
    res = leaks.find_leaks(mature_ctx(deals))
    assert any(r["key"] == ("LOG_MM",) and r["stage_index"] == 0 for r in res["rows"])
