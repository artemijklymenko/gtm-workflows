"""Changing anything dated after a snapshot must not change that snapshot's forecast, flags or weights."""
import copy
from datetime import date, timedelta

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


SNAPS = [date(2026, 1, 12), date(2026, 2, 16), date(2026, 5, 18), date(2026, 8, 24), date(2026, 9, 28)]


def mutate_future(data, snap):
    """Copy of the data with everything dated on or after the snapshot's cutoff changed, not removed.

    Later snapshots get nonsense rows. Stage-history rows after the cut-off move to different times and stages
    (so a stay that ends in the future gets a different end). Deals that close after the cut-off get the opposite
    outcome, a different amount and a different closing time. Deals created after the cut-off get a different owner and
    amount. Fields on open deals that hold today's state (stage, category, close date) are replaced.
    """
    d = copy.deepcopy(data)
    cut = cutoff_ts(d, snap)
    for later in [s for s in d.snapshot_dates if s > snap]:
        for row in d.snapshots[later].values():
            row["category"], row["expected_close"] = "Commit", date(2026, 1, 1)
            row["amount"] *= 9
            row["stage"] = "Negotiation"
    owners = sorted(d.reps)
    for deal_id, rows in d.history.items():
        deal = d.deals[deal_id]
        created_later = rows[0][0] >= cut
        new_rows = []
        for t, frm, to, amount in rows:
            if t >= cut:
                t = cut + (t - cut) * 3 + timedelta(days=2)
                to = {"Closed Won": "Closed Lost", "Closed Lost": "Closed Won"}.get(to, "Negotiation")
                amount *= 7
            new_rows.append((t, frm, to, amount))
        d.history[deal_id] = new_rows
        if created_later:
            deal["amount"] *= 9
            deal["owner"] = owners[(owners.index(deal["owner"]) + 1) % len(owners)] if deal["owner"] in owners else deal["owner"]
        if deal["closed_ts"] is not None and deal["closed_ts"] >= cut:
            deal["outcome"] = "lost" if deal["outcome"] == "won" else "won"
            deal["closed_ts"], deal["amount"] = new_rows[-1][0], deal["amount"] * 7
        if deal["closed_ts"] is None or deal["closed_ts"] >= cut:
            deal["stage"], deal["category"], deal["close_date"] = "Negotiation", "Pipeline", date(2031, 1, 1)
    return d


def drop_future(data, snap):
    """Copy of the data with everything dated on or after the cut-off removed, deals created later included."""
    d = copy.deepcopy(data)
    cut = cutoff_ts(d, snap)
    for later in [s for s in d.snapshot_dates if s > snap]:
        del d.snapshots[later]
    d.snapshot_dates = sorted(d.snapshots)
    for deal_id in list(d.history):
        d.history[deal_id] = [h for h in d.history[deal_id] if h[0] < cut]
        if not d.history[deal_id]:
            del d.history[deal_id], d.deals[deal_id]
        elif d.deals[deal_id]["closed_ts"] is not None and d.deals[deal_id]["closed_ts"] >= cut:
            d.deals[deal_id].update(outcome="open", closed_ts=None)
    return d


def everything_the_snapshot_sees(engine, snap):
    """The outputs that must not depend on the future."""
    return {"forecasts": {m: engine.forecast(snap, m) for m in METHODS},
            "weights": engine.weights(snap), "typicals": engine.typicals(snap),
            "stalled": engine.stalled(snap), "flags": engine.flags(snap)}


@pytest.mark.parametrize("make_damaged", [mutate_future, drop_future])
@pytest.mark.parametrize("snap", SNAPS)
def test_nothing_a_snapshot_sees_changes_when_the_future_changes(data, snap, make_damaged):
    base = everything_the_snapshot_sees(Engine(data, CFG), snap)
    damaged = everything_the_snapshot_sees(Engine(make_damaged(data, snap), CFG), snap)
    for key in base:
        assert base[key] == damaged[key], key


def test_weights_use_only_finished_quarters(data):
    e = Engine(data, CFG)
    assert e.weights(date(2026, 1, 5))["quarters"] == [(2025, 4)]
    assert e.weights(date(2026, 4, 6))["quarters"] == [(2025, 4), (2026, 1)]
    assert e.weights(date(2026, 3, 30))["quarters"] == [(2025, 4)]       # Q1 not finished on 30 Mar


def test_each_backtest_quarter_has_13_mondays(data):
    for q in [(2026, 1), (2026, 2), (2026, 3)]:
        assert len(snapshots_in_quarter(data, q)) == 13
