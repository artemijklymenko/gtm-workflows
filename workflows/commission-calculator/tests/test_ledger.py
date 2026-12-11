import json
import shutil
from copy import deepcopy
from decimal import Decimal

import pytest
from helpers import deal, world

from commcalc.common import InputError
from commcalc.ledger import run_months


def ctx_for(rows, rate=None, **kw):
    ctx = world(rows, **kw)
    if rate is not None:
        for v in ctx.plan.versions:
            v["ae"]["base_rate"] = Decimal(rate)
        for d in ctx.deals.values():
            d.plan["ae"]["base_rate"] = Decimal(rate)
    return ctx


ROWS = [deal("D1", "2026-03-10", 20000), deal("D2", "2026-11-10", 20000)]


def test_closing_writes_a_lock_with_the_hash_of_the_months_lines(tmp_path):
    led, info, drift, _ = run_months(world(ROWS), tmp_path)
    assert (tmp_path / "ledger" / "2026-03.csv").exists()
    rec = json.loads((tmp_path / "locks" / "2026-03.json").read_text())
    import hashlib
    assert rec["ledger_sha256"] == hashlib.sha256((tmp_path / "ledger" / "2026-03.csv").read_bytes()).hexdigest()
    assert rec["lines"] == 2 and rec["total_eur"] == "900.00"
    assert info["2026-03"]["locked"] and not info["2026-11"]["locked"]
    assert not (tmp_path / "locks" / "2026-11.json").exists()


def test_locks_chain_through_the_previous_hash(tmp_path):
    run_months(world(ROWS), tmp_path)
    locks = [json.loads(p.read_text()) for p in sorted((tmp_path / "locks").glob("*.json"))]
    assert locks[0]["prev_ledger_sha256"] == ""
    for a, b in zip(locks, locks[1:]):
        assert b["prev_ledger_sha256"] == a["ledger_sha256"]
    assert [x["month"] for x in locks] == [f"2025-{m}" for m in ("12",)] + [f"2026-{m:02d}" for m in range(1, 11)]


def test_a_second_run_does_not_rewrite_locked_files(tmp_path):
    run_months(world(ROWS), tmp_path)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in list((tmp_path / "ledger").glob("*")) + list((tmp_path / "locks").glob("*"))}
    run_months(world(ROWS), tmp_path)
    for p, (b, t) in before.items():
        assert p.read_bytes() == b and p.stat().st_mtime_ns == t


def test_changing_a_rate_changes_only_the_open_month_and_reports_the_closed_one(tmp_path):
    led1, *_ = run_months(world(ROWS), tmp_path)
    led2, info2, drift2, _ = run_months(ctx_for(ROWS, rate="0.10"), tmp_path)
    mar1 = [x for x in led1.lines if x["period"] == "2026-03"]
    mar2 = [x for x in led2.lines if x["period"] == "2026-03"]
    assert mar1 == mar2                                   # closed month untouched
    nov1 = [x for x in led1.lines if x["period"] == "2026-11"]
    nov2 = [x for x in led2.lines if x["period"] == "2026-11"]
    assert nov1 != nov2                                   # open month moved
    status = {d["month"]: d["status"] for d in drift2}
    assert status["2026-03"] == "differs" and status["2026-02"] == "matches"


def test_a_locked_file_that_was_edited_stops_the_run_with_the_month_named(tmp_path):
    run_months(world(ROWS), tmp_path)
    p = tmp_path / "ledger" / "2026-03.csv"
    p.write_text(p.read_text().replace("700.00", "701.00"))
    with pytest.raises(InputError, match="2026-03"):
        run_months(world(ROWS), tmp_path)


def test_a_missing_ledger_file_or_broken_chain_is_refused(tmp_path):
    run_months(world(ROWS), tmp_path)
    (tmp_path / "ledger" / "2026-04.csv").unlink()
    with pytest.raises(InputError, match="2026-04"):
        run_months(world(ROWS), tmp_path)
    tmp2 = tmp_path / "b"
    rows = ROWS + [deal("D4", "2026-04-15", 10000)]
    run_months(world(rows), tmp2)
    (tmp2 / "locks" / "2026-04.json").unlink()
    run_months(world(rows), tmp2)                                  # same inputs: the month is rebuilt identically and locked again
    (tmp2 / "locks" / "2026-04.json").unlink()
    changed = ROWS + [deal("D4", "2026-04-15", 12000)]
    with pytest.raises(InputError, match="chain"):
        run_months(world(changed), tmp2)


def test_rebuild_starts_again_and_state_carries_across_a_lock(tmp_path):
    rows = [deal("D1", "2026-03-10", 40000), deal("D2", "2026-03-20", 30000), deal("D3", "2026-11-10", 30000)]
    led, *_ = run_months(world(rows), tmp_path)
    again, *_ = run_months(world(rows), tmp_path)           # March read from the lock
    assert led.lines == again.lines
    shutil.rmtree(tmp_path / "ledger")
    (tmp_path / "locks" / "2026-12.json").parent.mkdir(exist_ok=True)
    rebuilt, *_ = run_months(world(rows), tmp_path, rebuild=True)
    assert rebuilt.lines == led.lines


def test_a_late_deal_in_a_locked_month_is_reported_not_paid(tmp_path):
    run_months(world(ROWS), tmp_path)
    late = ROWS + [deal("D3", "2026-03-15", 10000)]
    led, _, drift, _ = run_months(world(late), tmp_path)
    assert not [x for x in led.lines if x["deal_id"] == "D3"]
    assert {d["month"]: d["status"] for d in drift}["2026-03"] == "differs"


def test_no_lock_mode_writes_nothing(tmp_path):
    run_months(world(ROWS), tmp_path, lock=False)
    assert not (tmp_path / "locks").exists()
