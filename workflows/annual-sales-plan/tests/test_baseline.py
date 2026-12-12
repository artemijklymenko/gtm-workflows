import csv
import datetime as dt

from salesplan import baseline as B

from helpers import DATA


def raw_deals():
    with open(DATA + "/deals.csv") as f:
        return list(csv.DictReader(f))


def test_total_bookings_matches_independent_sum(res):
    tot = sum(int(d["amount_eur"]) for d in raw_deals()
              if d["outcome"] == "won" and d["cohort"] != "legacy_customer" and "2025-12-01" <= d["close_date"] <= "2026-11-30")
    assert res["base"]["total_bookings"] == tot == 4603277


def test_segment_bookings_sum_to_total(res):
    b = res["base"]
    assert abs(sum(r["bookings"] for r in b["segments"].values()) - b["total_bookings"]) < 1e-6


def test_new_business_plus_expansion_is_total(res):
    b = res["base"]
    assert abs(b["new_business_bookings"] + b["expansion_bookings"] - b["total_bookings"]) < 1e-6


def test_legacy_customer_deals_excluded(res, cfg):
    won = B.booked(res["data"], cfg)
    assert all(d["cohort"] != "legacy_customer" for d in won)
    assert any(d["cohort"] == "pre_window" for d in won)


def test_cutoff_is_183_days_before_as_of(res, cfg):
    assert res["base"]["cutoff"] == cfg["as_of"] - dt.timedelta(days=183) == dt.date(2026, 5, 31)


def test_win_rate_uses_matured_closed_new_business_only(res):
    cut = "2026-05-31"
    nb = {"inbound", "outbound_sdr", "partner"}
    cl = [d for d in raw_deals() if d["cohort"] == "in_window" and d["created_date"] <= cut and d["source"] in nb and d["outcome"] != "open"]
    w = sum(1 for d in cl if d["outcome"] == "won")
    assert res["base"]["matured_closed"] == len(cl)
    assert abs(res["base"]["company_win_rate"] - w / len(cl)) < 1e-12


def test_open_deals_do_not_change_win_rate(cfg, res):
    # an open deal added inside the matured window must not change any rate
    d = dict(res["data"])
    extra = dict(res["data"]["deals"][0], deal_id="X1", cohort="in_window", created=dt.date(2026, 1, 5), closed=None, outcome="open",
                 source="inbound", stage="Discovery")
    d["deals"] = res["data"]["deals"] + [extra]
    b2 = B.build(d, cfg)
    assert b2["company_win_rate"] == res["base"]["company_win_rate"]
    assert b2["matured_open_excluded"] == res["base"]["matured_open_excluded"] + 1


def test_late_created_deals_do_not_count_in_rates(cfg, res):
    d = dict(res["data"])
    late = dict(res["data"]["deals"][0], deal_id="X2", cohort="in_window", created=dt.date(2026, 10, 1),
                closed=dt.date(2026, 11, 1), outcome="lost", source="inbound")
    d["deals"] = res["data"]["deals"] + [late]
    assert B.build(d, cfg)["company_win_rate"] == res["base"]["company_win_rate"]


def test_slots_sum_to_number_of_aes(res):
    assert abs(sum(res["base"]["slots"].values()) - 8) < 1e-9


def test_shrink_pulls_toward_prior():
    assert B.shrink(0, 5, 0.2, 15) == 0.15
    assert abs(B.shrink(10, 10, 0.5, 10) - 0.75) < 1e-12
    assert B.shrink(0, 0, 0.3, 15) == 0.3


def test_shrunk_rates_sit_between_raw_and_company(res):
    co = res["base"]["company_win_rate"]
    for r in res["base"]["segments"].values():
        lo, hi = sorted([r["win_rate_raw"], co])
        assert lo - 1e-12 <= r["win_rate"] <= hi + 1e-12


def test_thin_segment_never_credited_above_its_own(res):
    for r in res["base"]["segments"].values():
        if r["thin"]:
            assert r["productivity"] <= r["productivity_raw"] + 1e-9
        else:
            assert r["productivity"] == r["productivity_raw"]


def test_thin_segments_are_the_small_ones(res):
    s = res["base"]["segments"]
    assert s["HC_MM"]["thin"] and s["LOG_ENT"]["thin"] and not s["FS_SMB"]["thin"]


def test_rep_table_has_eight_aes_and_attainment(res):
    reps = res["base"]["reps"]
    assert len(reps) == 8
    r = next(x for x in reps if x["rep_id"] == "R07")
    assert abs(r["attainment"] - r["bookings"] / r["quota"]) < 1e-12


def test_rep_bookings_sum_to_total(res):
    assert abs(sum(r["bookings"] for r in res["base"]["reps"]) - res["base"]["total_bookings"]) < 1e-6


def test_seasonality_index_sums_to_four(res):
    assert abs(sum(res["season"]["index_on"]) - 4) < 1e-9
    assert abs(sum(res["season"]["raw_share"]) - 1) < 1e-9


def test_seasonality_shrunk_toward_flat(res):
    raw = [x * 4 for x in res["season"]["raw_share"]]
    for r, i in zip(raw, res["season"]["index_on"]):
        assert abs(i - 1) <= abs(r - 1) + 1e-12


def test_seasonality_flat_when_switched_off(cfg, res):
    from salesplan.config import with_overrides
    c = with_overrides(cfg, capacity={"seasonality": False})
    assert B.seasonality(res["data"], c)["index"] == [1.0] * 4


def test_seasonality_bootstrap_is_seeded(cfg, res):
    a = B.seasonality(res["data"], cfg)
    b = B.seasonality(res["data"], cfg)
    assert a["ci_low"] == b["ci_low"] and a["ci_high"] == b["ci_high"]


def test_every_seasonal_interval_contains_flat(res):
    for lo, hi in zip(res["season"]["ci_low"], res["season"]["ci_high"]):
        assert lo < 0.25 < hi
