"""Scope (every closed-won deal in the window enters the gate) and the deal-amount check."""
from copy import deepcopy

import pytest

from d2ilib.analysis import amount_comparison
from d2ilib.config import fault_profile, load_config
from d2ilib.crm import invoiceable_deals, load_crm, scope_deals
from d2ilib.gate import check_deal, deal_amount_difference, warnings_for
from d2ilib.inputs import RecordStore, load_inputs
from d2ilib.simulate import deal_state, load_env, run_pipeline


@pytest.fixture(scope="module")
def world():
    cfg = load_config()
    crm, inputs = load_crm(cfg), load_inputs(cfg)
    return cfg, crm, inputs


def store_for(world, cfg=None):
    cfg0, crm, inputs = world
    return RecordStore(crm, inputs, cfg or cfg0)


def test_a_deal_with_no_quote_fails_only_with_no_accepted_quote_and_an_owner_role(world):
    cfg, crm, _ = world
    d = next(x for x in scope_deals(crm, cfg) if x not in crm.quote_by_deal)
    f = check_deal(d, crm, store_for(world), cfg)
    assert [(x.reason, x.owner_role) for x in f] == [("no_accepted_quote", "sales_ops")] and "no quote" in f[0].detail


def test_a_deal_whose_quote_is_not_accepted_fails_the_same_way(world):
    cfg, crm, _ = world
    crm2 = deepcopy(crm)
    d = next(x for x in scope_deals(crm2, cfg) if x in crm2.quote_by_deal and x not in invoiceable_deals(crm2, cfg)) if any(
        x in crm2.quote_by_deal and x not in invoiceable_deals(crm2, cfg) for x in scope_deals(crm2, cfg)) else None
    if d is None:                                             # the shared data has none: make one
        d = invoiceable_deals(crm2, cfg)[0]
        crm2.quote_by_deal[d] = dict(crm2.quote_by_deal[d], status="rejected")
    f = check_deal(d, crm2, store_for(world), cfg)
    assert [x.reason for x in f] == ["no_accepted_quote"]


def test_every_in_window_deal_enters_the_pipeline_and_the_counts_add_up(world, tmp_path):
    cfg, crm, inputs = world
    r = run_pipeline(cfg, crm, inputs, lambda: RecordStore(crm, inputs, cfg), tmp_path, faults=fault_profile(cfg, []))
    assert len(r.recs) == 126
    no_quote = [d for d, rec in r.recs.items() if rec.reasons_at_close == ["no_accepted_quote"]]
    assert len(no_quote) == 91 and all(deal_state(r, d) == "fix_queue" for d in no_quote)
    ready = sum(rec.ready_at_close for rec in r.recs.values())
    assert ready == 13 and ready + 22 + 91 == 126


def test_the_deal_amount_check_warns_by_default_and_blocks_when_configured(world, tmp_path):
    cfg, crm, inputs = world
    d = "D00219"                                    # deal amount 30940, quote annual recurring 30529.71 (1.33 percent)
    assert cfg["gate"]["deal_amount_check"]["mode"] == "warn"
    st = store_for(world)
    assert [w[0] for w in warnings_for(d, crm, st, cfg)] == ["deal_amount_differs_from_quote"]
    assert not any(f.reason == "deal_amount_differs_from_quote" for f in check_deal(d, crm, st, cfg))
    blocked = deepcopy(cfg)
    blocked["gate"]["deal_amount_check"]["mode"] = "block"
    assert any(f.reason == "deal_amount_differs_from_quote" and f.owner_role == "sales_ops" for f in check_deal(d, crm, store_for(world, blocked), blocked))
    assert warnings_for(d, crm, st, blocked) == []
    wide = deepcopy(cfg)
    wide["gate"]["deal_amount_check"]["tolerance_pct"] = 2.0
    assert warnings_for(d, crm, st, wide) == []
    # the whole run in block mode holds the deal in the fix queue for good
    crm2, inp2, sf2 = load_env(blocked)
    r = run_pipeline(blocked, crm2, inp2, sf2, tmp_path, faults=fault_profile(blocked, []))
    assert deal_state(r, d) == "fix_queue" and "deal_amount_differs_from_quote" in [x["reason"] for x in r.recs[d].fix_rows]


def test_the_check_compares_annual_recurring_not_the_quote_total(world):
    cfg, crm, _ = world
    st = store_for(world)
    q = crm.quote_by_deal["D00311"]                 # one-month term: the quote total is far from the deal amount, the annual recurring value is not
    assert deal_amount_difference(crm.deals["D00311"], st.quote(q["quote_id"]), st.lines(q["quote_id"]), cfg) is None


def test_raw_comparison_counts_on_the_shared_data(world):
    cfg, crm, _ = world
    c = amount_comparison(crm, cfg, invoiceable_deals(crm, cfg))
    assert c["deals"] == 35 and c["total_gt_abs"] == 27 and c["total_gt_pct"] == 21
    assert c["annual_gt_abs"] == 2 and c["annual_gt_pct"] == 0 and c["annual_gt_tol"] == 1
    assert c["worst_total"][1] == "D00311"
