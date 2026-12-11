import itertools

import pytest
from helpers import cfg, make

from fulfil.states import StateMachine, TransitionRefused

C = cfg()
SM = StateMachine(C)
PAIRS = list(itertools.product(C["states"], C["states"]))
ALLOWED = [(a, b) for a, b in PAIRS if a != b and b in C["transitions"][a]]
FORBIDDEN = [(a, b) for a, b in PAIRS if a != b and b not in C["transitions"][a]]


def test_states_in_config_are_the_eleven_in_the_brief():
    assert set(C["states"]) == {"received", "awaiting_payment", "validated", "held", "queued", "submitted", "in_production", "part_shipped", "shipped", "cancelled", "failed"}


def test_final_states_have_no_exit():
    for s in ("shipped", "cancelled", "failed"):
        assert SM.is_final(s)
    assert not SM.is_final("held")


def test_config_with_unknown_state_is_rejected():
    bad = dict(C, transitions={**C["transitions"], "held": ["nowhere"]})
    with pytest.raises(ValueError):
        StateMachine(bad)


def _at(tmp_path, state):
    pipe, store, _ = make(tmp_path)
    store.x("INSERT INTO orders(order_id,state,state_since,rev,doc,payments) VALUES('O1',?, '2026-09-01T00:00:00', 1, '{}', '[]')", (state,))
    return pipe, store


@pytest.mark.parametrize("a,b", ALLOWED)
def test_allowed_transition_works(tmp_path, a, b):
    pipe, store = _at(tmp_path, a)
    pipe.now = __import__("datetime").datetime(2026, 9, 1)
    assert pipe._move("O1", b, "test")
    assert store.one("SELECT state FROM orders")["state"] == b


@pytest.mark.parametrize("a,b", FORBIDDEN)
def test_forbidden_transition_is_refused_and_counted(tmp_path, a, b):
    pipe, store = _at(tmp_path, a)
    pipe.now = __import__("datetime").datetime(2026, 9, 1)
    assert not pipe._move("O1", b, "test")
    assert store.one("SELECT state FROM orders")["state"] == a
    assert store.one("SELECT COUNT(*) n FROM refused")["n"] == 1
    with pytest.raises(TransitionRefused):
        SM.check(a, b)
