"""Idempotency key and payload: the stand-in compares the whole payload, a second quote for an invoiced period is stopped, and a deal that changes
between ready and send is stopped at send time."""
from copy import deepcopy
from datetime import datetime, timedelta

import pytest

from d2ilib.config import fault_profile, load_config
from d2ilib.crm import invoiceable_deals, load_crm
from d2ilib.finance_stub import FinanceStub, Rejected, payload_hash
from d2ilib.gate import check_deal
from d2ilib.inputs import RecordStore, load_inputs
from d2ilib.sender import Sender
from d2ilib.simulate import check_invariants, deal_state, load_env, run_pipeline

NOW = datetime(2026, 6, 1, 12, 0)


def payload(**more):
    p = {"idempotency_key": "D1:Q1:1", "deal_id": "D1", "quote_id": "Q1", "customer_id": "C1", "legal_entity": "Acme GmbH", "period_no": 1,
         "period_start": "2026-06-06", "period_end": "2027-06-05", "net": "100.00", "gross": "100.00", "invoice_date": None, "payment_terms_days": 30,
         "lines": [{"description": "Platform", "amount": "60.00"}, {"description": "Analytics", "amount": "40.00"}]}
    p.update(more)
    return p


def stub(tmp_path):
    cfg = load_config()
    return FinanceStub(tmp_path / "f.json", cfg, fault_profile(cfg, []), seed=1), cfg


@pytest.mark.parametrize("change", [{"legal_entity": "Other GmbH"}, {"period_start": "2026-06-07"}, {"period_end": "2027-06-06"}, {"quote_id": "Q2"},
                                    {"lines": [{"description": "Platform", "amount": "40.00"}, {"description": "Analytics", "amount": "60.00"}]},
                                    {"lines": [{"description": "Platform", "amount": "100.00"}]}, {"payment_terms_days": 45}, {"vat_id": "FR1"}],
                         ids=["entity", "period_start", "period_end", "quote", "lines_swapped", "lines_merged", "terms", "new_field"])
def test_same_key_and_same_totals_but_a_different_payload_is_rejected_not_replayed(tmp_path, change):
    s, _ = stub(tmp_path)
    s.create_invoice(payload(), "D1:Q1:1", NOW)
    with pytest.raises(Rejected) as e:
        s.create_invoice(payload(**change), "D1:Q1:1", NOW + timedelta(hours=1))
    assert "different_payload" in e.value.reason and len(s.snapshot()) == 1


def test_the_identical_payload_is_still_a_replay_and_the_hash_is_stable(tmp_path):
    s, _ = stub(tmp_path)
    a = s.create_invoice(payload(), "D1:Q1:1", NOW)
    b = s.create_invoice(deepcopy(payload()), "D1:Q1:1", NOW + timedelta(hours=1))
    assert a["invoice_id"] == b["invoice_id"] and b["replayed"] is True and a["replayed"] is False and s.stats["replayed"] == 1
    assert payload_hash(payload()) == payload_hash(dict(reversed(list(payload().items()))))


def test_the_sender_leaves_a_rejected_changed_payload_for_a_person(tmp_path):
    s, cfg = stub(tmp_path)
    s.create_invoice(payload(), "D1:Q1:1", NOW)
    snd = Sender(s, cfg)
    snd.enqueue(payload(legal_entity="Other GmbH"), NOW)
    snd.items["D1:Q1:1"].ambiguous = False
    snd.step(NOW)
    assert snd.items["D1:Q1:1"].dead_reason.startswith("rejected:") and snd.redrive(NOW + timedelta(days=1)) == 0


def test_a_second_quote_for_a_held_period_is_a_slot_conflict(tmp_path):
    s, cfg = stub(tmp_path)
    snd = Sender(s, cfg)
    snd.enqueue(payload(), NOW)
    assert snd.slot_conflict(payload()) is None
    assert snd.slot_conflict(payload(idempotency_key="D1:Q2:1", quote_id="Q2")) == "D1:Q1:1"
    assert snd.slot_conflict(payload(idempotency_key="D1:Q2:2", period_no=2)) is None


# ---- whole pipeline ----

@pytest.fixture()
def world(tmp_path):
    cfg = load_config()
    crm, inp, _ = load_env(cfg)
    crm = deepcopy(crm)
    store_factory = lambda: RecordStore(crm, inp, cfg)
    st = RecordStore(crm, inp, cfg)
    deal = next(d for d in invoiceable_deals(crm, cfg) if not check_deal(d, crm, st, cfg))
    return cfg, crm, inp, store_factory, deal


def add_requote(crm, deal):
    old = crm.quote_by_deal[deal]
    new = dict(old, quote_id="Q9001")
    crm.quotes["Q9001"] = new
    crm.lines["Q9001"] = [dict(ln, quote_id="Q9001") for ln in crm.lines[old["quote_id"]]]
    crm.quote_by_deal[deal] = new


def outage_over(cfg, start, end):
    f = fault_profile(cfg, [])
    f["outage"] = {"start": start, "end": end}
    return f


def test_a_requote_after_the_deal_is_invoiced_goes_to_the_fix_queue_and_creates_nothing(world, tmp_path):
    cfg, crm, inp, sf, deal = world
    base = run_pipeline(cfg, crm, inp, sf, tmp_path / "base", faults=fault_profile(cfg, []))
    n_base = len(base.finance.snapshot())
    close = inp.close_times[deal]
    r = run_pipeline(cfg, crm, inp, sf, tmp_path / "re", faults=fault_profile(cfg, []), events=[(close + timedelta(days=10), deal, "requote", lambda c, s: add_requote(c, deal))])
    assert len(r.finance.snapshot()) == n_base and not any("Q9001" in i["idempotency_key"] for i in r.finance.snapshot())
    row = next(x for x in r.fix_rows if x["deal_id"] == deal and x["reason"] == "requote_after_invoice")
    assert row["owner_role"] == "finance_ops" and row["resolved_at"] is None and "Q9001" in row["detail"]
    assert not any("Q9001" in k for k in r.sender.items) and deal_state(r, deal) == "invoiced"
    assert check_invariants(r) == []


def test_a_requote_while_the_old_invoices_are_still_queued_stops_them_at_send_time(world, tmp_path):
    cfg, crm, inp, sf, deal = world
    close = inp.close_times[deal]
    f = outage_over(cfg, close - timedelta(hours=1), close + timedelta(days=2))
    r = run_pipeline(cfg, crm, inp, sf, tmp_path, faults=f, events=[(close + timedelta(hours=1), deal, "requote", lambda c, s: add_requote(c, deal))])
    assert not any(i["deal_id"] == deal for i in r.finance.snapshot())
    assert {i.dead_reason for k, i in r.sender.items.items() if i.deal_id == deal} == {"changed:quote_changed"}
    assert sorted(x["reason"] for x in r.fix_rows if x["deal_id"] == deal) == ["changed_after_ready", "requote_after_invoice"]
    assert deal_state(r, deal) == "dead_letter" and check_invariants(r) == []


@pytest.mark.parametrize("edit,reason", [
    (lambda crm, st, deal: st.billing(crm.customer_id(deal)).update(legal_entity="Renamed Holdings GmbH"), "payload_changed"),
    (lambda crm, st, deal: st.billing(crm.customer_id(deal)).update(legal_entity=""), "gate:no_legal_entity"),
    (lambda crm, st, deal: st.lines(crm.quote_by_deal[deal]["quote_id"])[0].update(unit_price="999.99"), "gate:lines_do_not_add_up"),
], ids=["entity_renamed", "legal_entity_removed", "price_edited"])
def test_a_change_after_ready_stops_the_send_and_is_never_replayed_from_the_frozen_invoice(world, tmp_path, edit, reason):
    cfg, crm, inp, sf, deal = world
    close = inp.close_times[deal]
    f = outage_over(cfg, close - timedelta(hours=1), close + timedelta(days=2))
    holder = {}

    def do_edit(c, s):
        holder["store"] = s
        edit(c, s, deal)

    r = run_pipeline(cfg, crm, inp, sf, tmp_path, faults=f, events=[(close + timedelta(hours=1), deal, "edit", do_edit)])
    mine = [i for i in r.sender.items.values() if i.deal_id == deal]
    assert mine and all(i.state == "dead" and i.dead_reason.startswith("changed:") for i in mine)
    assert mine[0].dead_reason.startswith("changed:" + reason)
    assert not any(i["deal_id"] == deal for i in r.finance.snapshot())            # the frozen invoice was never created
    rows = [x for x in r.fix_rows if x["deal_id"] == deal and x["reason"] == "changed_after_ready"]
    assert len(rows) == 1 and rows[0]["owner_role"] == "finance_ops" and rows[0]["resolved_at"] is None
    assert deal_state(r, deal) == "dead_letter" and check_invariants(r) == []
    # other deals are untouched
    assert sum(deal_state(r, d) == "invoiced" for d in r.recs) == 34


def test_without_the_send_time_check_the_frozen_invoice_would_have_gone_out(world, tmp_path, monkeypatch):
    cfg, crm, inp, sf, deal = world
    close = inp.close_times[deal]
    f = outage_over(cfg, close - timedelta(hours=1), close + timedelta(days=2))
    monkeypatch.setattr(Sender, "_attempt", _no_guard(Sender._attempt))
    r = run_pipeline(cfg, crm, inp, sf, tmp_path, faults=f, events=[(close + timedelta(hours=1), deal, "edit",
                                                                    lambda c, s: s.billing(c.customer_id(deal)).update(legal_entity="Renamed Holdings GmbH"))])
    sent = [i for i in r.finance.snapshot() if i["deal_id"] == deal]
    assert sent and all(i["legal_entity"] != "Renamed Holdings GmbH" for i in sent)      # the old name, from the frozen invoice, nobody noticed


def _no_guard(real):
    def attempt(self, item, now):
        self.guard = None
        return real(self, item, now)
    return attempt


def test_the_default_run_is_unchanged_by_the_guard(world, tmp_path):
    cfg, crm, inp, sf, deal = world
    r = run_pipeline(cfg, crm, inp, sf, tmp_path)
    assert not [x for x in r.fix_rows if x["reason"] in ("changed_after_ready", "requote_after_invoice")]
    assert sum(deal_state(r, d) == "invoiced" for d in r.recs) == 33
