from datetime import datetime, timedelta

import pytest

from d2ilib.config import fault_profile, load_config
from d2ilib.finance_stub import FinanceStub
from d2ilib.sender import Sender

T0 = datetime(2026, 6, 1, 12, 0)


def payload(i=1, deal="D1"):
    return {"idempotency_key": f"{deal}:Q1:{i}", "deal_id": deal, "quote_id": "Q1", "customer_id": "C1", "period_no": i, "net": "10.00", "gross": "10.00",
            "invoice_date": None, "payment_terms_days": 30}


def make(tmp_path, cfg=None, **faults):
    cfg = cfg or load_config()
    f = fault_profile(cfg, [])
    f.update(faults)
    fin = FinanceStub(tmp_path / "f.json", cfg, f, seed=5)
    return Sender(fin, cfg), fin, cfg


def run_until_quiet(s, fin, start, minutes=60 * 24 * 3, tick=15):
    t = start
    while t <= start + timedelta(minutes=minutes):
        s.step(t)
        t += timedelta(minutes=tick)
    return t


def test_first_try_success(tmp_path):
    s, fin, _ = make(tmp_path)
    s.enqueue(payload(), T0)
    s.step(T0)
    it = s.items["D1:Q1:1"]
    assert it.state == "sent" and it.how == "created" and len(fin.snapshot()) == 1


def test_enqueue_is_idempotent_per_key(tmp_path):
    s, fin, _ = make(tmp_path)
    assert s.enqueue(payload(), T0) and not s.enqueue(payload(), T0)
    assert len(s.items) == 1


def test_backoff_schedule_then_dead_letter(tmp_path):
    s, fin, cfg = make(tmp_path, outage={"start": T0 - timedelta(days=1), "end": T0 + timedelta(days=30)})
    s.enqueue(payload(), T0)
    it = s.items["D1:Q1:1"]
    seen = []
    t = T0
    for _ in range(6):
        s.step(t)
        seen.append((t - T0).total_seconds() / 60)
        if it.state == "dead":
            break
        t = it.next_at
    assert seen == [0, 15, 45, 105, 225, 465]       # waits of 15, 30, 60, 120, 240 minutes
    assert it.state == "dead" and it.dead_reason == "retries_exhausted" and it.waiting()
    assert fin.snapshot() == []


def test_backoff_is_capped():
    cfg = load_config()
    s = Sender(None, cfg)
    assert s.backoff(1) == timedelta(minutes=15) and s.backoff(6) == timedelta(minutes=480) and s.backoff(20) == timedelta(minutes=480)


def test_timeout_not_created_is_retried_after_a_lookup_finds_nothing(tmp_path):
    s, fin, _ = make(tmp_path, timeout_rate=1.0)
    s.enqueue(payload(), T0)
    s.step(T0)
    it = s.items["D1:Q1:1"]
    assert it.state == "pending" and it.ambiguous and fin.snapshot() == []
    fin.faults["timeout_rate"] = 0.0
    s.step(it.next_at)
    assert it.state == "sent" and it.how == "created" and len(fin.snapshot()) == 1


def test_lost_response_is_found_by_key_and_never_resent(tmp_path):
    s, fin, _ = make(tmp_path, lost_response_rate=1.0)
    s.enqueue(payload(), T0)
    s.step(T0)
    it = s.items["D1:Q1:1"]
    assert it.state == "pending" and it.ambiguous and len(fin.snapshot()) == 1
    created_calls = fin.stats["created"]
    fin.faults["lost_response_rate"] = 0.0
    s.step(it.next_at)
    assert it.state == "sent" and it.how == "found_by_key" and fin.stats["created"] == created_calls and len(fin.snapshot()) == 1


def test_lost_response_never_duplicates_even_if_finance_ignores_keys(tmp_path):
    cfg = load_config()
    cfg["finance_stub"]["honors_idempotency_key"] = False
    s, fin, _ = make(tmp_path, cfg=cfg, lost_response_rate=0.5, timeout_rate=0.3)
    for i in range(80):
        s.enqueue(payload(1, f"D{i}"), T0)
    run_until_quiet(s, fin, T0, minutes=60 * 24 * 10)
    keys = [i["idempotency_key"] for i in fin.snapshot()]
    assert len(keys) == len(set(keys))                                  # no key twice, although finance ignores keys
    sent = {k for k, i in s.items.items() if i.state == "sent"}
    assert sent <= set(keys) and all(s.items[k].state == "dead" and s.items[k].ambiguous for k in set(keys) - sent)   # the rest ran out of attempts after a lost response
    assert fin.stats["lost_response"] > 5


def test_rejected_goes_straight_to_dead_letter_and_is_not_redriven(tmp_path):
    s, fin, _ = make(tmp_path, reject_rate=1.0)
    s.enqueue(payload(), T0)
    s.step(T0)
    it = s.items["D1:Q1:1"]
    assert it.state == "dead" and it.dead_reason.startswith("rejected:") and not it.waiting()
    assert s.redrive(T0 + timedelta(days=1)) == 0
    assert s.counts()["dead_rejected"] == 1


def test_redrive_gives_a_fresh_budget_a_limited_number_of_times(tmp_path):
    s, fin, cfg = make(tmp_path, outage={"start": T0 - timedelta(days=1), "end": T0 + timedelta(days=60)})
    s.enqueue(payload(), T0)
    it = s.items["D1:Q1:1"]
    t = T0
    for round_ in range(cfg["dlq"]["max_redrives"] + 1):
        while it.state == "pending":
            s.step(t)
            t = max(t, it.next_at)
        assert it.state == "dead"
        n = s.redrive(t)
        assert n == (1 if round_ < cfg["dlq"]["max_redrives"] else 0)
    assert it.redrives == cfg["dlq"]["max_redrives"] and it.state == "dead"


def test_redrive_of_an_ambiguous_item_starts_with_a_lookup(tmp_path):
    s, fin, _ = make(tmp_path, lost_response_rate=1.0)
    s.enqueue(payload(), T0)
    it = s.items["D1:Q1:1"]
    it.attempts = s.cfg["max_attempts"] - 1
    s.step(T0)                                  # lost response, then out of attempts
    assert it.state == "dead" and it.ambiguous and len(fin.snapshot()) == 1
    fin.faults["lost_response_rate"] = 0.0
    s.redrive(T0 + timedelta(days=1))
    s.step(T0 + timedelta(days=1))
    assert it.state == "sent" and it.how == "found_by_key" and len(fin.snapshot()) == 1


def test_error_rate_counts_timeouts_and_unavailable_not_rejections(tmp_path):
    s, fin, _ = make(tmp_path, reject_rate=1.0)
    for i in range(5):
        s.enqueue(payload(1, f"D{i}"), T0)
    s.step(T0)
    assert s.error_rate(T0, 60) == (0.0, 10)       # a lookup and a create for each of the 5 items; the rejections are answers, not failures
    s2, fin2, _ = make(tmp_path / "x", timeout_rate=1.0)
    for i in range(5):
        s2.enqueue(payload(1, f"D{i}"), T0)
    s2.step(T0)
    assert s2.error_rate(T0, 60) == (1.0, 5)
    assert s2.error_rate(T0 + timedelta(hours=2), 60) == (0.0, 0)


def test_queue_age_counts_waiting_items_only(tmp_path):
    s, fin, _ = make(tmp_path, timeout_rate=1.0)
    s.enqueue(payload(), T0)
    s.step(T0)
    assert s.queue_age_minutes(T0 + timedelta(minutes=90)) == 90
    fin.faults["timeout_rate"] = 0.0
    fin.faults["reject_rate"] = 1.0
    s.step(s.items["D1:Q1:1"].next_at)
    assert s.queue_age_minutes(T0 + timedelta(days=1)) == 0.0      # rejected: waits for a person, not counted
