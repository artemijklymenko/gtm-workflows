import builtins
import io
import shutil
from collections import Counter
from datetime import timedelta
from pathlib import Path

import pytest

from d2ilib import simulate as sim
from d2ilib.config import fault_profile, load_config
from d2ilib.simulate import check_invariants, deal_state, issued_at, load_env, run_pipeline

HERE = Path(__file__).resolve().parent.parent
PIPELINE_MODULES = [p for p in (HERE / "d2ilib").glob("*.py") if p.name not in ("generate_inputs.py", "validation.py", "vtext.py", "finance_errors.py")]


@pytest.fixture(scope="module")
def env():
    cfg = load_config()
    return (cfg,) + load_env(cfg)


def run(env, tmp_path, faults=None, seed=None, **kw):
    cfg, crm, inp, sf = env
    return run_pipeline(cfg, crm, inp, sf, tmp_path, seed=seed, faults=faults, **kw)


def test_without_faults_every_deal_ends_invoiced_and_ready_deals_issue_within_a_tick(env, tmp_path):
    cfg = env[0]
    r = run(env, tmp_path, faults=fault_profile(cfg, []))
    assert check_invariants(r) == []
    quoted = {d: rec for d, rec in r.recs.items() if "no_accepted_quote" not in rec.reasons_at_close}
    assert len(r.recs) == 126 and len(quoted) == 35
    assert {deal_state(r, d) for d in quoted} == {"invoiced"}
    assert {deal_state(r, d) for d in r.recs if d not in quoted} == {"fix_queue"}       # no accepted quote: stays in the fix queue, with an open row
    assert all(any(x["resolved_at"] is None for x in r.recs[d].fix_rows) for d in r.recs if d not in quoted)
    tick = timedelta(minutes=cfg["sim"]["tick_minutes"])
    for d, rec in quoted.items():
        if rec.ready_at_close:
            assert issued_at(r, d) - rec.closed_at <= tick
        else:
            assert issued_at(r, d) - rec.closed_at > tick       # waited for the fix queue
    assert sum(1 for rec in r.recs.values() if rec.ready_at_close) == 13


def test_fix_queue_rows_carry_one_reason_each_and_an_owner_role(env, tmp_path):
    cfg = env[0]
    r = run(env, tmp_path, faults=fault_profile(cfg, []))
    reasons = Counter(row["reason"] for row in r.fix_rows)
    assert sum(reasons.values()) == len(r.fix_rows) == 28 + 91 and reasons["no_accepted_quote"] == 91
    for row in r.fix_rows:
        assert row["owner_role"] == cfg["gate"]["owner_roles"][row["reason"]]
        if row["reason"] == "no_accepted_quote":
            assert row["resolved_at"] is None and row["due_at"] is None and row["owner_role"] == "sales_ops"
        else:
            assert row["resolved_at"] > row["opened_at"]


def test_same_seed_same_run_different_seed_different_fix_times(env, tmp_path):
    a, b = run(env, tmp_path, seed=3), run(env, tmp_path, seed=3)
    assert a.finance.snapshot() == b.finance.snapshot()
    c = run(env, tmp_path, seed=4)
    assert [r["due_at"] for r in a.fix_rows] != [r["due_at"] for r in c.fix_rows]


def test_the_default_run_holds_the_invariants(env, tmp_path):
    r = run(env, tmp_path)
    assert check_invariants(r) == []
    assert Counter(deal_state(r, d) for d in r.recs) == {"invoiced": 33, "dead_letter": 2, "fix_queue": 91}   # the 2 are finance rejections, waiting for a person; the 91 have no accepted quote


def test_worker_down_shows_in_queue_age_not_in_error_rate(env, tmp_path):
    cfg = env[0]
    start = cfg["faults"]["outage"]["start"].replace(day=10)
    r = run(env, tmp_path, faults=fault_profile(cfg, []), worker_down=[(start - timedelta(days=3), start + timedelta(days=3))])
    assert r.monitor.first_after("queue_age", start - timedelta(days=3)) is not None
    assert r.monitor.first_after("error_rate", start - timedelta(days=3)) is None


def test_invariant_checker_catches_a_planted_duplicate_and_a_wrong_total(env, tmp_path):
    cfg = env[0]
    r = run(env, tmp_path, faults=fault_profile(cfg, []))
    snap = r.finance.snapshot()
    r.finance.replace_all(snap + [dict(snap[0], invoice_id="FIN-X")])
    assert any("duplicate" in v for v in check_invariants(r))
    snap[1]["net"] = "1.00"
    r.finance.replace_all(snap)
    assert any("totals" in v for v in check_invariants(r))


# ---- the pipeline never reads the answer file ----

def test_no_pipeline_module_names_the_answer_file():
    for p in PIPELINE_MODULES:
        text = p.read_text(encoding="utf-8")
        assert "injected_problems" not in text and "answer_dir" not in text and "ANSWER_FILE" not in text, p.name


def test_no_file_under_answer_is_opened_during_a_run(env, tmp_path, monkeypatch):
    opened = []
    real_open, real_io = builtins.open, io.open

    def spy(file, *a, **k):
        opened.append(str(file))
        return real_open(file, *a, **k)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", lambda f, *a, **k: (opened.append(str(f)), real_io(f, *a, **k))[1])
    cfg, _, _, _ = env
    crm, inp, sf = load_env(cfg)                      # loading is part of the run
    run_pipeline(cfg, crm, inp, sf, tmp_path)
    assert opened and not [p for p in opened if "answer" in Path(p).parts]


def test_output_does_not_change_when_the_answer_file_is_missing(env, tmp_path):
    cfg, crm, inp, sf = env
    base = run_pipeline(cfg, crm, inp, sf, tmp_path / "a")
    copy = tmp_path / "inputs_only"
    shutil.copytree(HERE / "inputs", copy)             # the answer folder is not copied
    crm2, inp2, sf2 = load_env(cfg, inputs_dir=copy)
    other = run_pipeline(cfg, crm2, inp2, sf2, tmp_path / "b")
    assert other.finance.snapshot() == base.finance.snapshot()
    assert [(r["deal_id"], r["reason"]) for r in other.fix_rows] == [(r["deal_id"], r["reason"]) for r in base.fix_rows]


def test_lag_of_a_ready_deal_is_zero_only_because_close_times_sit_on_the_tick(env, tmp_path):
    """The explanation in LAG.md: not 'waits for the next tick', but zero because the close is on the tick. Move one close off the grid and it waits."""
    from copy import deepcopy
    cfg, crm, inp, sf = env
    base = run(env, tmp_path / "a", faults=fault_profile(cfg, []))
    ready = [d for d, rec in base.recs.items() if rec.ready_at_close]
    assert ready and all(issued_at(base, d) == base.recs[d].closed_at for d in ready)          # lag exactly 0, every ready deal
    assert all(t.minute % 15 == 0 and t.second == 0 for t in inp.close_times.values())
    moved = deepcopy(inp)
    d = ready[0]
    moved.close_times[d] = moved.close_times[d] + timedelta(minutes=7)
    other = run_pipeline(cfg, crm, moved, sf, tmp_path / "b", faults=fault_profile(cfg, []))
    assert issued_at(other, d) - other.recs[d].closed_at == timedelta(minutes=8)       # next tick: 7 minutes past, 8 minutes to wait
