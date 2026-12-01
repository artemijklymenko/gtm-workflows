from datetime import date

from helpers import acct, deal, make_ctx, sig
from routing.dedupe import Deduper
from routing.suppress import Suppressor, has_open_deal, is_customer, is_dnc


def test_cross_source_duplicate_inside_the_window(cfg):
    d = Deduper(cfg)
    assert d.check(sig(1, feed="news_wire", event="2026-03-02T09:00:00"), "A1") == (None, None)
    assert d.check(sig(2, feed="press_scan", event="2026-03-03T08:00:00"), "A1") == ("duplicate_cross_source", 1)


def test_same_feed_duplicate(cfg):
    d = Deduper(cfg)
    d.check(sig(1), "A1")
    assert d.check(sig(2, event="2026-03-02T10:00:00"), "A1")[0] == "duplicate_same_feed"


def test_window_edge_is_48_hours(cfg):
    d = Deduper(cfg)
    d.check(sig(1, event="2026-03-02T09:00:00"), "A1")
    assert d.check(sig(2, feed="press_scan", event="2026-03-04T09:00:00"), "A1")[0] == "duplicate_cross_source"   # exactly 48 h
    assert d.check(sig(3, feed="press_scan", event="2026-03-04T09:00:01"), "A1")[0] is None                       # 48 h and 1 s


def test_other_type_or_other_account_is_not_a_duplicate(cfg):
    d = Deduper(cfg)
    d.check(sig(1), "A1")
    assert d.check(sig(2, typ="new_hire", feed="press_scan"), "A1")[0] is None
    assert d.check(sig(3), "A2")[0] is None


def test_a_duplicate_is_compared_with_the_kept_signal_not_with_other_duplicates(cfg):
    d = Deduper(cfg)
    d.check(sig(1, event="2026-03-02T00:00:00"), "A1")
    assert d.check(sig(2, event="2026-03-03T16:00:00"), "A1")[0] is not None     # 40 h: duplicate, not stored
    assert d.check(sig(3, event="2026-03-04T12:00:00"), "A1")[0] is None         # 60 h from the kept one: kept


def test_a_burst_of_twenty_collapses_to_one(cfg):
    d = Deduper(cfg)
    out = [d.check(sig(i, feed="site_analytics", typ="web_visit", event=f"2026-03-02T{8 + i // 4:02d}:{(i % 4) * 10:02d}:00"), "A1")[0] for i in range(20)]
    assert out.count(None) == 1 and out[0] is None


def ctx_with(**kw):
    return make_ctx([acct("A1", "Alpha Freight")], **kw)


def test_dnc_edge():
    c = ctx_with(dnc={"A1": date(2026, 3, 2)})
    assert is_dnc(c, "A1", date(2026, 3, 2)) and not is_dnc(c, "A1", date(2026, 3, 1))


def test_customer_from_the_close_date_until_churn():
    c = ctx_with(deals={"A1": [deal("D1", date(2025, 6, 1), date(2026, 1, 10), "won")]}, churn={"A1": date(2026, 6, 1)})
    assert not is_customer(c, "A1", date(2026, 1, 9))
    assert is_customer(c, "A1", date(2026, 1, 10))
    assert is_customer(c, "A1", date(2026, 5, 31))
    assert not is_customer(c, "A1", date(2026, 6, 1))        # churn on the day: no longer a customer


def test_a_deal_won_after_the_day_does_not_make_a_customer():
    c = ctx_with(deals={"A1": [deal("D1", date(2026, 1, 1), date(2026, 5, 1), "won")]})
    assert not is_customer(c, "A1", date(2026, 4, 30))


def test_open_deal_edges():
    c = ctx_with(deals={"A1": [deal("D1", date(2026, 3, 2), date(2026, 3, 20), "lost")]})
    assert not has_open_deal(c, "A1", date(2026, 3, 1))     # not created yet
    assert has_open_deal(c, "A1", date(2026, 3, 2))         # created that day
    assert has_open_deal(c, "A1", date(2026, 3, 20))        # closes that day: still open
    assert not has_open_deal(c, "A1", date(2026, 3, 21))


def test_a_deal_still_open_with_a_past_expected_date_is_open():
    c = ctx_with(deals={"A1": [deal("D1", date(2026, 1, 1), date(2026, 2, 1), "open")]})
    assert has_open_deal(c, "A1", date(2026, 8, 1))


def test_too_old_edge(cfg):
    s = Suppressor(ctx_with(), cfg)
    assert s.reason(sig(arrived="2026-03-16T09:00:00", event="2026-03-02T09:00:00"), "A1") is None          # exactly 14 days
    assert s.reason(sig(arrived="2026-03-16T09:00:01", event="2026-03-02T09:00:00"), "A1") == "too_old"


def test_recently_alerted_edge(cfg):
    s = Suppressor(ctx_with(), cfg)
    s.record_alert("A1", date(2026, 3, 2))
    assert s.reason(sig(arrived="2026-03-16T09:00:00", event="2026-03-16T08:00:00"), "A1") == "recently_alerted"   # day 14
    assert s.reason(sig(arrived="2026-03-17T09:00:00", event="2026-03-17T08:00:00"), "A1") is None                 # day 15


def test_first_rule_in_the_order_wins(cfg):
    c = ctx_with(dnc={"A1": date(2026, 1, 1)}, deals={"A1": [deal("D1", date(2026, 2, 1))]})
    s = Suppressor(c, cfg)
    assert s.reason(sig(), "A1") == "do_not_contact"        # also has an open deal


def test_each_rule_has_its_own_code(cfg):
    got = set()
    for kw in [dict(dnc={"A1": date(2026, 1, 1)}), dict(deals={"A1": [deal("D1", date(2025, 1, 1), date(2026, 1, 1), "won")]}),
               dict(deals={"A1": [deal("D1", date(2026, 2, 1))]})]:
        got.add(Suppressor(ctx_with(**kw), cfg).reason(sig(), "A1"))
    assert got == {"do_not_contact", "existing_customer", "open_deal"}


def test_eligible_without_signal_uses_the_same_rules(cfg):
    c = ctx_with(deals={"A1": [deal("D1", date(2026, 2, 1))]})
    s = Suppressor(c, cfg)
    assert not s.eligible_without_signal("A1", date(2026, 3, 1))
    assert not s.eligible_without_signal("A1", date(2020, 1, 1))     # account not created yet
    assert Suppressor(ctx_with(), cfg).eligible_without_signal("A1", date(2026, 3, 1))
