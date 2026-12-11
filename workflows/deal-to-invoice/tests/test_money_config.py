from decimal import Decimal

import pytest

from d2ilib.config import FAULT_NAMES, fault_profile, load_config
from d2ilib.money import D, cents


def test_cents_rounds_half_up():
    assert cents("1.005") == Decimal("1.01")
    assert cents("2.675") == Decimal("2.68")
    assert cents("-1.005") == Decimal("-1.01")


def test_floats_refused():
    with pytest.raises(TypeError):
        D(1.1)


def test_config_loads_and_windows_are_datetimes():
    cfg = load_config()
    assert cfg["faults"]["outage"]["start"] < cfg["faults"]["outage"]["end"]
    assert cfg["sender"]["max_attempts"] >= 1


def test_fault_profile_alone_and_all():
    cfg = load_config()
    p = fault_profile(cfg, ["timeout"])
    assert p["timeout_rate"] == cfg["chaos"]["timeout_rate"] and p["lost_response_rate"] == 0 and p["outage"] is None
    p = fault_profile(cfg, FAULT_NAMES)
    assert p["outage"] and p["slow"] and p["reject_rate"] > 0
    with pytest.raises(ValueError):
        fault_profile(cfg, ["nope"])
