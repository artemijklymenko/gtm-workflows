from decimal import Decimal

from stackaudit import rightsize
from stackaudit.config import load_config
from stackaudit.usage import CLASSES, classify_seats

CFG = load_config()


def counts(**kw):
    c = {k: 0 for k in CLASSES}
    c.update(kw)
    return c


def contract(bought=20, price="10", uplift=0, floor=None):
    return {"seats_bought": bought, "unit_price": Decimal(price), "uplift_pct": uplift, "floor_pct": floor, "price_model": "per_seat_month"}


def test_unused_and_leaver_seats_come_out_at_renewal():
    r = rightsize.rightsize(contract(20), counts(active=10, unused_never=3, leaver=2, unassigned=0), CFG)
    # 15 assigned, 10 kept, 10 percent headroom = 11
    assert r["keep_low"] == 10 and r["target_base"] == 11 and r["removed_base"] == 9


def test_headroom_rounds_up():
    assert rightsize.target_seats(contract(50), 11, CFG)[0] == 13   # 12.1 rounds up


def test_target_never_exceeds_seats_bought():
    r = rightsize.rightsize(contract(10), counts(active=10), CFG)
    assert r["target_base"] == 10 and r["saving_base"] == 0


def test_floor_percentage_binds():
    r = rightsize.rightsize(contract(20, floor=60), counts(active=4), CFG)
    assert r["target_base"] == 12 and r["floor_binds"]


def test_underused_seats_are_the_high_case_only():
    r = rightsize.rightsize(contract(30), counts(active=10, underused=6), CFG)
    assert r["keep_low"] == 16 and r["keep_high"] == 10 and r["saving_high"] > r["saving_base"]


def test_saving_uses_the_price_after_the_uplift():
    r = rightsize.rightsize(contract(20, price="10", uplift=20), counts(active=9, unused_never=1), CFG)
    # keep 9 -> 10 seats; 10 seats removed at 12.00 a month for 12 months
    assert r["saving_base"] == Decimal("1440.00")


def test_extra_seats_from_a_migration_raise_the_target_and_may_pass_the_seats_bought():
    base = rightsize.rightsize(contract(10), counts(active=9), CFG)
    more = rightsize.rightsize(contract(10), counts(active=9), CFG, extra=3)
    assert more["target_base"] > base["target_base"] and more["target_base"] > 10 and more["saving_base"] < 0


def test_a_leaver_is_always_removable_even_if_active(data, cfg):
    rows = classify_seats(data, cfg)
    table = {r["tool_id"]: r for r in rightsize.rightsizing_table(data, cfg, rows)}
    t = table["T01"]
    assert t["counts"]["leaver"] == 4
    assert t["keep_low"] == t["assigned"] - t["counts"]["leaver"] - t["counts"]["unused_never"] - t["counts"]["unused_lapsed"]


def test_table_has_only_per_seat_contracts(data, cfg):
    table = rightsize.rightsizing_table(data, cfg, classify_seats(data, cfg))
    assert {r["tool_id"] for r in table} == {t for t, c in data.contracts.items() if c["price_model"] == "per_seat_month"}


def test_target_between_floor_and_bought_for_all_real_contracts(data, cfg):
    for r in rightsize.rightsizing_table(data, cfg, classify_seats(data, cfg)):
        assert r["floor_seats"] <= r["target_base"] <= r["seats_bought"]
        assert r["target_high"] <= r["target_base"]
        assert r["saving_base"] >= 0 and r["saving_high"] >= r["saving_base"]


def test_nothing_is_saved_before_the_renewal(data, cfg):
    for r in rightsize.rightsizing_table(data, cfg, classify_seats(data, cfg)):
        assert r["effective"] >= data.contracts[r["tool_id"]]["renewal"] >= cfg["as_of"]
