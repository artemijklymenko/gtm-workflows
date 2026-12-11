import pytest

from salesplan import quota as Q
from salesplan.config import with_overrides


def test_quotas_sum_to_stated_figure(res, cfg):
    stated = round(res["target"]["total"] * 1.10)
    assert res["quotas"]["total"] == stated
    assert sum(r["quota"] for r in res["quotas"]["rows"]) == stated


def test_quotas_are_integers(res):
    assert all(isinstance(r["quota"], int) for r in res["quotas"]["rows"])


def test_over_assignment_zero_gives_target(res, cfg):
    c = with_overrides(cfg, quota={"over_assignment": 0.0})
    q = Q.build(res["data"], c, res["territory"], res["hires"], res["target"], res["params"]["ramp"])
    assert sum(r["quota"] for r in q["rows"]) == res["target"]["total"]


def test_clamp_scale_exact_total_no_bands():
    vals, fixed, status = Q.clamp_scale({"a": 1, "b": 3}, {}, 0.5, 400)
    assert vals == {"a": 100, "b": 300} and status == "ok" and fixed == {}


def test_clamp_scale_clamps_and_redistributes():
    vals, fixed, status = Q.clamp_scale({"a": 1, "b": 1, "c": 2}, {"a": 100, "b": 100, "c": 100}, 0.5, 400)
    assert abs(sum(vals.values()) - 400) < 1e-9
    assert vals["c"] == 150 and abs(vals["a"] - 125) < 1e-9 and "c" in fixed
    assert status == "ok"


def test_clamp_scale_floor():
    vals, fixed, _ = Q.clamp_scale({"a": 0.01, "b": 10}, {"a": 100, "b": 100}, 0.5, 200)
    assert vals["a"] >= 50 - 1e-9 and abs(sum(vals.values()) - 200) < 1e-9


def test_clamp_scale_infeasible_total_wins():
    vals, fixed, status = Q.clamp_scale({"a": 1, "b": 1}, {"a": 10, "b": 10}, 0.1, 1000)
    assert status == "band_infeasible" and abs(sum(vals.values()) - 1000) < 1e-9 and fixed == {}


def test_hires_never_clamped_and_noted(res):
    for r in res["quotas"]["rows"]:
        if r["rep_id"].startswith("H"):
            assert r["last_year"] is None and "ramped" in r["note"]


def test_existing_quotas_in_band_or_noted(res, cfg):
    for r in res["quotas"]["rows"]:
        if r["last_year"]:
            inside = abs(r["quota"] / r["last_year"] - 1) <= cfg["quota"]["band"] + 1e-4
            assert inside or r["note"]


def test_clamped_rows_sit_on_the_edge(res, cfg):
    for r in res["quotas"]["rows"]:
        if "clamped" in r["note"]:
            assert abs(abs(r["quota"] / r["last_year"] - 1) - cfg["quota"]["band"]) < 1e-4


def test_productive_share_from_ramp(cfg):
    ramp = cfg["capacity"]["ramp"]
    assert abs(Q.productive_share(ramp, 1) - 8.5 / 12) < 1e-12
    assert Q.productive_share(ramp, 12) == 0.0
    assert Q.productive_share(ramp, 1) > Q.productive_share(ramp, 6)


def test_hire_quota_below_full_book_equivalent(res):
    t = res["territory"]
    for r in res["quotas"]["rows"]:
        if r["rep_id"].startswith("H"):
            assert r["productive_share"] < 1.0
            full = t["after"][r["rep_id"]] / sum(t["after"].values()) * res["quotas"]["total"]
            assert r["raw"] < full


def test_manager_rows_sum_team(res):
    sheet = res["quota_sheet"]
    team = {}
    for r in sheet:
        if r["role"].startswith("Account Executive"):
            team[r["manager_id"]] = team.get(r["manager_id"], 0) + r["quota"]
    for r in sheet:
        if r["role"] == "Sales Manager":
            assert r["quota"] == team[r["rep_id"]]
    assert next(r for r in sheet if r["role"] == "VP Sales")["quota"] == res["quotas"]["total"]


def test_hires_assigned_to_smaller_team(res):
    mg = res["quotas"]["managers"]
    assert set(mg.values()) <= {"R02", "R03"}


def test_assign_managers_balances():
    data = {"aes": {"a": {"manager_id": "M1"}, "b": {"manager_id": "M1"}, "c": {"manager_id": "M2"}}}
    out = Q.assign_managers(data, [{"hire_id": "H01"}, {"hire_id": "H02"}])
    assert out == {"H01": "M2", "H02": "M1"}
