from datetime import date

import pytest

from helpers import acct, make_ctx, sig
from routing.alerts import build_alert_text
from routing.route import Router, digest_delivery_time
from routing.scoring import Scorer, fit_band, fit_points, freshness_multiplier


def test_fit_points(cfg):
    assert fit_points(acct("A", "x", fw=10, tooling="none"), cfg) == 0
    assert fit_points(acct("A", "x", fw=20, tooling="none"), cfg) == 8
    assert fit_points(acct("A", "x", fw=199, tooling="spreadsheets"), cfg) == 14
    assert fit_points(acct("A", "x", fw=200, tooling="competitor_tool"), cfg) == 18
    assert fit_points(acct("A", "x", fw=50, tooling="in_house_tool"), cfg) == 10


def test_fit_bands(cfg):
    assert [fit_band(p, cfg) for p in (0, 5, 6, 13, 14, 18)] == ["low", "low", "mid", "mid", "high", "high"]


@pytest.mark.parametrize("age,mult", [(0.5, 1.0), (1.0, 1.0), (1.01, 0.85), (3, 0.85), (5, 0.6), (7, 0.6), (10, 0.35), (14, 0.35), (14.1, 0.0)])
def test_freshness_bands(cfg, age, mult):
    assert freshness_multiplier(age, cfg) == mult


def scorer(cfg, **kw):
    return Scorer(make_ctx([acct("A1", "Alpha Freight", fw=50, tooling="spreadsheets")]), cfg)


def test_score_by_hand(cfg):
    s = scorer(cfg)
    r = s.score(sig(1, typ="new_hire", feed="hire_tracker", event="2026-03-02T09:00:00", arrived="2026-03-02T12:00:00"), "A1")
    # 40 x 1.0 + fit (8 + 6 = 14) + 0 = 54
    assert r["score"] == 54 and r["alert"] and r["fit"] == 14 and r["stacking"] == 0


def test_threshold_edge(cfg):
    s = scorer(cfg)
    # company_news 20 x 1.0 + 14 = 34, never an alert alone; web_visit 45 x 0.85 = 38.25 + 14 = 52.25
    assert not s.score(sig(1), "A1")["alert"]
    web = sig(2, typ="web_visit", feed="site_analytics", event="2026-03-02T00:00:00", arrived="2026-03-04T00:00:00")
    assert s.score(web, "A1")["score"] == 52.25
    cfg2 = {**cfg, "scoring": {**cfg["scoring"], "alert_threshold": 52.25}}
    assert Scorer(make_ctx([acct("A1", "x", fw=50)]), cfg2).score(web, "A1")["alert"]


def test_stacking_counts_other_types_inside_the_window(cfg):
    s = scorer(cfg)
    s.observe(sig(1, typ="job_advert", feed="job_board_scan", arrived="2026-02-20T10:00:00", event="2026-02-20T09:00:00"), "A1")
    s.observe(sig(2, typ="partner_post", feed="partner_social", arrived="2026-02-25T10:00:00", event="2026-02-25T09:00:00"), "A1")
    s.observe(sig(3, typ="company_news", arrived="2026-01-01T10:00:00", event="2026-01-01T09:00:00"), "A1")   # 60 days back: outside
    cur = sig(4, typ="new_hire", feed="hire_tracker", arrived="2026-03-02T12:00:00", event="2026-03-02T09:00:00")
    r = s.score(cur, "A1")
    assert set(r["stacked"]) == {"job_advert", "partner_post"} and r["stacking"] == 24 and r["score"] == 40 + 14 + 24


def test_stacking_ignores_the_same_type_the_signal_itself_and_is_capped(cfg):
    s = scorer(cfg)
    cur = sig(9, typ="new_hire", feed="hire_tracker")
    s.observe(sig(1, typ="new_hire", feed="hire_tracker", arrived="2026-02-27T10:00:00", event="2026-02-27T09:00:00"), "A1")
    s.observe(cur, "A1")
    assert s.score(cur, "A1")["stacking"] == 0
    for i, t in enumerate(["job_advert", "partner_post", "company_news", "web_visit"], start=2):
        s.observe(sig(i, typ=t, feed={"job_advert": "job_board_scan", "partner_post": "partner_social", "company_news": "news_wire", "web_visit": "site_analytics"}[t],
                      arrived="2026-02-28T10:00:00", event="2026-02-28T09:00:00"), "A1")
    assert s.score(cur, "A1")["stacking"] == 24


def test_a_stale_signal_does_not_stack(cfg):
    s = scorer(cfg)
    s.observe(sig(1, typ="job_advert", feed="job_board_scan", arrived="2026-02-28T10:00:00", event="2026-01-01T09:00:00"), "A1")
    assert s.score(sig(2, typ="new_hire", feed="hire_tracker"), "A1")["stacking"] == 0


# ---- routing

def router(cfg, rep_status=None, accounts=None, cap=None):
    c = {**cfg, "routing": {**cfg["routing"], **({"daily_cap": cap} if cap else {})}}
    return Router(make_ctx(accounts or [acct("A1", "Alpha Freight", owner="R04")], rep_status=rep_status or {}), c)


D = date(2026, 3, 2)


def test_owner_gets_it(cfg):
    r = router(cfg).route("A1", D)
    assert (r["receiver"], r["reason"], r["delivery"]) == ("R04", "", "instant")


def test_owner_on_leave_goes_to_the_least_loaded_covering_ae(cfg):
    rt = router(cfg, {"R04": [("leave", date(2026, 3, 1), date(2026, 3, 10))]})
    rt.instant[("R05", D)] = 2
    r = rt.route("A1", D)
    assert (r["receiver"], r["reason"]) == ("R08", "owner_on_leave")      # R05 is busier than R08


def test_a_tie_goes_to_the_lower_rep_id(cfg):
    rt = router(cfg, {"R04": [("leave", date(2026, 3, 1), date(2026, 3, 10))]})
    assert rt.route("A1", D)["receiver"] == "R05"


def test_owner_left(cfg):
    rt = router(cfg, {"R04": [("left", date(2026, 2, 1), None)]})
    assert rt.route("A1", D)["reason"] == "owner_left"


def test_no_covering_ae_goes_to_the_manager(cfg):
    rt = router(cfg, {"R04": [("left", date(2026, 2, 1), None)], "R05": [("leave", D, D)], "R08": [("left", date(2026, 1, 1), None)]})
    r = rt.route("A1", D)
    assert (r["receiver"], r["reason"]) == ("R02", "owner_left")


def test_nobody_available_is_unrouted_not_dropped(cfg):
    rs = {k: [("left", date(2026, 1, 1), None)] for k in ("R04", "R05", "R08", "R02")}
    r = router(cfg, rs).route("A1", D)
    assert (r["receiver"], r["delivery"], r["reason"]) == ("", "unrouted", "unrouted")


def test_blank_owner_uses_the_segment_pool(cfg):
    rt = router(cfg, accounts=[acct("A1", "Alpha Freight", owner="")])
    r = rt.route("A1", D)
    assert r["reason"] == "no_owner" and r["receiver"] in ("R04", "R05", "R08")


def test_cap_overflow_goes_to_a_digest_and_resets_next_day(cfg):
    rt = router(cfg, cap=3)
    out = [rt.route("A1", D)["delivery"] for _ in range(5)]
    assert out == ["instant"] * 3 + ["digest"] * 2
    assert "cap_overflow" in rt.route("A1", D)["reason"]
    assert rt.route("A1", date(2026, 3, 3))["delivery"] == "instant"


def test_digest_goes_out_the_next_weekday(cfg):
    from datetime import datetime
    assert digest_delivery_time(datetime(2026, 3, 2, 15), 8) == datetime(2026, 3, 3, 8)      # Monday -> Tuesday
    assert digest_delivery_time(datetime(2026, 3, 6, 15), 8) == datetime(2026, 3, 9, 8)      # Friday -> Monday
    assert digest_delivery_time(datetime(2026, 3, 7, 15), 8) == datetime(2026, 3, 9, 8)      # Saturday -> Monday


# ---- alert text

def alert_for(cfg, stacked=None):
    s = Scorer(make_ctx([acct("A1", "Alpha Freight", fw=50)]), cfg)
    sg = sig(5, typ="new_hire", feed="hire_tracker", detail="Head of Operations appointed")
    if stacked:
        s.observe(sig(1, typ="job_advert", feed="job_board_scan", arrived="2026-02-20T10:00:00", event="2026-02-20T09:00:00"), "A1")
    sc = s.score(sg, "A1")
    al = {"alert_id": "A000001", "owner": "R04", "receiver": "R05", "reason": "owner_on_leave", "delivery": "digest", "score": sc, "deliver_at": "2026-03-03 08:00:00"}
    return build_alert_text(al, sg, {"name": "Alpha Freight", "field_workers": 50, "tooling": "spreadsheets", "segment": "LOG_MM"}, cfg, {"R05": "Rep Five"})


def test_alert_text_has_the_four_parts(cfg):
    t = alert_for(cfg)
    for part in ("What happened:", "Why it matters:", "Suggested next step:", "Source: hire_tracker, signal S000005"):
        assert part in t
    assert t.count("Suggested next step:") == 1
    assert "owner_on_leave" in t and "Rep Five" in t and "Score 54" in t
    assert "Also on this account" not in t


def test_alert_text_shows_the_stack(cfg):
    assert "Also on this account in the last 30 days: job_advert (2026-02-20)" in alert_for(cfg, stacked=True)


def test_alert_text_has_no_em_dash(cfg):
    assert "—" not in alert_for(cfg) and "—" not in str(cfg["alert_templates"])
