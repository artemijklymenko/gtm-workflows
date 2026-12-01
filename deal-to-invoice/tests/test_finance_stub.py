from datetime import datetime, timedelta

import pytest

from d2ilib.builder import build_invoices
from d2ilib.config import fault_profile, load_config
from d2ilib.finance_stub import FinanceStub, Rejected, Timeout, Unavailable

NOW = datetime(2026, 6, 1, 12, 0)


def payload(n=1, deal="D1", net="100.00"):
    return {"idempotency_key": f"{deal}:Q1:{n}", "deal_id": deal, "quote_id": "Q1", "customer_id": "C1", "period_no": n, "net": net, "gross": net,
            "invoice_date": None if n == 1 else "2026-09-01", "payment_terms_days": 30}


def stub(tmp_path, **faults):
    cfg = load_config()
    f = fault_profile(cfg, [])
    f.update(faults)
    return FinanceStub(tmp_path / "f.json", cfg, f, seed=3), cfg


def test_create_get_list_and_file_backing(tmp_path):
    s, cfg = stub(tmp_path)
    inv = s.create_invoice(payload(), "D1:Q1:1", NOW)
    assert inv["invoice_number"] == "INV-000001" and inv["status"] == "issued" and inv["due_date"] == "2026-07-01"
    later = s.create_invoice(payload(2), "D1:Q1:2", NOW)
    assert later["status"] == "scheduled" and later["invoice_date"] == "2026-09-01"
    assert s.get_invoice(inv["invoice_id"], NOW)["invoice_id"] == inv["invoice_id"] and s.get_invoice("nope", NOW) is None
    assert len(s.list_invoices(NOW)) == 2 and len(s.list_invoices(NOW, idempotency_key="D1:Q1:2")) == 1
    again = FinanceStub(tmp_path / "f.json", cfg, fault_profile(cfg, []), seed=3)
    assert [i["invoice_id"] for i in again.list_invoices(NOW)] == [inv["invoice_id"], later["invoice_id"]]


def test_same_key_returns_the_original_when_keys_are_honored(tmp_path):
    s, _ = stub(tmp_path)
    a = s.create_invoice(payload(), "D1:Q1:1", NOW)
    b = s.create_invoice(payload(), "D1:Q1:1", NOW + timedelta(hours=1))
    assert a["invoice_id"] == b["invoice_id"] and len(s.snapshot()) == 1 and s.stats["replayed"] == 1


def test_same_key_with_a_different_payload_is_rejected(tmp_path):
    s, _ = stub(tmp_path)
    s.create_invoice(payload(), "D1:Q1:1", NOW)
    with pytest.raises(Rejected) as e:
        s.create_invoice(payload(net="999.00"), "D1:Q1:1", NOW)
    assert "different_payload" in e.value.reason


def test_outage_blocks_every_call_and_creates_nothing(tmp_path):
    cfg = load_config()
    s, _ = stub(tmp_path, outage={"start": NOW, "end": NOW + timedelta(hours=2)})
    with pytest.raises(Unavailable):
        s.create_invoice(payload(), "D1:Q1:1", NOW + timedelta(minutes=5))
    with pytest.raises(Unavailable):
        s.list_invoices(NOW + timedelta(minutes=5))
    assert s.snapshot() == []
    assert s.create_invoice(payload(), "D1:Q1:1", NOW + timedelta(hours=3))["invoice_id"]


def test_timeout_creates_nothing(tmp_path):
    s, _ = stub(tmp_path, timeout_rate=1.0)
    with pytest.raises(Timeout):
        s.create_invoice(payload(), "D1:Q1:1", NOW)
    assert s.snapshot() == []


def test_lost_response_creates_the_invoice_but_the_caller_sees_a_timeout(tmp_path):
    s, _ = stub(tmp_path, lost_response_rate=1.0)
    with pytest.raises(Timeout):
        s.create_invoice(payload(), "D1:Q1:1", NOW)
    assert len(s.snapshot()) == 1 and s.stats["lost_response"] == 1


def test_duplicate_delivery_with_and_without_key_support(tmp_path):
    s, _ = stub(tmp_path, duplicate_delivery_rate=1.0)
    s.create_invoice(payload(), "D1:Q1:1", NOW)
    assert len(s.snapshot()) == 1
    cfg = load_config()
    cfg["finance_stub"]["honors_idempotency_key"] = False
    f = fault_profile(cfg, [])
    f["duplicate_delivery_rate"] = 1.0
    s2 = FinanceStub(tmp_path / "g.json", cfg, f, seed=3)
    s2.create_invoice(payload(), "D1:Q1:1", NOW)
    assert len(s2.snapshot()) == 2


def test_reject_is_per_deal_and_stable_with_a_reason(tmp_path):
    s, cfg = stub(tmp_path, reject_rate=1.0)
    reasons = set()
    for _ in range(3):
        with pytest.raises(Rejected) as e:
            s.create_invoice(payload(), "D1:Q1:1", NOW)
        reasons.add(e.value.reason)
    assert len(reasons) == 1 and reasons <= set(cfg["finance_stub"]["reject_reasons"]) and s.snapshot() == []


def test_slow_period_raises_timeouts_and_delays_creation(tmp_path):
    slow = {"start": NOW, "end": NOW + timedelta(days=1), "timeout_rate": 1.0, "latency_minutes": 20}
    s, _ = stub(tmp_path, slow=slow)
    with pytest.raises(Timeout):
        s.list_invoices(NOW + timedelta(hours=1))
    slow["timeout_rate"] = 0.0
    inv = s.create_invoice(payload(), "D1:Q1:1", NOW + timedelta(hours=1))
    assert inv["created_at"] == (NOW + timedelta(hours=1, minutes=20)).isoformat()
    inv2 = s.create_invoice(payload(deal="D2"), "D2:Q1:1", NOW + timedelta(days=3))
    assert inv2["created_at"] == (NOW + timedelta(days=3)).isoformat()


def test_same_seed_same_outcomes(tmp_path):
    def run(p):
        s, _ = stub(p, timeout_rate=0.4, lost_response_rate=0.3)
        out = []
        for i in range(30):
            try:
                s.create_invoice(payload(deal=f"D{i}"), f"D{i}:Q1:1", NOW)
                out.append("ok")
            except Timeout:
                out.append("t")
        return out, len(s.snapshot())
    a = run(tmp_path / "a")
    assert a == run(tmp_path / "b") and "t" in a[0] and "ok" in a[0]
