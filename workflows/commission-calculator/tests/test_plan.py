from datetime import date
from decimal import Decimal

import pytest
from commcalc.common import (
    BUILD,
    InputError,
    add_months,
    cents,
    load_yaml,
    month_of,
    next_month,
    parse_date,
    quarter_of,
    read_csv,
    repo_root,
)
from commcalc.plan import Plan, load_plan


def test_rounding_is_half_up_to_the_cent():
    assert cents(Decimal("0.005")) == Decimal("0.01")
    assert cents(Decimal("0.004")) == Decimal("0.00")
    assert cents(Decimal("-0.005")) == Decimal("-0.01")
    assert cents(Decimal("2.675")) == Decimal("2.68")


def test_quarter_and_month_helpers():
    assert quarter_of(date(2026, 3, 31)) == "2026Q1"
    assert quarter_of(date(2026, 4, 1)) == "2026Q2"
    assert month_of(date(2026, 3, 31)) == "2026-03"
    assert next_month("2026-12") == "2027-01"
    assert add_months(date(2026, 3, 31), 6) == date(2026, 9, 30)
    assert add_months(date(2026, 8, 31), 6) == date(2027, 2, 28)


def test_repo_root_is_found_from_any_depth():
    root = repo_root()
    assert (root / "data" / "out" / "accounts.csv").exists()
    assert repo_root(BUILD / "tests") == root


def test_plan_has_the_mid_year_change():
    plan = load_plan(BUILD)
    assert plan.at(date(2026, 6, 30))["id"] == "v1"
    assert plan.at(date(2026, 7, 1))["id"] == "v2"
    assert plan.at(date(2024, 1, 1)) is None
    assert plan.at(date(2026, 6, 30))["ae"]["base_rate"] == Decimal("0.07")
    assert plan.at(date(2026, 7, 1))["ae"]["base_rate"] == Decimal("0.08")


def test_plan_values_are_exact_decimals():
    plan = load_plan(BUILD)
    v = plan.at(date(2026, 1, 1))
    assert isinstance(v["ae"]["base_rate"], Decimal)
    assert isinstance(v["ae"]["ramp_months"], int)
    assert plan.quarter_weights == [Decimal("0.25")] * 4


def test_plan_rejects_bad_weights_and_empty_versions():
    with pytest.raises(InputError):
        Plan({"quarter_weights": ["0.5"], "versions": [{"id": "a", "effective_from": date(2025, 1, 1)}]})
    with pytest.raises(InputError):
        Plan({"quarter_weights": ["0.25"] * 4, "versions": []})
    with pytest.raises(InputError):
        Plan({"quarter_weights": ["0.25"] * 4, "versions": [{"id": "a", "effective_from": date(2025, 1, 1)}, {"id": "a", "effective_from": date(2026, 1, 1)}]})


def test_missing_and_empty_files_give_messages(tmp_path):
    with pytest.raises(InputError, match="Missing file"):
        read_csv(tmp_path / "nope.csv")
    (tmp_path / "empty.csv").write_text("")
    with pytest.raises(InputError, match="empty"):
        read_csv(tmp_path / "empty.csv")
    (tmp_path / "head.csv").write_text("a,b\n")
    with pytest.raises(InputError, match="no rows"):
        read_csv(tmp_path / "head.csv")
    (tmp_path / "cols.csv").write_text("a,b\n1,2\n")
    with pytest.raises(InputError, match="missing column"):
        read_csv(tmp_path / "cols.csv", required=["c"])
    assert read_csv(tmp_path / "nope.csv", optional=True) is None


def test_bad_yaml_gives_a_message(tmp_path):
    (tmp_path / "x.yaml").write_text("a: [1, 2")
    with pytest.raises(InputError):
        load_yaml(tmp_path / "x.yaml")
    (tmp_path / "y.yaml").write_text("")
    with pytest.raises(InputError):
        load_yaml(tmp_path / "y.yaml")


def test_parse_date_is_strict():
    assert parse_date("2026-02-28") == date(2026, 2, 28)
    for bad in ("2026-02-30", "28/02/2026", "", "2026-2-3"):
        with pytest.raises(ValueError):
            parse_date(bad)
