"""Tests for the fixes made after the independent review (CHANGELOG 13 to 25)."""
import pytest

from routing import backtest, validation
from routing.generate import load_generator_config


@pytest.fixture(scope="session")
def review_R(cfg, full_run, generated):
    """What the report code gets: the run, its backtest and the answer file of the same generated data."""
    bt = backtest.run_backtest(full_run["result"], full_run["ctx"], cfg)
    return {"cfg": cfg, "ctx": full_run["ctx"], "raw": full_run["raw"], "result": full_run["result"], "backtest": bt,
            "T": validation.load_truth(generated["answer"])}


# ---- fix 1: the whole-rule lift restates the planted share

def test_tied_alerts_hit_by_construction_and_the_split_adds_up(cfg, review_R):
    gcfg = load_generator_config()
    assert gcfg["lead_days"]["max"] < cfg["backtest"]["outcome_window_days"]      # the reason they must hit
    ts = validation.tied_split(review_R, review_R["T"])
    for g, r in ts.items():
        assert r["tied_hits"] == r["tied"]
        assert r["tied"] + r["other"]["units"] == r["all"]["units"]
    assert ts["all"]["tied"] > 0
    assert ts["web_visit"]["tied"] == 0 and ts["company_news"]["tied"] == 0


def test_without_its_tied_alerts_no_type_is_above_chance(review_R):
    ts = validation.tied_split(review_R, review_R["T"])
    assert ts["all"]["other"]["p_value"] > 0.05
    for g, r in ts.items():
        assert not (r["other"]["p_value"] < 0.05 and r["other"]["lift"] > 1), g
