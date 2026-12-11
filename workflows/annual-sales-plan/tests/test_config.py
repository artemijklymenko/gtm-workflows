import copy
import os

import pytest

from salesplan import config
from salesplan.config import PlanError
from helpers import ROOT


def test_default_config_loads(cfg):
    assert cfg["as_of"].isoformat() == "2026-11-30"
    assert cfg["plan_year"] == 2027


def test_root_found_from_any_depth():
    assert os.path.exists(os.path.join(ROOT, "data", "out", "accounts.csv"))
    deep = os.path.join(os.path.dirname(config.__file__), "..", "tests")
    assert config.find_root(deep) == ROOT


def test_find_root_fails_cleanly(tmp_path):
    with pytest.raises(PlanError):
        config.find_root(str(tmp_path))


def test_missing_config_file(tmp_path):
    with pytest.raises(PlanError, match="not found"):
        config.load(str(tmp_path / "nope.yaml"))


def test_empty_config_file(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("")
    with pytest.raises(PlanError, match="empty"):
        config.load(str(p))


def test_unparseable_yaml(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("a: [1, 2\n")
    with pytest.raises(PlanError):
        config.load(str(p))


def _bad(cfg, **kw):
    c = copy.deepcopy(cfg)
    for path, v in kw.items():
        parts = path.split("__")
        d = c
        for k in parts[:-1]:
            d = d[k]
        d[parts[-1]] = v
    return c


@pytest.mark.parametrize("change,msg", [
    ({"target__segment_share__LOG_MM": 0.5}, "sum to 1"),
    ({"target__segment_share__LOG_MM": -0.1}, "negative"),
    ({"capacity__ramp": [0, 1.5]}, "ramp"),
    ({"capacity__ramp": []}, "ramp"),
    ({"capacity__attrition_annual": 1.2}, "attrition"),
    ({"capacity__seasonality_shrink": 2}, "seasonality_shrink"),
    ({"hiring__earliest_start_month": 13}, "earliest_start_month"),
    ({"territory__tolerance": 0}, "tolerance"),
    ({"territory__move_cap_share": 1.5}, "move_cap_share"),
    ({"quota__band": 0}, "band"),
    ({"quota__over_assignment": -0.1}, "over_assignment"),
    ({"as_of": "not a date"}, "date"),
    ({"plan_year": 2025}, "plan_year"),
    ({"baseline__maturity_days": 0}, "maturity_days"),
])
def test_bad_config_names_the_key(cfg, change, msg):
    with pytest.raises(PlanError, match=msg):
        config.validate(_bad(cfg, **change))


def test_missing_section(cfg):
    c = copy.deepcopy(cfg)
    del c["quota"]
    with pytest.raises(PlanError, match="quota"):
        config.validate(c)


def test_with_overrides_does_not_mutate(cfg):
    c2 = config.with_overrides(cfg, capacity={"attrition_annual": 0.3})
    assert c2["capacity"]["attrition_annual"] == 0.3
    assert cfg["capacity"]["attrition_annual"] == 0.10
