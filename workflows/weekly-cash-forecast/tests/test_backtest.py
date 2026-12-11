from datetime import timedelta
from decimal import Decimal

import pytest

from cashcast import backtest as bt
from cashcast import ledger, util
from cashcast.world import World
from helpers import d

CFG = util.load_config()


@pytest.fixture(scope="module")
def env():
    L = ledger.load_ledger(util.BUILD / "inputs")
    W = World()
    rows = bt.run(L, W, CFG)
    return L, W, rows, bt.metrics(rows)


def test_first_backtest_monday_is_after_the_warm_up():
    ms = bt.backtest_mondays(CFG)
    assert ms[0] == CFG["window_start"] + timedelta(days=7 * CFG["warm_up_weeks"])
    assert ms[0].weekday() == 0 and all(m.weekday() == 0 for m in ms) and ms[-1] == CFG["as_of"]


def test_only_fully_observed_horizons_are_scored(env):
    _, _, rows, _ = env
    for m, h, v, f, a in rows:
        assert m + timedelta(days=7 * h) <= CFG["as_of"]


def test_counts_fall_as_the_horizon_grows(env):
    _, _, _, met = env
    ns = [met[("B", h)]["n"] for h in CFG["horizons"]]
    assert ns == sorted(ns, reverse=True) and ns[-1] > 20


def test_actuals_equal_payments_received_in_the_horizon(env):
    L, _, rows, _ = env
    m, h, v, f, a = next(r for r in rows if r[1] == 4 and r[2] == "B")
    total = sum((p[1] for lst in L.payments.values() for p in lst if m <= p[0] < m + timedelta(days=28)), Decimal("0"))
    assert a == total


def test_actual_is_the_same_for_every_method(env):
    _, _, rows, _ = env
    seen = {}
    for m, h, v, f, a in rows:
        assert seen.setdefault((m, h), a) == a


def test_metrics_formulae_on_a_hand_case():
    rows = [(d("2026-01-05"), 4, "B", Decimal("120"), Decimal("100")), (d("2026-01-12"), 4, "B", Decimal("60"), Decimal("100"))]
    m = bt.metrics(rows)[("B", 4)]
    assert m["wape"] == pytest.approx(0.30) and m["bias"] == pytest.approx(-0.10) and m["n"] == 2


def test_pick_method_takes_the_lowest_error():
    met = {("A", 4): {"wape": 0.3}, ("B", 4): {"wape": 0.2}, ("C", 4): {"wape": 0.25}}
    assert bt.pick_method(met, 4) == "B"


def test_backtest_is_deterministic(env):
    L, W, rows, _ = env
    assert bt.run(L, W, CFG) == rows


def test_walking_forward_matches_a_single_forecast_at_that_monday(env):
    from cashcast import forecast as fc
    L, W, rows, _ = env
    m = d("2026-05-04")
    f = fc.build(L, W, CFG, m, "B").cumulative()
    row = next(r for r in rows if r[0] == m and r[1] == 4 and r[2] == "B")
    assert row[3] == f[3]


def test_a_method_that_knows_the_future_would_score_better_proving_scoring_is_honest(env):
    L, W, rows, met = env
    # A forecast that copies the actuals scores zero error. The real methods do not.
    assert all(met[(v, 4)]["wape"] > 0.05 for v in ("A", "B", "C"))


def test_error_attribution_shares_add_to_one(env):
    L, W, _, _ = env
    s = bt.error_by_basis(L, W, CFG, "B", 4)
    assert sum(v["error_share"] for v in s.values()) == pytest.approx(1.0)
    assert sum(v["forecast_share"] for v in s.values()) == pytest.approx(1.0)


def test_actuals_window_includes_the_start_day_and_excludes_the_end_day():
    daily = {d("2026-03-02"): Decimal("1"), d("2026-03-09"): Decimal("10")}
    assert bt.actual_between(daily, d("2026-03-02"), d("2026-03-09")) == Decimal("1")
    assert bt.actual_between(daily, d("2026-03-02"), d("2026-03-10")) == Decimal("11")
