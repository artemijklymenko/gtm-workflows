"""Crash safety: the process is killed at each point of the send and restarted from the queue on disk, and the same day is replayed against
finance state that survived. Each case runs against a finance stand-in that honors keys and one that ignores them.

Not covered, and not claimed: a kill of the gate, the fix queue or reconciliation (they are rebuilt from the CRM side on every start in this simulation),
power loss during a SQLite commit (SQLite's own guarantee is relied on, not tested), and a finance system that loses invoices.
"""
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from d2ilib.config import fault_profile, load_config
from d2ilib.finance_stub import FinanceStub
from d2ilib.sender import KILL_POINTS, ProcessKilled, SendItem, Sender
from d2ilib.simulate import KillPlan, check_invariants, deal_state, load_env, run_pipeline

T0 = datetime(2026, 6, 1, 12, 0)
HONOR = [True, False]
HONOR_IDS = ["keys_honored", "keys_ignored"]


def payload(i=1, deal="D1"):
    return {"idempotency_key": f"{deal}:Q1:{i}", "deal_id": deal, "quote_id": "Q1", "customer_id": "C1", "period_no": i, "net": "10.00", "gross": "10.00",
            "invoice_date": None, "payment_terms_days": 30}


def cfg_for(honors, lookup_first=True):
    cfg = load_config()
    cfg["finance_stub"]["honors_idempotency_key"] = honors
    cfg["sender"]["lookup_before_first_send"] = lookup_first
    return cfg


def clean_faults(cfg):
    return fault_profile(cfg, [])


@pytest.mark.parametrize("lookup_first", [True, False], ids=["lookup_first", "no_lookup_first"])
@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
@pytest.mark.parametrize("point", KILL_POINTS)
def test_kill_at_each_point_of_the_send_then_restart(tmp_path, point, honors, lookup_first):
    cfg = cfg_for(honors, lookup_first)
    fpath, db = tmp_path / "finance.json", tmp_path / "queue.sqlite"
    fin = FinanceStub(fpath, cfg, clean_faults(cfg), seed=1)
    s = Sender(fin, cfg, db, hook=KillPlan([(point, 1)]))
    s.enqueue(payload(1, "D1"), T0)
    s.enqueue(payload(1, "D2"), T0)
    with pytest.raises(ProcessKilled):
        s.step(T0)
    s.close()
    in_finance_at_death = len(FinanceStub(fpath, cfg, clean_faults(cfg), seed=1).snapshot())
    assert in_finance_at_death == (0 if point == "before_call" else 1)
    # a new process: finance read again from its file, the queue read again from disk
    fin2 = FinanceStub(fpath, cfg, clean_faults(cfg), seed=2)
    s2 = Sender(fin2, cfg, db)
    first = s2.items["D1:Q1:1"]
    assert s2.recovered == (0 if point == "after_write" else 1)       # an item caught mid-send is turned into a lookup
    if point == "after_write":
        assert first.state == "sent"
    s2.step(T0 + timedelta(minutes=1))
    s2.step(T0 + timedelta(minutes=2))
    snap = fin2.snapshot()
    assert sorted(i["idempotency_key"] for i in snap) == ["D1:Q1:1", "D2:Q1:1"]       # one invoice per key, whichever kind of finance
    assert all(i.state == "sent" for i in s2.items.values())
    if point == "after_call":
        assert first.how == "found_by_key"                    # not labelled created, and no resend at all
        assert fin2.stats["created"] == 1 and fin2.stats["replayed"] == 0
    if point == "after_write":
        assert fin2.stats["created"] == 1                     # only the item that had not been sent
    if point == "before_call":
        assert first.how == "created" and fin2.stats["created"] == 2


@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
def test_without_the_attempting_mark_a_kill_after_the_call_would_resend(tmp_path, honors, monkeypatch):
    """The mark is what does the work when lookup_before_first_send is off. Remove it and the result is 2 invoices when finance ignores keys,
    and a replay labelled 'created' (not found) when it honors them."""
    cfg = cfg_for(honors, lookup_first=False)
    fpath, db = tmp_path / "finance.json", tmp_path / "queue.sqlite"
    monkeypatch.setattr(Sender, "_open_store", _open_store_without_recovery)
    fin = FinanceStub(fpath, cfg, clean_faults(cfg), seed=1)
    s = Sender(fin, cfg, db, hook=KillPlan([("after_call", 1)]))
    s.enqueue(payload(), T0)
    with pytest.raises(ProcessKilled):
        s.step(T0)
    s.close()
    fin2 = FinanceStub(fpath, cfg, clean_faults(cfg), seed=2)
    s2 = Sender(fin2, cfg, db)
    s2.step(T0 + timedelta(minutes=1))
    assert len(fin2.snapshot()) == (1 if honors else 2)
    assert s2.items["D1:Q1:1"].how == ("found_by_key" if honors else "created")       # honors: the stand-in reports the replay


def _open_store_without_recovery(self, path):
    import sqlite3
    self.db = sqlite3.connect(str(path), isolation_level=None)
    self.db.execute("CREATE TABLE IF NOT EXISTS items (seq INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT UNIQUE NOT NULL, body TEXT NOT NULL)")
    for (body,) in self.db.execute("SELECT body FROM items ORDER BY seq").fetchall():
        item = SendItem.from_json(body)
        item.attempting = False                       # the mutation: forget that a call may have been in flight
        self.items[item.key] = item
        if item.waiting():
            self._open[item.key] = item


def test_the_queue_round_trips_through_disk(tmp_path):
    cfg = cfg_for(True)
    fin = FinanceStub(tmp_path / "f.json", cfg, fault_profile(cfg, []), seed=1)
    s = Sender(fin, cfg, tmp_path / "q.sqlite")
    for d in ("D1", "D2", "D3"):
        s.enqueue(payload(1, d), T0)
    fin.faults["reject_rate"] = 1.0
    s.step(T0)
    s.close()
    again = Sender(fin, cfg, tmp_path / "q.sqlite")
    assert list(again.items) == list(s.items)
    for k, a in s.items.items():
        assert again.items[k].to_json() == a.to_json()
    assert again.counts() == s.counts()


def test_the_finance_file_is_written_atomically(tmp_path):
    cfg = cfg_for(True)
    fin = FinanceStub(tmp_path / "f.json", cfg, fault_profile(cfg, []), seed=1)
    fin.create_invoice(payload(), "D1:Q1:1", T0)
    assert not list(tmp_path.glob("*.tmp")) and len(FinanceStub(tmp_path / "f.json", cfg, fault_profile(cfg, []), seed=1).snapshot()) == 1


# ---- the whole pipeline ----

@pytest.fixture(scope="module")
def envs():
    out = {}
    for honors in HONOR:
        cfg = cfg_for(honors)
        out[honors] = (cfg,) + load_env(cfg)
    return out


def go(envs, honors, tmp_path, **kw):
    cfg, crm, inp, sf = envs[honors]
    kw.setdefault("faults", clean_faults(cfg))
    return run_pipeline(cfg, crm, inp, sf, tmp_path, honors=honors, **kw)


@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
@pytest.mark.parametrize("plan", [[("before_call", 7)], [("after_call", 7)], [("after_write", 7)],
                                  [("before_call", 3), ("after_call", 9), ("after_write", 15), ("after_call", 30)]],
                         ids=["before_call", "after_call", "after_write", "four_kills"])
def test_whole_run_with_kills_gives_one_invoice_per_key_with_no_faults(envs, tmp_path, honors, plan):
    clean = go(envs, honors, tmp_path / "clean")
    killed = go(envs, honors, tmp_path / "killed", kills=plan)
    assert killed.restarts == len(plan) == len(killed.kills_fired)
    assert check_invariants(killed) == []
    key = lambda r: sorted(i["idempotency_key"] for i in r.finance.snapshot())
    assert key(killed) == key(clean) and len(key(killed)) == len(set(key(killed)))
    assert {deal_state(killed, d) for d, rec in killed.recs.items() if "no_accepted_quote" not in rec.reasons_at_close} == {"invoiced"}
    if any(p == "after_call" for p, _ in plan):
        assert sum(1 for i in killed.sender.items.values() if i.how == "found_by_key") >= 1


@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
def test_whole_run_with_kills_and_all_faults_holds_the_invariants(envs, tmp_path, honors):
    cfg = envs[honors][0]
    plan = [("before_call", 10), ("after_call", 15), ("after_write", 20), ("after_call", 30), ("before_call", 50)]
    r = go(envs, honors, tmp_path, faults=fault_profile(cfg, ["timeout", "lost_response", "duplicate_delivery", "reject"]), kills=plan, seed=2)
    assert r.restarts == len(plan)
    assert check_invariants(r) == []


@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
def test_replaying_the_same_day_twice_against_surviving_state_creates_nothing(envs, tmp_path, honors):
    state = tmp_path / "state"
    first = go(envs, honors, tmp_path, state_dir=state, seed=5)
    n = len(first.finance.snapshot())
    assert n > 0
    second = go(envs, honors, tmp_path, state_dir=state, seed=5)
    assert second.finance.stats["created"] == 0 and second.finance.stats["replayed"] == 0
    assert len(second.finance.snapshot()) == n
    assert check_invariants(second) == []


@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
def test_replay_with_the_send_queue_lost_but_finance_kept_adopts_what_finance_holds(envs, tmp_path, honors):
    state = tmp_path / "state"
    first = go(envs, honors, tmp_path, state_dir=state, seed=5)
    n = len(first.finance.snapshot())
    for f in state.glob("queue.sqlite*"):
        f.unlink()
    second = go(envs, honors, tmp_path, state_dir=state, seed=5)
    assert second.finance.stats["created"] == 0 and len(second.finance.snapshot()) == n
    assert all(i.how == "found_by_key" for i in second.sender.items.values() if i.state == "sent")
    assert check_invariants(second) == []


@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
def test_replay_with_the_queue_lost_and_default_faults_still_adds_nothing(envs, tmp_path, honors):
    cfg = envs[honors][0]
    state = tmp_path / "state"
    first = go(envs, honors, tmp_path, state_dir=state, seed=6, faults=cfg["faults"])
    before = {i["idempotency_key"] for i in first.finance.snapshot()}
    for f in state.glob("queue.sqlite*"):
        f.unlink()
    second = go(envs, honors, tmp_path, state_dir=state, seed=7, faults=cfg["faults"])
    after = [i["idempotency_key"] for i in second.finance.snapshot()]
    assert before <= set(after)
    extras = sum(second.finance.creations(k).count("duplicate_delivery") for k in set(after))
    assert len(after) - len(set(after)) == extras                     # only duplicate deliveries, the part no sender can stop
    assert all(second.finance.creations(k).count("request") <= 1 for k in set(after))


def test_the_lost_queue_replay_is_only_safe_because_of_lookup_before_first_send(tmp_path):
    """The review's whole-run replay: 91 invoices became 182. Without the first lookup that is still true when finance ignores keys."""
    results = {}
    for lookup_first in (False, True):
        cfg = cfg_for(False, lookup_first)
        crm, inp, sf = load_env(cfg)
        state = tmp_path / f"s{lookup_first}"
        first = run_pipeline(cfg, crm, inp, sf, tmp_path, faults=clean_faults(cfg), state_dir=state, seed=5)
        n = len(first.finance.snapshot())
        for f in state.glob("queue.sqlite*"):
            f.unlink()
        second = run_pipeline(cfg, crm, inp, sf, tmp_path, faults=clean_faults(cfg), state_dir=state, seed=5)
        results[lookup_first] = (n, len(second.finance.snapshot()))
    assert results[False][1] == 2 * results[False][0]
    assert results[True][1] == results[True][0]


def test_a_run_never_deletes_finance_state_and_two_runs_do_not_share_a_folder(envs, tmp_path):
    a = go(envs, True, tmp_path, seed=5)
    b = go(envs, True, tmp_path, seed=5)
    assert a.state_dir != b.state_dir and (a.state_dir / "finance.json").exists() and (b.state_dir / "finance.json").exists()
    assert len(a.finance.snapshot()) == len(b.finance.snapshot())
