import pytest
from tests.helpers import TEST_HEALTH_CFG as CFG
from tests.helpers import month, row

from health_priority import health


def test_scale_midpoint_and_caps():
    assert health.scale(0.575, 0.35, 0.80) == pytest.approx(50.0)
    assert health.scale(0.10, 0.35, 0.80) == 0.0
    assert health.scale(0.95, 0.35, 0.80) == 100.0


def test_scale_works_when_bad_is_above_good():
    assert health.scale(10, 20, 0) == pytest.approx(50.0)


def test_usage_share_component():
    assert health.usage_share_component([row(1, active=575, seats=1000)], CFG) == pytest.approx(50.0)


def test_usage_trend_uses_last_three_months_average():
    hist = [row(1, trend=-50), row(2, trend=10), row(3, trend=-3), row(4, trend=5)]
    # last three: 10, -3, 5 -> mean 4 -> (4+15)/20*100 = 95
    assert health.usage_trend_component(hist, CFG) == pytest.approx(95.0)


def test_usage_trend_caps_outliers():
    hist = [row(1, trend=40), row(2, trend=0), row(3, trend=-30)]
    # capped 15, 0, -15 -> mean 0 -> 15/20*100 = 75 (uncapped mean 3.3 would give 91.7)
    assert health.usage_trend_component(hist, CFG) == pytest.approx(75.0)


def test_tickets_against_own_baseline():
    hist = [row(i, tickets=t) for i, t in enumerate([2, 2, 2, 2, 4, 4], start=1)]
    # recent avg 4, earlier avg 2 -> ratio 5/3 -> (1.6667-2.5)/(1-2.5) = 0.5556
    assert health.ticket_ratio(hist, CFG) == pytest.approx(5 / 3)
    assert health.tickets_component(hist, CFG) == pytest.approx(55.5556, abs=1e-3)


def test_tickets_big_customer_with_steady_tickets_is_fine():
    hist = [row(i, tickets=40) for i in range(1, 7)]
    assert health.ticket_ratio(hist, CFG) == pytest.approx(1.0)
    assert health.tickets_component(hist, CFG) == 100.0


def test_tickets_missing_without_enough_baseline():
    hist = [row(i, tickets=5) for i in range(1, 5)]  # only 2 earlier months
    assert health.tickets_component(hist, CFG) is None


def test_invoice_component():
    assert health.invoice_component([row(1, late=10)], CFG) == pytest.approx(50.0)
    assert health.invoice_component([row(1, late=0)], CFG) == 100.0


def test_exec_contact_component():
    # June ends 30 June. 105 days before is 17 March.
    assert health.exec_days(row(6, touch="2026-03-17")) == 105
    assert health.exec_component([row(6, touch="2026-03-17")], CFG) == pytest.approx(50.0)
    assert health.exec_component([row(6, touch="2026-05-31")], CFG) == 100.0
    assert health.exec_component([row(6, touch="2026-01-01")], CFG) == 0.0


def test_survey_uses_latest_answer():
    hist = [row(1, survey=9), row(2), row(3, survey=6.5), row(4)]
    assert health.survey_component(hist, CFG) == pytest.approx(50.0)


def test_survey_too_old_counts_as_missing():
    hist = [row(1, survey=9)] + [row(i) for i in range(2, 9)]  # month 8 is 7 months after month 1
    assert health.latest_survey(hist, CFG) is None
    assert health.survey_component(hist, CFG) is None


def test_survey_never_answered_is_missing():
    assert health.survey_component([row(1), row(2)], CFG) is None


def test_combine_all_components():
    comps = {"usage_share": 100, "usage_trend": 50, "tickets": 0,
             "invoice_late": 100, "exec_contact": 50, "survey": 80}
    score, conf = health.combine(comps, CFG)
    # 25 + 10 + 0 + 10 + 7.5 + 12 = 64.5
    assert score == pytest.approx(64.5)
    assert conf == pytest.approx(1.0)


def test_combine_missing_survey_rescales_weights():
    comps = {"usage_share": 100, "usage_trend": 50, "tickets": 0,
             "invoice_late": 100, "exec_contact": 50, "survey": None}
    score, conf = health.combine(comps, CFG)
    assert score == pytest.approx(52.5 / 0.85)
    assert conf == pytest.approx(0.85)


def test_missing_survey_is_neither_healthy_nor_unhealthy():
    base = {"usage_share": 100, "usage_trend": 50, "tickets": 0,
            "invoice_late": 100, "exec_contact": 50}
    low, _ = health.combine({**base, "survey": 0}, CFG)
    high, _ = health.combine({**base, "survey": 100}, CFG)
    missing, _ = health.combine({**base, "survey": None}, CFG)
    assert low < missing < high
    # missing equals the weighted mean of what is known, not a pulled-up or pulled-down value
    assert missing == pytest.approx(52.5 / 0.85)


@pytest.mark.parametrize("score,band", [(100, "green"), (70, "green"), (69.99, "amber"),
                                        (55, "amber"), (54.99, "red"), (0, "red")])
def test_bands(score, band):
    assert health.band_for(score, CFG) == band


def _shares(*pairs):
    """Rows from (count, active) pairs with 100 seats."""
    rows, n = [], 1
    for count, active in pairs:
        for _ in range(count):
            rows.append(row(n, active=active))
            n += 1
    return rows


def test_silent_decline_flags_large_customer_with_slow_slide():
    hist = _shares((5, 80), (3, 60))  # earlier 0.80, recent 0.60 -> drop 25%
    flag, drop = health.silent_decline(hist, True, CFG)
    assert flag is True
    assert drop == pytest.approx(0.25)


def test_silent_decline_ignores_small_customer():
    assert health.silent_decline(_shares((5, 80), (3, 60)), False, CFG)[0] is False


def test_silent_decline_needs_history():
    assert health.silent_decline(_shares((3, 80), (2, 60)), True, CFG)[0] is False


def test_silent_decline_small_drop_not_flagged():
    flag, drop = health.silent_decline(_shares((5, 80), (3, 72)), True, CFG)  # drop 10%
    assert flag is False and drop == pytest.approx(0.10)


def test_quiet_decline_customer_stays_green_but_is_flagged():
    """The hard case: sliding usage, no tickets, no late invoices, decent survey."""
    rows = [row(i, active=a, seats=100, trend=-1.0, tickets=1, late=0,
                touch=f"2026-{i:02d}-01", survey=8 if i in (2, 5) else None)
            for i, a in enumerate([85, 85, 84, 84, 83, 78, 74, 70], start=1)]
    res = health.score_customer_month(rows, month(8), 150000, CFG)
    assert res["band"] == "green"
    assert res["silent_decline"] is True
    assert health.SECOND_OPINION in res["reasons"]


def test_score_customer_month_returns_none_without_that_month():
    assert health.score_customer_month([row(1)], month(2), 1000, CFG) is None


def test_no_lookahead_future_rows_do_not_change_score():
    past = [row(i, active=70, tickets=2, survey=7 if i == 2 else None) for i in range(1, 7)]
    future = [row(i, active=5, tickets=50, late=60, touch="2025-01-01", trend=-40, survey=0)
              for i in range(7, 13)]
    a = health.score_customer_month(past, month(6), 100000, CFG)
    b = health.score_customer_month(past + future, month(6), 100000, CFG)
    assert a == b


def test_reasons_name_the_costliest_components():
    rows = [row(1, active=40, trend=-20, late=0, touch="2026-01-01")]
    res = health.score_customer_month(rows, month(1), 1000, CFG)
    # exec contact is 0 days from... Jan 31 minus Jan 1 = 30 days -> 100; usage share 0.4 -> 11, trend -> 0
    assert res["reasons"][0] in ("Falling usage", "Low usage share")
    assert "Late invoices" not in res["reasons"]


def test_onboarding_leaves_out_usage_components():
    rows = [row(1, active=20), row(2, active=30)]  # ramping up, share 0.2 and 0.3
    res = health.score_customer_month(rows, month(2), 1000, CFG, start_month=month(1))
    assert res["onboarding"] is True
    assert res["components"]["usage_share"] is None and res["components"]["usage_trend"] is None
    assert res["confidence"] == pytest.approx(0.25)  # only invoice (0.10) and exec (0.15) remain
    # same rows without the rule: the low usage drags the customer to red
    plain = health.score_customer_month(rows, month(2), 1000, CFG)
    assert plain["band"] == "red" and res["score"] > plain["score"]


def test_onboarding_ends_after_configured_months():
    rows = [row(i, active=60) for i in range(1, 6)]
    res = health.score_customer_month(rows, month(4), 1000, CFG, start_month=month(1))  # 3 months after start
    assert res["onboarding"] is False
    assert res["components"]["usage_share"] is not None


def test_silent_decline_reference_ignores_onboarding_ramp():
    # ramp 30, 50, 70 then settled 80 x3, then 62 x3: drop vs settled level is 22.5%.
    shares = [30, 50, 70, 80, 80, 80, 62, 62, 62]
    rows = [row(i, active=a) for i, a in enumerate(shares, start=1)]
    with_rule = health.score_customer_month(rows, month(9), 150000, CFG, start_month=month(1))
    assert with_rule["silent_decline"] is True
    assert with_rule["usage_drop"] == pytest.approx((0.80 - 0.62) / 0.80)
    # not enough settled months (3 recent + 3 earlier = 6 needed) -> no flag
    short = health.score_customer_month(rows[:8], month(8), 150000, CFG, start_month=month(1))
    assert short["silent_decline"] is False


def test_two_component_onboarding_customer_gets_no_band():
    res = health.score_customer_month([row(1, active=20)], month(1), 1000, CFG, start_month=month(1))
    assert [k for k, v in res["components"].items() if v is not None] == ["invoice_late", "exec_contact"]
    assert res["too_new"] is True and res["band"] == "too_new"


def test_one_late_invoice_cannot_turn_an_onboarding_customer_red():
    # 20 days late scores 0 on invoices; exec contact 100 days ago scores 53. On two components that is a red score.
    rows = [row(1, active=30, late=20, touch="2025-10-23")]
    res = health.score_customer_month(rows, month(1), 400000, CFG, start_month=month(1))
    assert health.band_for(res["score"], CFG) == "red"      # the number alone would say red
    assert res["band"] == "too_new" and res["band"] != "red"


def test_low_weight_available_means_too_new_even_after_onboarding():
    # Month 4 of a contract, past onboarding, but with no ticket baseline and no survey: 0.70 of the weight.
    rows = [row(i, active=70) for i in range(1, 5)]
    res = health.score_customer_month(rows, month(4), 1000, CFG, start_month=month(1))
    assert res["onboarding"] is False and res["confidence"] == pytest.approx(0.70)  # no survey, and tickets need 5 months
    strict = dict(CFG, too_new={"min_weight_available": 0.9})
    res2 = health.score_customer_month(rows, month(4), 1000, strict, start_month=month(1))
    assert res2["too_new"] is True and res2["band"] == "too_new"
    assert res["band"] in ("green", "amber", "red")


def test_settled_customer_still_gets_a_band():
    rows = [row(i, active=70, tickets=2, survey=8) for i in range(1, 8)]
    res = health.score_customer_month(rows, month(7), 1000, CFG, start_month=month(1))
    assert res["too_new"] is False and res["band"] in ("green", "amber", "red")


def test_large_account_threshold_is_the_top_quarter():
    arrs = [10, 20, 30, 40, 50, 60, 70, 80]
    t = health.large_account_threshold(arrs, 0.25)
    assert t == 70 and sum(a >= t for a in arrs) == 2          # top quarter of 8 customers is 2
    assert health.large_account_threshold([], 0.25) == float("inf")
    assert health.large_account_threshold([5], 0.25) == 5


def test_second_opinion_applies_only_to_the_top_quarter_each_month():
    slide = [85, 85, 84, 84, 83, 78, 74, 70]
    inputs = {c: [row(i, active=a, cid=c, tickets=1, touch=f"2026-{i:02d}-01") for i, a in enumerate(slide, start=1)]
              for c in ("A", "B", "C", "D")}
    arr = {"A": 10000, "B": 20000, "C": 30000, "D": 400000}
    scores = health.score_all(inputs, arr, CFG)
    flagged = {c for c, ms in scores.items() if ms[month(8)]["silent_decline"]}
    assert flagged == {"D"}                                     # same slide, only the largest account is checked
    inputs2 = dict(inputs)
    arr2 = dict(arr, A=900000)                                  # a new largest account: the threshold moves with the data
    flagged2 = {c for c, ms in health.score_all(inputs2, arr2, CFG).items() if ms[month(8)]["silent_decline"]}
    assert flagged2 == {"A"}


def test_history_function_filters_out_future_rows():
    rows = [row(i, active=50 + i) for i in range(1, 7)]
    assert [r["month"] for r in health.history_up_to(rows, month(3))] == [month(1), month(2), month(3)]
    assert health.history_up_to(rows, "2025-12-01") == []
    shuffled = [rows[4], rows[0], rows[5], rows[2], rows[1], rows[3]]
    assert [r["month"] for r in health.history_up_to(shuffled, month(4))] == [month(i) for i in range(1, 5)]   # sorted too
    assert all(r["month"] <= month(4) for r in health.history_up_to(rows, month(4)))
