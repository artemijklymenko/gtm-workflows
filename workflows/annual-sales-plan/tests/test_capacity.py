import math

from salesplan import capacity as C
from salesplan.config import with_overrides


def indep_capacity(res, cfg, seg, attr, flat, prod_mult=1.0):
    """Second implementation: loops over reps and months directly."""
    base, data = res["base"], res["data"]
    idx = [1.0] * 4 if flat else res["season"]["index_on"]
    total = 0.0
    for m in range(1, 13):
        w = idx[(m - 1) // 3] / 12
        fte = 0.0
        for ae in data["aes"].values():
            if seg in ae["segments"]:
                fte += 1.0 / len(ae["segments"])
        total += base["segments"][seg]["productivity"] * prod_mult * w * fte * (1 - attr) ** ((m - 0.5) / 12)
    return total


def test_ramp_values():
    r = [0, 0, .25, .5, .75, 1]
    assert [C.ramp_at(r, k) for k in (-1, 0, 1, 2, 3, 4, 5, 6, 40)] == [0, 0, 0, .25, .5, .75, 1, 1, 1]


def test_hire_contributes_nothing_first_two_months(cfg):
    hm = C.hire_months(3, cfg["capacity"]["ramp"], 0.0)
    assert hm[:4] == [0.0, 0.0, 0.0, 0.0] and hm[4:8] == [0.25, 0.5, 0.75, 1.0]


def test_june_hire_below_january_hire(res):
    for s in res["base"]["seg_order"]:
        jan = C.hire_contribution(res["base"], res["season"], s, 1, res["params"])
        jun = C.hire_contribution(res["base"], res["season"], s, 6, res["params"])
        assert jun < jan
    assert dict(res["curve"])[6] < 0.5 * dict(res["curve"])[1]


def test_contribution_never_rises_with_later_start(res):
    vals = [C.hire_contribution(res["base"], res["season"], "LOG_ENT", m, res["params"]) for m in range(1, 13)]
    assert all(a >= b for a, b in zip(vals, vals[1:]))
    assert vals[-1] == 0.0 or vals[-1] < 0.05 * vals[0]


def test_survival_decays():
    assert C.survival(0.0, 5) == 1.0
    assert C.survival(0.1, 11) < C.survival(0.1, 0) < 1.0


def test_no_attrition_flat_no_hires_equals_productivity_times_slots(res, cfg):
    p = C.params(cfg, attrition=0.0, seasonal=False)
    cap = C.capacity(res["base"], res["season"], res["existing"], [], p)
    for s in res["base"]["seg_order"]:
        row = res["base"]["segments"][s]
        assert abs(C.annual(cap[s]) - row["productivity"] * row["slots"]) < 1e-6


def test_capacity_matches_independent_implementation(res, cfg):
    cap = C.capacity(res["base"], res["season"], res["existing"], [], res["params"])
    for s in res["base"]["seg_order"]:
        assert abs(C.annual(cap[s]) - indep_capacity(res, cfg, s, 0.10, False)) < 1e-6


def test_independent_implementation_with_other_inputs(res, cfg):
    p = C.params(cfg, attrition=0.2, seasonal=False, prod_mult=0.9)
    cap = C.capacity(res["base"], res["season"], res["existing"], [], p)
    for s in res["base"]["seg_order"]:
        assert abs(C.annual(cap[s]) - indep_capacity(res, cfg, s, 0.2, True, 0.9)) < 1e-6


def test_monthly_sums_to_annual(res):
    for s in res["base"]["seg_order"]:
        rows = [r for r in res["monthly"] if r[0] == s]
        assert len(rows) == 12
        ev = next(r for r in res["eval"]["segments"] if r["segment"] == s)
        assert abs(sum(r[3] + r[4] for r in rows) - ev["capacity"]) < 1e-6


def test_month_weights_sum_to_one(res):
    assert abs(sum(C.month_weights(res["season"]["index_on"])) - 1) < 1e-12


def test_targets_sum_and_largest_remainder(res, cfg):
    t = res["target"]
    assert sum(t["segment"].values()) == t["total"]
    assert t["total"] == round(res["base"]["total_bookings"] * 1.25)
    assert C.largest_remainder([1.5, 1.5, 1.5], 5) == [2, 2, 1]
    assert sum(C.largest_remainder([33.33, 33.33, 33.34], 100)) == 100


def test_attrition_lowers_capacity(res, cfg):
    hi = C.evaluate(res["base"], res["season"], res["existing"], res["hires"], res["target"], C.params(cfg, attrition=0.3))
    assert hi["capacity"] < res["eval"]["capacity"]


def test_hires_raise_capacity(res):
    assert res["eval"]["capacity"] > res["eval_no_hires"]["capacity"]


def test_hires_have_segment_and_start_not_before_earliest(res, cfg):
    assert res["hires"]
    for h in res["hires"]:
        assert h["segment"] in res["base"]["seg_order"]
        assert h["planned_start"] >= cfg["hiring"]["earliest_start_month"]
        assert h["latest_start"] >= h["planned_start"]


def test_hires_close_gap_within_tolerance(res, cfg):
    for r in res["hire_summary"]:
        if r["hires"] and r["hires"] == r["gap_hires"]:
            ev = next(e for e in res["eval"]["segments"] if e["segment"] == r["segment"])
            assert ev["shortfall"] <= cfg["hiring"]["rounding_tolerance"] * r["contribution_per_hire"] + 1e-6


def test_latest_start_still_closes_gap(res, cfg):
    for r in res["hire_summary"]:
        if r["hires"] and r["latest_start"]:
            c = C.hire_contribution(res["base"], res["season"], r["segment"], r["latest_start"], res["params"])
            assert r["hires"] * c >= r["gap"] - cfg["hiring"]["rounding_tolerance"] * r["contribution_per_hire"] - 1e-6
            if r["latest_start"] < 12:
                c2 = C.hire_contribution(res["base"], res["season"], r["segment"], r["latest_start"] + 1, res["params"])
                assert r["hires"] * c2 < r["gap"] - cfg["hiring"]["rounding_tolerance"] * r["contribution_per_hire"] + 1e-6


def test_no_hire_below_contribution_floor(res, cfg):
    for r in res["hire_summary"]:
        if r["contribution_per_hire"] < cfg["hiring"]["min_hire_contribution"] and r["gap"] > 0:
            assert r["hires"] == 0 and "no hire" in r["note"]


def test_territory_limit_caps_hires(res):
    for r in res["hire_summary"]:
        assert r["hires"] <= res["support"][r["segment"]]
    assert any("territory limit" in r["note"] for r in res["hire_summary"])


def test_no_gap_no_hire(res, cfg):
    c = with_overrides(cfg, target={"growth_rate": -0.5})
    t = C.targets(c, res["base"])
    h, _ = C.plan_hires(c, res["base"], res["season"], res["existing"], t, res["params"], None)
    assert h == []


def test_higher_growth_never_fewer_hires(res, cfg):
    counts = []
    for g in (0.0, 0.25, 0.6):
        c = with_overrides(cfg, target={"growth_rate": g})
        t = C.targets(c, res["base"])
        h, _ = C.plan_hires(c, res["base"], res["season"], res["existing"], t, res["params"], None)
        counts.append(len(h))
    assert counts == sorted(counts)


def test_tenured_reps_are_fully_ramped(res):
    for e in res["existing"].values():
        assert e["ramp"] == [1.0] * 12


def test_rep_who_started_in_plan_year_ramps(cfg, res):
    import datetime as dt
    data = {"aes": {"R99": {"rep_id": "R99", "segments": ["LOG_MM"], "start_date": dt.date(2027, 2, 1)}}}
    e = C.existing_slots(data, cfg)["R99"]["ramp"]
    assert e[0] == 0 and e[1] == 0 and e[2] == 0 and e[3] == 0.25 and e[-1] == 1.0
