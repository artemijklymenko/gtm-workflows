"""Load and validate config.yaml."""
import copy
import datetime as dt
import os

import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PATH = os.path.join(HERE, "config.yaml")


class PlanError(Exception):
    """A problem the user can fix. Printed as one sentence, never a traceback."""


def find_root(start=None):
    """Walk up from this file until a folder holding data/out/accounts.csv is found."""
    cur = os.path.abspath(start or HERE)
    while True:
        if os.path.exists(os.path.join(cur, "data", "out", "accounts.csv")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            raise PlanError("Could not find the repository root (a folder holding data/out/accounts.csv).")
        cur = parent


def _date(cfg, key):
    v = cfg.get(key)
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v))
    except ValueError:
        raise PlanError("config.yaml: %s must be a date written YYYY-MM-DD, got %r." % (key, v))


def _need(cond, msg):
    if not cond:
        raise PlanError("config.yaml: " + msg)


def validate(cfg):
    """Check ranges. Returns cfg with dates parsed."""
    for k in ("seed", "as_of", "window_start", "plan_year", "baseline", "target", "capacity", "hiring",
              "territory", "quota", "scenarios", "sensitivity"):
        _need(k in cfg, "missing key %s." % k)
    cfg["as_of"] = _date(cfg, "as_of")
    cfg["window_start"] = _date(cfg, "window_start")
    _need(cfg["window_start"] < cfg["as_of"], "window_start must be before as_of.")
    _need(isinstance(cfg["plan_year"], int) and cfg["plan_year"] > cfg["as_of"].year, "plan_year must be a year after as_of.")
    sh = cfg["target"]["segment_share"]
    _need(all(v >= 0 for v in sh.values()), "target.segment_share must not hold negative values.")
    _need(abs(sum(sh.values()) - 1.0) < 1e-9, "target.segment_share must sum to 1 (it sums to %.4f)." % sum(sh.values()))
    _need(cfg["target"]["growth_rate"] > -1, "target.growth_rate must be above -1.")
    ramp = cfg["capacity"]["ramp"]
    _need(len(ramp) >= 1 and all(0 <= x <= 1 for x in ramp), "capacity.ramp must be a list of shares between 0 and 1.")
    _need(0 <= cfg["capacity"]["attrition_annual"] < 1, "capacity.attrition_annual must be between 0 and 1.")
    _need(0 <= cfg["capacity"]["seasonality_shrink"] <= 1, "capacity.seasonality_shrink must be between 0 and 1.")
    _need(cfg["capacity"]["productivity_multiplier"] > 0, "capacity.productivity_multiplier must be above 0.")
    _need(1 <= cfg["hiring"]["earliest_start_month"] <= 12, "hiring.earliest_start_month must be 1 to 12.")
    _need(0 <= cfg["hiring"]["rounding_tolerance"] < 1, "hiring.rounding_tolerance must be between 0 and 1.")
    t = cfg["territory"]
    _need(0 < t["tolerance"] < 1, "territory.tolerance must be between 0 and 1.")
    _need(0 < t["move_cap_share"] <= 1, "territory.move_cap_share must be above 0 and at most 1.")
    _need(t["hire_weight"] > 0, "territory.hire_weight must be above 0.")
    _need(cfg["quota"]["over_assignment"] >= 0, "quota.over_assignment must not be negative.")
    _need(0 < cfg["quota"]["band"] < 1, "quota.band must be between 0 and 1.")
    _need(cfg["baseline"]["maturity_days"] > 0, "baseline.maturity_days must be above 0.")
    _need(cfg["baseline"].get("max_deal_amount", 0) > 0, "baseline.max_deal_amount must be above 0.")
    return cfg


def load(path=None):
    path = path or DEFAULT_PATH
    if not os.path.exists(path):
        raise PlanError("Config file not found: %s." % path)
    try:
        with open(path) as f:
            cfg = yaml.safe_load(f)
    except yaml.YAMLError:
        raise PlanError("config.yaml could not be read as YAML.")
    if not isinstance(cfg, dict):
        raise PlanError("config.yaml is empty or not a mapping.")
    return validate(cfg)


def with_overrides(cfg, **sections):
    """Deep copy of cfg with section keys replaced, e.g. with_overrides(cfg, capacity={'attrition_annual': 0.2})."""
    c = copy.deepcopy(cfg)
    for sec, vals in sections.items():
        c[sec].update(copy.deepcopy(vals))
    return c
