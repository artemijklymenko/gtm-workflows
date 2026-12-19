"""The approval gate in the simulation: a likely pair is planned, and only a confirmed decision ever merges it."""
from datetime import timedelta

import pytest
from dqmon import sim

from helpers import CFG, DAY, RULES, account, contact, state


def run_world(decisions, days=5):
    cfg = dict(CFG)
    cfg["dates"] = [DAY + timedelta(days=i) for i in range(days)]
    a1 = account("A1", last_activity_date="2026-11-01")
    a2 = account("A2", name="Northfold Maintenance Ltd", last_activity_date="2026-11-10")
    base = state([a1, a2], [contact("K1", "A1"), contact("K2", "A2", name="Hana P.", email="hana@northfold.example")])
    return sim.World("C", cfg, RULES, base, [], [], decisions).run()


def decision(kind, lag=1):
    return {"object": "account", "id_a": "A1", "id_b": "A2", "decision": kind, "lag_days": lag}


def test_the_pair_is_planned_as_likely():
    w = run_world([])
    assert [p["status"] for p in w.plans.values()] == ["proposed"]


def test_no_decision_means_no_merge():
    w = run_world([])
    assert w.applied == [] and set(w.state.accounts) == {"A1", "A2"}


def test_a_confirmed_decision_merges_once_the_lag_has_passed():
    w = run_world([decision("confirmed", lag=2)])
    assert [a["check"] for a in w.applied] == ["passed"]
    assert set(w.state.accounts) == {"A2"} and w.state.contacts["K1"]["account_id"] == "A2"


def test_a_confirmed_decision_waits_for_its_lag():
    w = run_world([decision("confirmed", lag=9)])
    assert w.applied == [] and set(w.state.accounts) == {"A1", "A2"}


@pytest.mark.parametrize("lag", [0, 1, 3])
def test_a_rejected_decision_never_merges(lag):
    w = run_world([decision("rejected", lag=lag)])
    assert w.applied == [] and set(w.state.accounts) == {"A1", "A2"}
    assert [p["status"] for p in w.plans.values()] == ["rejected"]
    assert [a["decision"] for a in w.approvals] == ["rejected"]
