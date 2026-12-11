from datetime import date

from stackaudit import usage
from stackaudit.config import load_config
from stackaudit.load import Data
from stackaudit.usage import annual_cost, classify_seats, renewal_cost


def mini(seat_rows, users, usage_rows, cfg_over=None):
    """Build a tiny Data object for a rule test."""
    d = Data()
    cfg = load_config()
    d.tools["T1"] = {"tool_id": "T1", "name": "Tool", "category": "X", "owner_team": "Sales", "personal": False, "creates_records": False, "crm_link": "none", "admin_user": ""}
    for u, status, left in users:
        d.users[u] = {"user_id": u, "label": u, "team": "Sales", "kind": "person", "status": status, "left_date": left}
    for u, typ, assigned in seat_rows:
        d.seats.append({"tool_id": "T1", "user_id": u, "seat_type": typ, "assigned": assigned})
    for (u, m), (lg, ka) in usage_rows.items():
        d.usage.setdefault(("T1", u), {})[m] = (lg, ka)
    return d, cfg


OCT, NOV, SEP = date(2026, 10, 1), date(2026, 11, 1), date(2026, 9, 1)
OLD = date(2025, 1, 1)


def cls(seat_rows, users, usage_rows):
    d, cfg = mini(seat_rows, users, usage_rows)
    return {r["user_id"]: r["class"] for r in classify_seats(d, cfg)}


def test_a_login_without_a_key_action_is_not_active():
    c = cls([("a", "standard", OLD)], [("a", "active", None)], {("a", NOV): (30, 0), ("a", OCT): (30, 0)})
    assert c["a"] == "unused_never"


def test_one_key_action_in_the_window_is_active_or_underused():
    c = cls([("a", "standard", OLD), ("b", "standard", OLD)], [("a", "active", None), ("b", "active", None)],
            {("a", NOV): (1, 1), ("b", OCT): (1, 9)})
    assert c == {"a": "underused", "b": "active"}


def test_underused_boundary_is_five_actions():
    c = cls([("a", "standard", OLD), ("b", "standard", OLD)], [("a", "active", None), ("b", "active", None)],
            {("a", NOV): (1, 4), ("b", NOV): (1, 5)})
    assert c == {"a": "underused", "b": "active"}


def test_used_long_before_the_window_but_not_in_it_is_lapsed():
    c = cls([("a", "standard", OLD)], [("a", "active", None)], {("a", date(2026, 7, 1)): (5, 50)})
    assert c["a"] == "unused_lapsed"


def test_a_quarterly_user_is_quiet_not_unused_and_is_not_removable():
    # one key action in September, none in October or November
    c = cls([("a", "standard", OLD)], [("a", "active", None)], {("a", SEP): (5, 50), ("a", date(2026, 6, 1)): (5, 50)})
    assert c["a"] == "quiet"
    from stackaudit.rightsize import rightsize
    cnt = {k: 0 for k in usage.CLASSES}
    cnt["quiet"] = 3
    r = rightsize({"seats_bought": 3, "unit_price": usage.dec("10"), "uplift_pct": 0, "floor_pct": None, "price_model": "per_seat_month"}, cnt, load_config())
    assert r["removed_base"] == 0 and r["removed_high"] == 0


def test_the_quiet_lookback_boundary():
    # the lookback is four months: Aug is inside, Jul is outside
    assert cls([("a", "standard", OLD)], [("a", "active", None)], {("a", date(2026, 8, 1)): (1, 3)})["a"] == "quiet"
    assert cls([("a", "standard", OLD)], [("a", "active", None)], {("a", date(2026, 7, 1)): (1, 3)})["a"] == "unused_lapsed"


def test_admin_and_integration_seats_are_never_unused():
    c = cls([("a", "admin", OLD), ("s", "integration", OLD)], [("a", "active", None), ("s", "active", None)], {})
    assert c == {"a": "protected", "s": "protected"}


def test_seat_inside_grace_is_not_unused():
    c = cls([("a", "standard", date(2026, 11, 1)), ("b", "standard", date(2026, 10, 31)), ("c", "standard", date(2026, 10, 30))],
            [("a", "active", None), ("b", "active", None), ("c", "active", None)], {})
    assert c["a"] == "grace" and c["b"] == "grace" and c["c"] == "unused_never"


def test_leaver_seat_wins_over_usage():
    c = cls([("a", "standard", OLD)], [("a", "left", date(2026, 10, 20))], {("a", OCT): (9, 99)})
    assert c["a"] == "leaver"


def test_leave_date_after_the_as_of_date_is_not_a_leaver():
    c = cls([("a", "standard", OLD)], [("a", "left", date(2026, 12, 20))], {("a", OCT): (9, 99)})
    assert c["a"] == "active"


def test_a_leaver_is_not_counted_as_an_active_user(data, cfg):
    rows = classify_seats(data, cfg)
    tc = {r["tool_id"]: r for r in usage.tool_costs(data, cfg, rows)}
    # T01 has 4 leavers, one of whom was active in October
    t01 = [r for r in rows if r["tool_id"] == "T01"]
    assert tc["T01"]["seats_active"] == sum(1 for r in t01 if r["class"] in ("active", "underused"))


def test_annual_cost_per_seat_and_flat(data):
    assert annual_cost(data.contracts["T01"]) == data.contracts["T01"]["seats_bought"] * data.contracts["T01"]["unit_price"] * 12
    assert annual_cost(data.contracts["T08"]) == data.contracts["T08"]["unit_price"]


def test_total_is_the_sum_of_the_tools(data, cfg):
    tc = usage.tool_costs(data, cfg, classify_seats(data, cfg))
    assert sum(r["annual_cost"] for r in tc) == sum(annual_cost(c) for c in data.contracts.values())


def test_renewal_cost_applies_the_uplift(data):
    c = data.contracts["T03"]
    assert renewal_cost(c) == annual_cost(c) * 12 / 10  # 20 percent uplift
    assert renewal_cost(data.contracts["T08"]) == annual_cost(data.contracts["T08"])


def test_seat_classes_add_up_to_assigned(data, cfg):
    for r in usage.tool_costs(data, cfg, classify_seats(data, cfg)):
        # seats_active already includes the under-used seats
        total = r["seats_active"] + r["seats_unused_never"] + r["seats_unused_lapsed"] + r["seats_quiet"] + r["seats_leaver"] + r["seats_protected"] + r["seats_grace"]
        assert total == r["seats_assigned"], r["tool_id"]


def test_cost_per_active_user_is_cost_over_active(data, cfg):
    from stackaudit.config import eur
    for r in usage.tool_costs(data, cfg, classify_seats(data, cfg)):
        if r["seats_active"]:
            assert r["cost_per_active_user"] == eur(r["annual_cost"] / r["seats_active"])
        else:
            assert r["cost_per_active_user"] is None


def test_trend_labels():
    cfg = load_config()
    assert usage.trend([10] * 12, cfg)[3] == "flat"
    assert usage.trend([10, 10, 10] + [10] * 6 + [5, 5, 5], cfg)[3] == "falling"
    assert usage.trend([5, 5, 5] + [5] * 6 + [9, 9, 9], cfg)[3] == "rising"
    assert usage.trend([0] * 9 + [2, 2, 2], cfg)[3] == "new"


def test_planted_dormant_seats_are_all_found_as_never_used(data, cfg):
    import csv
    from stackaudit.config import HERE
    got = {(r["tool_id"], r["user_id"]) for r in classify_seats(data, cfg) if r["class"] == "unused_never"}
    with open(HERE / "answer" / "planted.csv", encoding="utf-8", newline="") as f:
        key = {(r["tool_id"], r["other"] or "") for r in csv.DictReader(f) if r["kind"] == "seat_never_used"}
    assert len(key) >= 8
    assert got == key
