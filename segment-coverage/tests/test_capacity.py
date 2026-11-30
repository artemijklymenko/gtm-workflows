import copy
import datetime as dt
import os

import pytest

from segcov import capacity, load

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))
W1, W2 = dt.date(2026, 1, 5), dt.date(2026, 1, 12)
DEALS = {"d1": {"owner_ae_id": "R1", "segment_id": "S1"}, "d2": {"owner_ae_id": "R1", "segment_id": "S2"},
         "d3": {"owner_ae_id": "R2", "segment_id": "S1"}}
SNAPS = [{"snapshot_date": W1, "deal_id": x} for x in ("d1", "d2", "d3")] + \
        [{"snapshot_date": W2, "deal_id": x} for x in ("d1", "d3")]
COV = {"R1": {"S1", "S2"}, "R2": {"S1", "S2"}}


def test_hand_computed_capacity_and_load():
    aw, sw, weeks = capacity.weekly_open_counts(SNAPS, DEALS)
    per, typical = capacity.ae_capacity(aw, weeks, ["R1", "R2"], 0.75)
    assert per == {"R1": pytest.approx(1.75), "R2": pytest.approx(1.0)}
    assert typical == pytest.approx(1.375)
    dem = capacity.segment_demand(sw, weeks)
    assert dem == {"S1": pytest.approx(2.0), "S2": pytest.approx(0.5)}
    view = capacity.load_view(COV, dem, per, typical, CFG)
    assert view["S1"]["capacity"] == pytest.approx(1.375)
    assert view["S1"]["load_ratio"] == pytest.approx(2 / 1.375)
    assert view["S1"]["status"] == "over" and view["S2"]["status"] == "spare"
    assert view["S1"]["ae_gap"] == pytest.approx(0.625 / 1.375)


def test_hiring_threshold():
    aw, sw, weeks = capacity.weekly_open_counts(SNAPS, DEALS)
    per, typical = capacity.ae_capacity(aw, weeks, ["R1", "R2"], 0.75)
    view = capacity.load_view(COV, capacity.segment_demand(sw, weeks), per, typical, CFG)
    cfg = copy.deepcopy(CFG)
    cfg["capacity"]["hire_min_ae_shortfall"] = 0.4
    assert [s for s, _ in capacity.hiring_view(view, cfg)] == ["S1"]
    assert capacity.hiring_view(view, CFG) == []      # 0.45 AE is under the half-AE bar


def test_load_ok_blocks_a_map_that_overloads_a_segment():
    aw, sw, weeks = capacity.weekly_open_counts(SNAPS, DEALS)
    per, typical = capacity.ae_capacity(aw, weeks, ["R1", "R2"], 0.75)
    dem = capacity.segment_demand(sw, weeks)
    ok = capacity.make_load_ok(COV, dem, per, typical, CFG)
    assert ok(COV)
    assert not ok({"R1": {"S1"}, "R2": {"S1"}})   # S2 loses all capacity
