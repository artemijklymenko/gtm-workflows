import random
from datetime import date

import pytest

from helpers import acct, deal, make_ctx
from routing import backtest as bt

T = date(2026, 3, 2)


def world():
    accounts = [acct(f"A{i}", f"Name{i} Freight", fw=500) for i in range(1, 6)]
    deals = {
        "A1": [deal("D1", date(2026, 3, 20))],                     # 18 days after: a hit
        "A2": [deal("D2", date(2026, 5, 2))],                      # 61 days after: not a hit
        "A4": [deal("D4", date(2026, 5, 1))],                      # exactly 60 days after: a hit
        "A5": [deal("D5", T)],                                     # created on the day: open deal, not in the pool
    }
    return make_ctx(accounts, deals=deals)


def test_hit_edges():
    d = [date(2026, 3, 2), date(2026, 5, 1)]
    assert not bt.hit([date(2026, 3, 2)], T, 60)          # created on the day is not after it
    assert bt.hit([date(2026, 3, 3)], T, 60)
    assert bt.hit([date(2026, 5, 1)], T, 60)              # day 60
    assert not bt.hit([date(2026, 5, 2)], T, 60)          # day 61
    assert bt.hit(d, T, 60)


def test_expansion_deals_are_not_new_deals(cfg):
    ctx = make_ctx([acct("A1", "Alpha")], deals={"A1": [deal("D1", date(2026, 3, 10), source="expansion"), deal("D2", date(2026, 3, 12))]})
    assert bt.new_business_dates(ctx, cfg) == {"A1": [date(2026, 3, 12)]}


def test_wilson():
    assert bt.wilson(0, 0, 1.96) == (0.0, 0.0)
    lo, hi = bt.wilson(50, 100, 1.96)
    assert round(lo, 3) == 0.404 and round(hi, 3) == 0.596


def test_counts_by_hand(cfg):
    ctx = world()
    nb = bt.new_business_dates(ctx, cfg)
    pools, bands = bt.build_pools(ctx, cfg, {T}, [("A1", T, "new_hire")], nb)
    members = {a for band in pools[T].values() for a, _ in band}
    assert members == {"A1", "A2", "A3", "A4"}                 # A5 has an open deal
    g = bt.evaluate_group([("A1", T, "new_hire")], pools, bands, cfg, "t")
    assert (g["units"], g["hits"], g["ctrl_units"], g["ctrl_hits"]) == (1, 1, 3, 1)
    assert g["rate"] == 1.0 and round(g["matched_rate"], 4) == round(1 / 3, 4) and round(g["lift"], 2) == 3.0
    assert 0.40 < g["p_value"] < 0.60                          # one draw from a pool that is half hits


def test_a_recently_alerted_account_is_not_a_comparison_account(cfg):
    ctx = world()
    nb = bt.new_business_dates(ctx, cfg)
    alerts = [("A3", date(2026, 2, 20), "new_hire"), ("A1", T, "new_hire")]
    pools, _ = bt.build_pools(ctx, cfg, {T}, alerts, nb)
    assert "A3" not in {a for band in pools[T].values() for a, _ in band}


def test_all_chosen_means_no_chance_story(cfg):
    ctx = world()
    nb = bt.new_business_dates(ctx, cfg)
    units = [("A1", T, "x"), ("A2", T, "x"), ("A3", T, "x"), ("A4", T, "x")]
    pools, bands = bt.build_pools(ctx, cfg, {T}, units, nb)
    g = bt.evaluate_group(units, pools, bands, cfg, "all")
    assert g["hits"] == 2 and g["ctrl_units"] == 0 and g["p_value"] > 0.99


def test_membership_does_not_depend_on_deals_created_after_the_day(cfg):
    a = world()
    b = world()
    b.deals_by_account["A3"] = [deal("DX", date(2026, 3, 15)), deal("DY", date(2026, 3, 16), date(2026, 3, 17), "won")]
    pa, _ = bt.build_pools(a, cfg, {T}, [], bt.new_business_dates(a, cfg))
    pb, _ = bt.build_pools(b, cfg, {T}, [], bt.new_business_dates(b, cfg))
    assert {x for band in pa[T].values() for x, _ in band} == {x for band in pb[T].values() for x, _ in band}
    assert pa[T] != pb[T]                       # only the hit flags moved


def test_signals_after_the_last_date_are_left_out(cfg, full_run):
    r = bt.run_backtest(full_run["result"], full_run["ctx"], cfg, groups_only=["all"])
    last = bt.last_unit_date(cfg)
    assert last == date(2026, 10, 1)
    assert r["alerts_in_window"] == sum(1 for a in full_run["result"]["alerts"] if a["arrived_at"].date() <= last)
    assert r["alerts"]["all"]["units"] <= r["alerts_in_window"]


def test_random_choice_gives_no_lift_and_an_ordinary_p_value(cfg, full_run):
    """Picking accounts at random from the comparison pool must not look special."""
    ctx = full_run["ctx"]
    nb = bt.new_business_dates(ctx, cfg)
    days = [date(2026, 1, 5) + __import__("datetime").timedelta(days=7 * i) for i in range(30)]
    pools, bands = bt.build_pools(ctx, cfg, set(days), [], nb)
    rng = random.Random(5)
    units = []
    for d in days:
        flat = [a for band in pools[d].values() for a, _ in band]
        units += [(a, d, "x") for a in rng.sample(flat, 5)]
    g = bt.evaluate_group(units, pools, bands, cfg, "random")
    assert 0.7 < g["lift"] < 1.4 and g["p_value"] > 0.01


def test_a_group_chosen_for_its_outcome_is_not_chance(cfg, full_run):
    ctx = full_run["ctx"]
    nb = bt.new_business_dates(ctx, cfg)
    days = [date(2026, 1, 5) + __import__("datetime").timedelta(days=7 * i) for i in range(30)]
    pools, bands = bt.build_pools(ctx, cfg, set(days), [], nb)
    units = []
    for d in days:
        units += [(a, d, "x") for band in pools[d].values() for a, h in band if h][:3]
    g = bt.evaluate_group(units, pools, bands, cfg, "chosen")
    assert g["rate"] == 1.0 and g["p_value"] < 0.01 and g["lift"] > 2


def test_the_backtest_is_deterministic(cfg, full_run):
    a = bt.run_backtest(full_run["result"], full_run["ctx"], cfg, groups_only=["new_hire"])
    b = bt.run_backtest(full_run["result"], full_run["ctx"], cfg, groups_only=["new_hire"])
    assert a == b
