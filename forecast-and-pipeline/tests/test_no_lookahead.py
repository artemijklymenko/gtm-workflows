"""Changing anything dated after a snapshot must not change that snapshot's forecast, flags or weights."""
import copy
from datetime import date, datetime

import pytest

from forecastlib.backtest import snapshots_in_quarter
from forecastlib.config import REPO_ROOT, load_config
from forecastlib.engine import Engine
from forecastlib.forecast import METHODS
from forecastlib.loader import cutoff_ts, load_data

CFG = load_config()


@pytest.fixture(scope="module")
def data():
    return load_data(str(REPO_ROOT / CFG["data_dir"]))


def scramble_future(data, snap):
    """Copy of the data with everything dated on or after the snapshot's cutoff damaged."""
    d = copy.deepcopy(data)
    cut = cutoff_ts(d, snap)
    for later in [s for s in d.snapshot_dates if s > snap]:
        for row in d.snapshots[later].values():            # later snapshots: nonsense categories and dates
            row["category"] = "Commit"
            row["expected_close"] = date(2026, 1, 1)
            row["amount"] *= 9
    for deal_id in list(d.history):
        d.history[deal_id] = [h for h in d.history[deal_id] if h[0] < cut]
        deal = d.deals[deal_id]
        if not d.history[deal_id]:                          # created after the snapshot: did not exist yet
            del d.history[deal_id]
            del d.deals[deal_id]
        elif deal["closed_ts"] is not None and deal["closed_ts"] >= cut:
            deal["outcome"], deal["closed_ts"], deal["amount"] = "lost", datetime(2030, 1, 1), 999999
    return d


@pytest.mark.parametrize("snap", [date(2026, 2, 16), date(2026, 5, 18), date(2026, 9, 28)])
def test_forecast_does_not_change_when_the_future_changes(data, snap):
    base = Engine(data, CFG)
    damaged = Engine(scramble_future(data, snap), CFG)
    for method in METHODS:
        a, b = base.forecast(snap, method), damaged.forecast(snap, method)
        assert a["expected"] == pytest.approx(b["expected"]), method
        assert a["low"] == b["low"] or a["low"] == pytest.approx(b["low"])
        assert a["won_to_date"] == b["won_to_date"]
    assert base.flags(snap) == damaged.flags(snap)


def test_weights_use_only_finished_quarters(data):
    e = Engine(data, CFG)
    assert e.weights(date(2026, 1, 5))["quarters"] == [(2025, 4)]
    assert e.weights(date(2026, 4, 6))["quarters"] == [(2025, 4), (2026, 1)]
    assert e.weights(date(2026, 3, 30))["quarters"] == [(2025, 4)]       # Q1 not finished on 30 Mar


def test_each_backtest_quarter_has_13_mondays(data):
    for q in [(2026, 1), (2026, 2), (2026, 3)]:
        assert len(snapshots_in_quarter(data, q)) == 13
