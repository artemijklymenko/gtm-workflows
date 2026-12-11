from salesplan import scenarios as S
from salesplan.config import with_overrides


def test_three_named_scenarios(res):
    names = [r["scenario"] for r in res["scenarios"]]
    assert names == ["Base", "Hiring slips one quarter", "Win rate down two points"]


def test_base_scenario_matches_plan(res):
    b = res["scenarios"][0]
    assert abs(b["capacity"] - res["eval"]["capacity"]) < 1e-6
    assert abs(b["shortfall"] - res["eval"]["shortfall"]) < 1e-6
    assert b["shortfall_vs_base"] == 0


def test_slipping_hires_never_improves(res):
    assert res["scenarios"][1]["capacity"] <= res["scenarios"][0]["capacity"]
    assert res["scenarios"][1]["shortfall"] >= res["scenarios"][0]["shortfall"]


def test_win_rate_drop_lowers_capacity(res):
    assert res["scenarios"][2]["capacity"] < res["scenarios"][0]["capacity"]


def test_win_rate_drop_touches_only_new_business_share(res):
    from salesplan import capacity as C
    row = res["base"]["segments"]["FS_SMB"]
    f = C.win_factor(row, -0.02)
    assert abs(f - (1 - row["nb_share"] * 0.02 / row["win_rate"])) < 1e-12
    assert C.win_factor(row, 0) == 1.0
    assert C.win_factor(dict(row, win_rate=0.0), -0.02) == 1.0


def test_sensitivity_sorted_by_swing(res):
    sw = [s["swing"] for s in res["sensitivity"]]
    assert sw == sorted(sw, reverse=True)
    assert len(sw) >= 8


def test_sensitivity_swing_is_gap_between_cases(res):
    for s in res["sensitivity"]:
        assert abs(s["swing"] - abs(s["shortfall_high"] - s["shortfall_low"])) < 1e-6


def test_growth_sensitivity_direction(res):
    g = next(s for s in res["sensitivity"] if s["assumption"] == "Growth on baseline")
    assert g["shortfall_low"] < g["shortfall_base"] < g["shortfall_high"]


def test_attrition_sensitivity_direction(res):
    g = next(s for s in res["sensitivity"] if s["assumption"] == "Annual attrition")
    assert g["shortfall_low"] < g["shortfall_base"] < g["shortfall_high"]


def test_largest_and_smallest_named(res):
    assert res["sensitivity"][0]["assumption"] == "New-business win rate"
    assert res["sensitivity"][-1]["assumption"] == "Seasonality by quarter"


def test_refinements_name_the_smaller_one(res):
    rows = res["refinements"]
    least = min(rows, key=lambda r: r["eur_changed"])["refinement"]
    assert res["least_refinement"] == least == "Seasonality by quarter"


def test_expansion_refinement_changes_quotas_and_moves(res):
    r = res["refinements"][1]
    assert r["eur_changed"] > 0 and r["accounts_or_hires_changed"] > 0


def test_shares_rescale_helper(cfg):
    sh = S._shares(cfg, "LOG_ENT", 0.45)
    assert abs(sum(sh.values()) - 1) < 1e-12 and sh["LOG_ENT"] == 0.45


def test_seasonality_off_leaves_annual_existing_capacity_close(res, cfg):
    from salesplan import capacity as C
    a = C.evaluate(res["base"], res["season"], res["existing"], [], res["target"], res["params"])
    b = C.evaluate(res["base"], res["season"], res["existing"], [], res["target"], dict(res["params"], seasonal=False))
    assert abs(a["capacity"] - b["capacity"]) / a["capacity"] < 0.02


def test_support_floor_table_is_monotonic_and_matches_the_plan(res, cfg):
    rows = res["support_floors"]
    hires = [r["hires"] for r in sorted(rows, key=lambda r: r["floor"])]
    assert hires == sorted(hires, reverse=True)
    used = next(r for r in rows if abs(r["floor"] - cfg["territory"]["support_floor"]) < 1e-9)
    assert used["hires"] == len(res["hires"])
    assert abs(used["shortfall"] - res["eval"]["shortfall"]) < 1e-6


def test_no_floor_row_equals_the_gap_alone(res):
    none = next(r for r in res["support_floors"] if r["floor"] == 0)
    gap = sum(r["gap_hires"] for r in res["hire_summary"])
    assert none["hires"] == gap


def test_capacity_swing_is_not_hidden_by_segment_surplus(res):
    blend = next(s for s in res["sensitivity"] if s["assumption"] == "Thin-segment blend")
    assert blend["capacity_swing"] > 2 * blend["swing"]
    for s in res["sensitivity"]:
        assert s["capacity_swing"] >= 0
