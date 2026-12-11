"""Chaos tests: the whole pipeline under each fault alone and under all together, several seeds, at the stress rates in config, run twice:
against a finance stand-in that honors idempotency keys and against one that ignores them.

Invariants (see d2ilib.simulate.check_invariants for the exact list per mode):
  1. Every deal is in one named place. A deal that passed the gate has every invoice once in finance, or the missing ones in a named queue.
  2. Honoring keys: no finance invoice appears twice. Ignoring keys: the sender created no key twice, and the extras are exactly the duplicate
     deliveries, which are exactly what reconciliation reports.
  3. For deals with all invoices in finance, finance equals the schedule built from the quote (checked here against the oracle, not the builder).
  4. No item goes past its attempt limit without being dead-lettered.

Only the second run (keys ignored) exercises the sender's own duplicate defense. With keys honored, the stand-in hides a missing lookup.
"""
from collections import Counter
from decimal import Decimal

import oracle
import pytest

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
HONOR = [True, False]
HONOR_IDS = ["keys_honored", "keys_ignored"]


@pytest.fixture(scope="module")
def env():
    return (CFG,) + load_env(CFG)


def chaos(env, tmp_path, profile, seed, honors):
    cfg, crm, inp, sf = env
    return run_pipeline(cfg, crm, inp, sf, tmp_path, seed=seed, faults=fault_profile(cfg, profile), honors=honors)


def oracle_net(res, deal_id):
    q = res.store.quote(res.recs[deal_id].keys[0].split(":")[1])
    lines = res.store.lines(q["quote_id"])
    return oracle.exact_deal_net(lines, int(q["term_months"]), q["quote_level_discount_pct"]), len(lines)


@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
@pytest.mark.parametrize("profile", PROFILES, ids=IDS)
@pytest.mark.parametrize("seed", SEEDS)
def test_invariants_hold(env, tmp_path, profile, seed, honors):
    r = chaos(env, tmp_path, profile, seed, honors)
    assert r.finance.honors is honors
    assert check_invariants(r) == []
    # the faults really fired, so the pass is not vacuous
    for name in profile:
        assert r.finance.stats[FIRED[name]] > 0, name
    if "outage" in profile:
        assert r.sender.stats["dead_lettered"] > 0         # the outage ran items out of attempts, so the dead-letter path was used
    # finance equals the schedule built from the quote, against the independent oracle (first invoice per key)
    snap = r.finance.snapshot()
    invoiced = [d for d in r.recs if deal_state(r, d) == "invoiced"]
    assert invoiced
    for d in invoiced:
        exact, n = oracle_net(r, d)
        first = {}
        for i in snap:
            if i["deal_id"] == d:
                first.setdefault(i["idempotency_key"], i)
        got = sum((D(i["net"]) for i in first.values()), Decimal(0))
        assert abs(Decimal(exact.numerator) / Decimal(exact.denominator) - got) <= Decimal("0.005") * n, d
    for d in invoiced:
        assert all(r.sender.items[k].state == "sent" for k in r.recs[d].keys)
    # what duplicates there are
    logs = [r.finance.creations(k) for k in r.sender.items]
    assert all(x.count("request") <= 1 for x in logs)                  # the sender never created a key twice
    extras = sum(x.count("duplicate_delivery") for x in logs)
    if honors:
        assert Counter(i["idempotency_key"] for i in snap).most_common(1)[0][1] == 1
    else:
        assert len(snap) - len({i["idempotency_key"] for i in snap}) == extras
        if "duplicate_delivery" in profile:
            assert extras > 0


@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
@pytest.mark.parametrize("seed", SEEDS)
def test_all_faults_reconciliation_reports_exactly_the_duplicate_deliveries_and_the_named_queues(env, tmp_path, seed, honors):
    r = chaos(env, tmp_path, FAULT_NAMES, seed, honors)
    f = reconcile(r.expected, r.finance.snapshot(), r.t_end, CFG, r.sender.queue_states())
    assert {x.kind for x in f} <= {"missing", "duplicate"}
    assert all(x.queue_state == "dead_rejected" for x in f if x.kind == "missing")      # every gap is a named queue waiting for a person
    assert sum(1 for x in f if x.kind == "missing") == sum(1 for i in r.sender.items.values() if i.state == "dead")
    extras = sum(r.finance.creations(k).count("duplicate_delivery") for k in r.sender.items)
    assert sum(int(x.detail.split()[0]) - 1 for x in f if x.kind == "duplicate") == (0 if honors else extras)


def test_the_two_worst_seeds_still_hold_when_the_worker_is_also_stopped_for_a_week(env, tmp_path):
    from datetime import timedelta
    cfg, crm, inp, sf = env
    start = cfg["chaos"]["outage"]["start"]
    for honors in HONOR:
        for seed in (3, 6):
            r = run_pipeline(cfg, crm, inp, sf, tmp_path, seed=seed, faults=fault_profile(cfg, FAULT_NAMES), honors=honors,
                             worker_down=[(start - timedelta(days=2), start + timedelta(days=5))])
            assert check_invariants(r) == []


# ---- the suite has teeth: the reviewer's two mutations must make it fail ----

def blind_attempt(real):
    def blind(self, item, now):
        item.ambiguous = False         # the mutation: forget the lookup rule and resend without looking
        return real(self, item, now)
    return blind


def never_dead_letter(self, item, now, why):
    item.attempts += 1                  # the mutation: retries without limit, so nothing ever reaches the dead-letter queue
    item.last_error = why
    item.next_at = now + self.backoff(min(item.attempts, 30))


@pytest.mark.parametrize("profile", [["lost_response"], FAULT_NAMES], ids=["lost_response", "all"])
@pytest.mark.parametrize("seed", SEEDS)
def test_mutation_no_lookup_after_an_ambiguous_result_fails_the_suite_when_finance_ignores_keys(env, tmp_path, monkeypatch, profile, seed):
    monkeypatch.setattr(Sender, "_attempt", blind_attempt(Sender._attempt))
    r = chaos(env, tmp_path, profile, seed, honors=False)
    bad = check_invariants(r)
    assert any("sender created key" in x for x in bad), bad
    f = reconcile(r.expected, r.finance.snapshot(), r.t_end, CFG)
    assert any(x.kind == "duplicate" for x in f)               # reconciliation, which ignores what the sender believes, sees them


def test_mutation_no_lookup_is_hidden_when_finance_honors_keys(env, tmp_path, monkeypatch):
    """The stand-in's own key handling masks the mutation. This is why the second run exists, and why the README limits what the first run proves."""
    monkeypatch.setattr(Sender, "_attempt", blind_attempt(Sender._attempt))
    for seed in SEEDS:
        assert check_invariants(chaos(env, tmp_path, ["lost_response"], seed, honors=True)) == []


@pytest.mark.parametrize("honors", HONOR, ids=HONOR_IDS)
@pytest.mark.parametrize("profile", [["outage"], FAULT_NAMES], ids=["outage", "all"])
@pytest.mark.parametrize("seed", SEEDS)
def test_mutation_never_dead_lettering_fails_the_suite(env, tmp_path, monkeypatch, profile, seed, honors):
    monkeypatch.setattr(Sender, "_fail", never_dead_letter)
    r = chaos(env, tmp_path, profile, seed, honors)
    bad = check_invariants(r)
    assert any("not dead-lettered" in x for x in bad), bad
    assert r.sender.stats["dead_lettered"] == 0                # and the fired-check in test_invariants_hold would fail too


def test_without_the_lookup_and_with_keys_ignored_reconciliation_finds_exactly_the_duplicates(env, tmp_path, monkeypatch):
    monkeypatch.setattr(Sender, "_attempt", blind_attempt(Sender._attempt))
    r = chaos(env, tmp_path, ["lost_response"], 1, honors=False)
    dups = [x for x in check_invariants(r) if "sender created key" in x]
    assert dups
    f = reconcile(r.expected, r.finance.snapshot(), r.t_end, CFG)
    assert Counter(x.kind for x in f) == {"duplicate": len(dups)}


def test_if_finance_ignores_keys_duplicate_delivery_gets_through_and_only_reconciliation_sees_it(env, tmp_path):
    r = chaos(env, tmp_path, ["duplicate_delivery"], 1, honors=False)
    logs = [r.finance.creations(k) for k in r.sender.items]
    extras = sum(x.count("duplicate_delivery") for x in logs)
    assert extras == r.finance.stats["duplicate_delivered"] > 0       # one extra invoice per duplicated delivery
    assert all(x.count("request") <= 1 for x in logs)                  # none of them from the sender
    assert check_invariants(r) == []                                   # the invariants for this case hold: the extras are exactly the delivered duplicates
    f = reconcile(r.expected, r.finance.snapshot(), r.t_end, CFG)
    assert Counter(x.kind for x in f) == {"duplicate": extras}
