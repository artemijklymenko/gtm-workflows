"""Tiny fixtures and a fixed test config. Unit tests use this config, not config.yaml,
so hand-computed expected values do not move when the real weights are tuned."""

TEST_HEALTH_CFG = {
    "components": {
        "usage_share": {"weight": 0.25, "bad": 0.35, "good": 0.80},
        "usage_trend": {"weight": 0.20, "bad": -15.0, "good": 5.0},
        "tickets": {"weight": 0.15, "bad": 2.5, "good": 1.0},
        "invoice_late": {"weight": 0.10, "bad": 20.0, "good": 0.0},
        "exec_contact": {"weight": 0.15, "bad": 180, "good": 30},
        "survey": {"weight": 0.15, "bad": 4.0, "good": 9.0},
    },
    "trend_cap_pct": 15.0,
    "trend_months": 3,
    "tickets_recent_months": 2,
    "tickets_min_baseline_months": 3,
    "onboarding_months": 3,
    "survey_max_age_months": 6,
    "too_new": {"min_weight_available": 0.5},
    "bands": {"green_min": 70, "amber_min": 55},
    "silent_decline": {"min_arr_eur": 50000, "min_history_months": 6,
                       "recent_months": 3, "min_relative_drop": 0.12},
}


def month(n):
    """Month n (1 = 2026-01-01) as a string."""
    return f"2026-{n:02d}-01"


def row(n, active=80, seats=100, trend=0.0, tickets=0, late=0.0, touch="2026-01-01",
        survey=None, cid="C1"):
    """One monthly input row for month n of 2026."""
    return {"customer_id": cid, "month": month(n), "seats_purchased": float(seats),
            "active_seats": float(active), "weekly_usage_trend_pct": float(trend),
            "tickets_opened": float(tickets), "invoice_days_late_90d": float(late),
            "last_exec_touch_date": touch, "survey_score": survey}
