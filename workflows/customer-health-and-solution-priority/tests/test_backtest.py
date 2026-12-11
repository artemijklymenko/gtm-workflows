import pytest
from tests.helpers import TEST_HEALTH_CFG as HCFG
from tests.helpers import row

from health_priority import backtest as bt
from health_priority import health

FLAG = ["amber", "red"]


def res(band, silent=False, score=50.0, share=0.5):
    return {"band": band, "silent_decline": silent, "score": score, "usage_share_raw": share}


def cust(status, event=None, start="2025-03-10", term=12, renewal="2027-03-10"):
    return {"status": status, "churn_or_downgrade_date": event or "", "contract_start_date": start,
            "contract_term_months": str(term), "renewal_date": renewal}


SCORES = {
    "A": {"2026-02-01": res("green"), "2026-03-01": res("amber"), "2026-04-01": res("red")},
    "B": {"2026-04-01": res("red"), "2026-05-01": res("red")},
    "C": {"2026-02-01": res("red"), "2026-03-01": res("green")},
}
CUSTOMERS = {
    "A": cust("churned", "2026-05-16"),
    "B": cust("downgraded", "2026-06-02"),
    "C": cust("active", renewal="2027-03-10"),               # renewed 2026-03-10
    "D": cust("active", start="2026-06-01", renewal="2027-06-01"),  # first term, no renewal yet
    "E": cust("active", start="2024-12-26", term=36, renewal="2027-12-26"),  # not renewed yet
}


def test_add_months_crosses_years():
    assert bt.add_months("2026-02-01", -3) == "2025-11-01"
    assert bt.add_months("2026-11-01", 2) == "2027-01-01"


def test_events_and_renewals_are_picked_correctly():
    assert [e[0] for e in bt.event_customers(CUSTOMERS)] == ["A", "B"]
    assert bt.renewal_points(CUSTOMERS, "2026-11-30") == [("C", "2026-03-01", "renewed")]


def test_hit_rates_by_lead_hand_computed():
    events = bt.event_customers(CUSTOMERS)
    k1 = bt.rates_at_lead(events, SCORES, 1, FLAG)
    assert (k1["n_observed"], k1["red"], k1["flagged"]) == (2, 2, 2)
    k2 = bt.rates_at_lead(events, SCORES, 2, FLAG)
    assert (k2["n_observed"], k2["red"], k2["flagged"]) == (2, 1, 2)
    k3 = bt.rates_at_lead(events, SCORES, 3, FLAG)  # B has no history 3 months before
    assert (k3["n_total"], k3["n_observed"], k3["red"], k3["flagged"]) == (2, 1, 0, 0)
    assert k3["red_rate"] == 0.0


def test_false_alarm_rate_on_renewed_customers():
    renewals = bt.renewal_points(CUSTOMERS, "2026-11-30")
    k1 = bt.rates_at_lead(renewals, SCORES, 1, FLAG)   # Feb: red
    k2 = bt.rates_at_lead(renewals, SCORES, 2, FLAG)   # Jan: no history
    assert k1["red_rate"] == 1.0
    assert k2["n_observed"] == 0 and k2["red_rate"] is None


def test_lead_time_is_the_earliest_red_month():
    events = bt.event_customers(CUSTOMERS)
    out = bt.lead_times(events, SCORES, lookback=6)
    # A: red only at k=1. B: red at k=2 (Apr) and k=1 -> earliest is 2
    assert sorted(out["leads"]) == [1, 2]
    assert out["median_lead"] == 1.5
    assert out["events_with_history"] == 2


def test_second_opinion_flag_does_not_count_as_red_or_amber():
    scores = {"A": {"2026-04-01": res("green", silent=True)}}
    r = bt.rates_at_lead([("A", "2026-05-01", "churned")], scores, 1, FLAG)
    assert r["red"] == 0 and r["flagged"] == 0


def test_auc_hand_computed():
    assert bt.auc([10, 20], [15, 30]) == 0.75
    assert bt.auc([10], [10]) == 0.5
    assert bt.auc([], [1]) is None


COMPS = {"usage_share": {"weight": 0.25}, "usage_trend": {"weight": 0.20}}


def res_u(band, usage, trend=None, too_new=False):
    return {**res(band), "components": {"usage_share": usage, "usage_trend": trend if trend is not None else usage},
            "too_new": too_new}


def test_baseline_matches_alert_volume_on_the_same_rows():
    # one customer, 10 months; the composite is red only in month 1; the usage component rises 10, 20, ... 100
    scores = {"X": {f"2026-{i:02d}-01": res_u("red" if i == 1 else "green", i * 10) for i in range(1, 11)}}
    got = bt.expanding_baseline(scores, "usage", COMPS, FLAG)
    # at every month the baseline has exactly as many reds as the composite so far (one): the lowest usage row
    assert [m for (c, m), b in got.items() if b == "red"] == ["2026-01-01"]
    # with two composite reds so far the baseline allows two: month 2 (20) is among the two lowest
    scores["X"]["2026-02-01"]["band"] = "red"
    got2 = bt.expanding_baseline(scores, "usage", COMPS, FLAG)
    assert got2[("X", "2026-02-01")] == "red" and got2[("X", "2026-03-01")] == "green"


def test_baseline_leaves_out_too_new_rows():
    scores = {"X": {"2026-01-01": res_u("green", 5, too_new=True), "2026-02-01": res_u("red", 20),
                    "2026-03-01": res_u("green", 90)}}
    got = bt.expanding_baseline(scores, "usage", COMPS, FLAG)
    assert ("X", "2026-01-01") not in got and set(got) == {("X", "2026-02-01"), ("X", "2026-03-01")}


def test_baseline_cut_points_use_only_months_up_to_the_scored_month():
    base = {"X": {"2026-01-01": res_u("red", 30), "2026-02-01": res_u("green", 80), "2026-03-01": res_u("green", 70)}}
    later_crash = {**base, "Y": {"2026-04-01": res_u("red", 1), "2026-05-01": res_u("red", 2)}}
    a = bt.expanding_baseline(base, "usage", COMPS, FLAG)
    b = bt.expanding_baseline(later_crash, "usage", COMPS, FLAG)
    assert all(b[key] == a[key] for key in a)          # adding later months does not change earlier bands


def test_usage_plus_trend_score_uses_composite_weights():
    r = res_u("green", 80, trend=20)
    assert bt.method_score(r, "usage_trend", COMPS) == pytest.approx((0.25 * 80 + 0.20 * 20) / 0.45)
    assert bt.method_score(r, "usage", COMPS) == 80


def test_bootstrap_interval_is_reproducible_and_contains_the_point_estimate():
    pos = {m: {"a": [10, 12], "b": [20]} for m in bt.METHODS}
    neg = {m: {"c": [30, 40], "d": [15, 50], "e": [60]} for m in bt.METHODS}
    one = bt.bootstrap_auc(pos, neg, 200, seed=1)
    two = bt.bootstrap_auc(pos, neg, 200, seed=1)
    assert one == two
    point, lo, hi = one["composite"]
    assert lo <= point <= hi and one["diff"][0] == 0


def test_cut_point_sensitivity_recomputes_bands_from_scores():
    scores = {"A": {"2026-04-01": res("green", score=58.0), "2026-05-01": res("green", score=30.0)}}
    events = [("A", "2026-05-01", "churned")]
    out = bt.cut_point_sensitivity(scores, events, [], [(70, 55), (60, 40)], [1])
    assert out[0]["events"][1] == (0, 1)      # 58 is amber under 70 / 55
    assert out[1]["events"][1] == (0, 1)      # and amber under 60 / 40 too
    out2 = bt.cut_point_sensitivity(scores, events, [], [(80, 60)], [1])
    assert out2[0]["events"][1] == (1, 1)     # red under 80 / 60


def test_no_lookahead_band_before_event_ignores_what_came_after():
    healthy = [row(i, active=85, tickets=1, touch=f"2026-{i:02d}-01") for i in range(1, 4)]
    crash = [row(i, active=10, tickets=30, late=60, touch="2025-01-01", trend=-40) for i in range(4, 7)]
    full = health.score_customer_month(healthy + crash, "2026-03-01", 1000, HCFG)
    cut = health.score_customer_month(healthy, "2026-03-01", 1000, HCFG)
    assert full == cut
    assert full["band"] == "green"
    scores = health.score_all({"C1": healthy + crash}, {"C1": 1000}, HCFG)
    # event in June: three months before is March, and that month is still green
    assert scores["C1"]["2026-03-01"]["band"] == "green"
    assert scores["C1"]["2026-05-01"]["band"] == "red"
