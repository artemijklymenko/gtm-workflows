"""Chaos tests: the whole pipeline under each fault alone and under all together, several seeds, at the stress rates in config.

Invariants:
  1. Every deal is in one named place. A deal that passed the gate has every invoice once in finance, or the missing ones in a named queue.
  2. No finance invoice appears twice.
  3. For deals with all invoices in finance, finance totals equal the CRM side. Checked here against the oracle, not the builder.
"""
from collections import Counter
from decimal import Decimal

import pytest

import oracle
from d2ilib.config import FAULT_NAMES, fault_profile, load_config
from d2ilib.money import D
from d2ilib.reconcile import reconcile
from d2ilib.sender import Sender
from d2ilib.simulate import check_invariants, deal_state, load_env, run_pipeline

CFG = load_config()
SEEDS = CFG["chaos"]["seeds"]
PROFILES = [[n] for n in FAULT_NAMES] + [FAULT_NAMES]
IDS = ["+".join(p) if len(p) == 1 else "all" for p in PROFILES]
FIRED = {"timeout": "timeout_not_created", "lost_response": "lost_response", "duplicate_delivery": "duplicate_delivered", "reject": "rejected",
         "outage": "unavailable", "slow": "slow_calls"}


@pytest.fixture(scope="module")
def env():
    return (CFG,) + load_env(CFG)


def oracle_net(res, deal_id):
    q = res.store.quote(res.recs[deal_id].keys[0].split(":")[1])
    lines = res.store.lines(q["quote_id"])
    return oracle.exact_deal_net(lines, int(q["term_months"]), q["quote_level_discount_pct"]), len(lines)


@pytest.mark.parametrize("profile", PROFILES, ids=IDS)
@pytest.mark.parametrize("seed", SEEDS)
def test_invariants_hold(env, tmp_path, profile, seed):
    cfg, crm, inp, sf = env
    r = run_pipeline(cfg, crm, inp, sf, tmp_path, seed=seed, faults=fault_profile(cfg, profile))
    assert check_invariants(r) == []
    # the faults really fired, so the pass is not vacuous
    for name in profile:
        assert r.finance.stats[FIRED[name]] > 0, name
    # invariant 3 against the independent oracle
    snap = r.finance.snapshot()
    invoiced = [d for d in r.recs if deal_state(r, d) == "invoiced"]
    assert invoiced
    for d in invoiced:
        exact, n = oracle_net(r, d)
        got = sum((D(i["net"]) for i in snap if i["deal_id"] == d), Decimal(0))
        assert abs(Decimal(exact.numerator) / Decimal(exact.denominator) - got) <= Decimal("0.005") * n, d
    # a deal is never in two places: invoiced deals have no open queue item
    for d in invoiced:
        assert all(r.sender.items[k].state == "sent" for k in r.recs[d].keys)


@pytest.mark.parametrize("seed", SEEDS)
def test_all_faults_reconciliation_has_no_silent_failure_and_no_false_alarm(env, tmp_path, seed):
    cfg, crm, inp, sf = env
    r = run_pipeline(cfg, crm, inp, sf, tmp_path, seed=seed, faults=fault_profile(cfg, FAULT_NAMES))
    qs = {k: ("dead_rejected" if i.dead_reason.startswith("rejected") else i.state) for k, i in r.sender.items.items() if i.state != "sent"}
    f = reconcile(r.expected, r.finance.snapshot(), r.t_end, cfg, qs)
    assert {x.kind for x in f} <= {"missing"}                         # nothing is duplicated, wrong or orphaned
    assert all(x.queue_state == "dead_rejected" for x in f)            # every gap is a named queue waiting for a person
    assert len(f) == sum(1 for i in r.sender.items.values() if i.state == "dead")


def test_the_two_worst_seeds_still_hold_when_the_worker_is_also_stopped_for_a_week(env, tmp_path):
    cfg, crm, inp, sf = env
    from datetime import timedelta
    start = cfg["chaos"]["outage"]["start"]
    for seed in (3, 6):
        r = run_pipeline(cfg, crm, inp, sf, tmp_path, seed=seed, faults=fault_profile(cfg, FAULT_NAMES),
                         worker_down=[(start - timedelta(days=2), start + timedelta(days=5))])
        assert check_invariants(r) == []


# ---- the invariants have teeth ----

def test_without_the_lookup_and_with_keys_ignored_a_lost_response_makes_duplicates(env, tmp_path, monkeypatch):
    cfg, crm, inp, sf = env
    cfg2 = load_config()
    cfg2["finance_stub"]["honors_idempotency_key"] = False
    crm2, inp2, sf2 = load_env(cfg2)
    real = Sender._attempt

    def blind(self, item, now):
        item.ambiguous = False         # forget the rule: resend without looking
        return real(self, item, now)

    monkeypatch.setattr(Sender, "_attempt", blind)
    r = run_pipeline(cfg2, crm2, inp2, sf2, tmp_path, seed=1, faults=fault_profile(cfg2, ["lost_response"]))
    dups = [x for x in check_invariants(r) if "duplicate" in x]
    assert dups
    # and reconciliation, which ignores what the sender believes, finds exactly those
    f = reconcile(r.expected, r.finance.snapshot(), r.t_end, cfg2)
    assert Counter(x.kind for x in f) == {"duplicate": len(dups)}


def test_if_finance_ignores_keys_duplicate_delivery_gets_through_and_only_reconciliation_sees_it(env, tmp_path):
    cfg2 = load_config()
    cfg2["finance_stub"]["honors_idempotency_key"] = False
    crm2, inp2, sf2 = load_env(cfg2)
    r = run_pipeline(cfg2, crm2, inp2, sf2, tmp_path, seed=1, faults=fault_profile(cfg2, ["duplicate_delivery"]))
    v = check_invariants(r)
    dups = [x for x in v if "duplicate" in x]
    assert len(dups) == r.finance.stats["duplicate_delivered"] > 0       # one extra invoice per duplicated delivery
    assert any("totals" in x for x in v)                                   # invariant 3 breaks too
    f = reconcile(r.expected, r.finance.snapshot(), r.t_end, cfg2)
    assert Counter(x.kind for x in f) == {"duplicate": len(dups)}
