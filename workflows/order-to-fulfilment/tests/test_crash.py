"""Kill the pipeline at each step of a submit, restart it from the files on disk, and count the vendor's own jobs."""
from datetime import timedelta

import pytest
from fulfil import sim
from fulfil.pipeline import CRASH_POINTS, SimulatedCrash
from fulfil.vendor import Vendor

from helpers import EMPTY_PLAN, T0, clean_order, drive, make, reopen

MODES = ["honours_keys", "ignores_keys"]


def crash_once(point):
    state = {"hit": False, "at": None}

    def hook(p):
        if p == point and not state["hit"]:
            state["hit"] = True
            raise SimulatedCrash(p)
    return hook, state


def orders(n=3):
    evs = []
    for i in range(n):
        e, _ = clean_order(f"O{i}", at=T0 + timedelta(minutes=i * 10), qty=2 + i)
        evs += e
    return evs


def run_with_crash(tmp_path, point, mode, plan=None):
    hook, state = crash_once(point)
    pipe, store, vendor = make(tmp_path, mode=mode, crash=hook, plan=plan)
    evs = orders()
    with pytest.raises(SimulatedCrash):
        drive(pipe, evs, days=1)
    assert state["hit"]
    when = pipe.now
    pipe2 = reopen(pipe, tmp_path)
    pipe2.recover(when)
    sim.run(pipe2.cfg, None, pipe2.out, pipe=pipe2, events=[], start=when, until=T0 + timedelta(days=9))
    return pipe2, pipe2.s, pipe2.vendor


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("point", CRASH_POINTS)
def test_kill_and_restart_at_every_step(tmp_path, point, mode):
    pipe, store, vendor = run_with_crash(tmp_path, point, mode)
    assert vendor.jobs_per_key() == {"O0:1:r1": 1, "O1:1:r1": 1, "O2:1:r1": 1}
    assert vendor.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 3
    assert {r["state"] for r in store.q("SELECT state FROM orders")} == {"shipped"}
    assert store.one("SELECT COUNT(*) n FROM lines WHERE status!='shipped'")["n"] == 0


@pytest.mark.parametrize("mode", MODES)
def test_a_crash_after_the_call_is_recovered_by_looking_the_keys_up(tmp_path, mode):
    pipe, store, vendor = run_with_crash(tmp_path, "after_call", mode)
    assert store.one("SELECT COUNT(*) n FROM lines WHERE via_lookup=1")["n"] == 3
    assert vendor.submit_calls() == 1


@pytest.mark.parametrize("mode", MODES)
def test_a_crash_before_the_call_sends_after_the_restart(tmp_path, mode):
    pipe, store, vendor = run_with_crash(tmp_path, "after_mark", mode)
    assert store.one("SELECT COUNT(*) n FROM lines WHERE via_lookup=1")["n"] == 0
    assert vendor.submit_calls() == 1


def test_a_crash_after_the_cut_rewrites_the_missing_batch_file(tmp_path):
    pipe, store, vendor = run_with_crash(tmp_path, "after_cut", "honours_keys")
    text = (pipe.out / "vendor_batches" / "batch_2026-09-01.csv").read_text()
    assert all(f"O{i}:1:r1" in text for i in range(3))


@pytest.mark.parametrize("mode", MODES)
def test_lost_response_gives_one_job_per_key(tmp_path, mode):
    plan = {**EMPTY_PLAN, "lost_response_days": ["2026-09-01"]}
    pipe, store, vendor = make(tmp_path, mode=mode, plan=plan)
    drive(pipe, orders(), days=9)
    assert vendor.jobs_per_key() == {"O0:1:r1": 1, "O1:1:r1": 1, "O2:1:r1": 1}
    assert store.one("SELECT COUNT(*) n FROM lines WHERE via_lookup=1")["n"] == 3


def test_without_the_lookup_a_vendor_that_ignores_keys_would_double_every_job(tmp_path, monkeypatch):
    """The mutation check: this is what the lookup prevents. The same crash, with the lookup switched off."""
    monkeypatch.setattr(Vendor, "lookup", lambda self, keys, now: {})
    hook, state = crash_once("after_call")
    pipe, store, vendor = make(tmp_path, mode="ignores_keys", crash=hook)
    with pytest.raises(SimulatedCrash):
        drive(pipe, orders(), days=1)
    when = pipe.now
    pipe2 = reopen(pipe, tmp_path)
    pipe2.recover(when)
    sim.run(pipe2.cfg, None, pipe2.out, pipe=pipe2, events=[], start=when, until=T0 + timedelta(days=3))
    assert max(pipe2.vendor.jobs_per_key().values()) == 2


def test_the_same_mutation_is_harmless_when_the_vendor_honours_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(Vendor, "lookup", lambda self, keys, now: {})
    hook, state = crash_once("after_call")
    pipe, store, vendor = make(tmp_path, mode="honours_keys", crash=hook)
    with pytest.raises(SimulatedCrash):
        drive(pipe, orders(), days=1)
    when = pipe.now
    pipe2 = reopen(pipe, tmp_path)
    pipe2.recover(when)
    sim.run(pipe2.cfg, None, pipe2.out, pipe=pipe2, events=[], start=when, until=T0 + timedelta(days=3))
    assert max(pipe2.vendor.jobs_per_key().values()) == 1


@pytest.mark.parametrize("mode", MODES)
def test_a_restart_with_nothing_wrong_changes_nothing(tmp_path, mode):
    pipe, store, vendor = make(tmp_path, mode=mode)
    drive(pipe, orders(), days=2)
    before = store.one("SELECT COUNT(*) n FROM lines WHERE status!='superseded'")["n"], vendor.jobs_per_key()
    pipe2 = reopen(pipe, tmp_path)
    pipe2.recover(T0 + timedelta(days=2))
    sim.run(pipe2.cfg, None, pipe2.out, pipe=pipe2, events=[], start=T0 + timedelta(days=2), until=T0 + timedelta(days=8))
    assert pipe2.vendor.jobs_per_key() == before[1]


@pytest.mark.parametrize("mode", MODES)
def test_the_same_events_delivered_again_after_a_restart_create_nothing_new(tmp_path, mode):
    pipe, store, vendor = make(tmp_path, mode=mode)
    evs = orders()
    drive(pipe, evs, days=2)
    pipe2 = reopen(pipe, tmp_path)
    sim.run(pipe2.cfg, None, pipe2.out, pipe=pipe2, events=evs, start=T0 + timedelta(days=2), until=T0 + timedelta(days=4))
    assert pipe2.vendor.jobs_per_key() == {"O0:1:r1": 1, "O1:1:r1": 1, "O2:1:r1": 1}
    assert pipe2.s.one("SELECT COUNT(*) n FROM orders")["n"] == 3


def test_the_negative_control_in_the_run_doubles_jobs_when_the_lookup_is_blind(tmp_path):
    """The run reports a control: same keys-ignored vendor, lookup answering 'nothing found'. It must show doubled jobs, or the one-job-per-key figure proves nothing."""
    import json
    from pathlib import Path
    s = json.loads((Path(__file__).resolve().parent.parent / "reports" / "summary.json").read_text())
    assert s["max_jobs_per_key_ignoring_mode"] == 1 and s["max_jobs_per_key"] == 1
    assert s["control_max_jobs_per_key"] >= 2 and s["control_keys_doubled"] >= 1


def test_blind_lookup_option_gives_two_jobs_after_a_lost_response(tmp_path):
    plan = {**EMPTY_PLAN, "lost_response_days": ["2026-09-01"]}
    pipe, store, vendor = make(tmp_path, mode="ignores_keys", plan=plan)
    vendor.lookup = lambda keys, now: {}
    drive(pipe, orders(), days=9)
    assert max(vendor.jobs_per_key().values()) == 2
