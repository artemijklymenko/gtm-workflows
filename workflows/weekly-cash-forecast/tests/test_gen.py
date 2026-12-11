import csv
from collections import Counter
from decimal import Decimal

import pytest

from cashcast import gen, ledger, util


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    cfg = util.load_config()
    base = tmp_path_factory.mktemp("gen")
    stats = gen.generate(cfg, base / "inputs", base / "answer")
    return cfg, base, stats


def rows(path):
    return list(csv.DictReader(open(path)))


def test_generator_is_deterministic(made, tmp_path):
    cfg, base, _ = made
    gen.generate(cfg, tmp_path / "inputs", tmp_path / "answer")
    for name in ("invoices.csv", "payments.csv", "contracts.csv", "disputes.csv", "write_offs.csv"):
        assert (tmp_path / "inputs" / name).read_bytes() == (base / "inputs" / name).read_bytes()
    assert (tmp_path / "answer/payer_profiles.csv").read_bytes() == (base / "answer/payer_profiles.csv").read_bytes()


def test_committed_inputs_match_a_fresh_generation(made):
    _, base, _ = made
    for name in ("invoices.csv", "payments.csv", "contracts.csv"):
        assert (util.BUILD / "inputs" / name).read_bytes() == (base / "inputs" / name).read_bytes()


def test_a_different_seed_gives_a_different_ledger(made, tmp_path):
    cfg, base, _ = made
    cfg2 = dict(cfg, seed=cfg["seed"] + 1)
    gen.generate(cfg2, tmp_path / "i", tmp_path / "a")
    assert (tmp_path / "i/payments.csv").read_bytes() != (base / "inputs/payments.csv").read_bytes()


def test_one_contract_per_customer_and_known_customers(made):
    _, base, _ = made
    c = rows(base / "inputs/contracts.csv")
    cust = {r["customer_id"] for r in rows(util.ROOT / "data/out/customers.csv")}
    assert {r["customer_id"] for r in c} == cust and len(c) == len(cust)


def test_no_row_on_or_after_as_of(made):
    cfg, base, _ = made
    as_of = cfg["as_of"].isoformat()
    assert all(r["issue_date"] < as_of for r in rows(base / "inputs/invoices.csv"))
    assert all(r["payment_date"] < as_of for r in rows(base / "inputs/payments.csv"))
    assert all(r["opened_date"] < as_of for r in rows(base / "inputs/disputes.csv"))


def test_ledger_loads_clean_and_reconciles(made):
    cfg, base, _ = made
    L = ledger.load_ledger(base / "inputs")
    assert L.quarantine == []
    r = ledger.reconcile(L.snapshot(cfg["as_of"]))
    assert r["collected"] + r["open"] + r["written_off"] == r["issued"]


def test_every_invoice_once_and_ids_unique(made):
    _, base, _ = made
    ids = [r["invoice_id"] for r in rows(base / "inputs/invoices.csv")]
    assert len(ids) == len(set(ids))
    pids = [r["payment_id"] for r in rows(base / "inputs/payments.csv")]
    assert len(pids) == len(set(pids))


def test_planted_behaviours_are_all_present(made):
    _, base, _ = made
    prof = Counter(r["profile"] for r in rows(base / "answer/payer_profiles.csv"))
    assert set(prof) == {"early", "typical", "chronic", "deteriorating"}
    assert any(r["partial_payer"] == "true" for r in rows(base / "answer/payer_profiles.csv"))
    assert len(rows(base / "answer/disputed_invoices.csv")) >= 5


def test_deterioration_is_tied_to_declining_health(made):
    _, base, _ = made
    p = [r for r in rows(base / "answer/payer_profiles.csv") if int(r["invoices"]) >= 4]
    det = [r for r in p if r["profile"] == "deteriorating"]
    assert det and sum(r["declining_health"] == "true" for r in det) / len(det) > 0.5
    assert any(r["declining_health"] == "false" for r in p if r["profile"] == "deteriorating") or len(det) < 8
    assert any(r["declining_health"] == "true" and r["profile"] != "deteriorating" for r in p)


def test_churned_customers_leave_a_final_invoice_unpaid(made):
    cfg, base, _ = made
    L = ledger.load_ledger(base / "inputs")
    snap = L.snapshot(cfg["as_of"])
    churned = [r["customer_id"] for r in rows(util.ROOT / "data/out/customers.csv") if r["status"] == "churned"]
    unpaid = 0
    for cid in churned:
        invs = L.by_customer[cid]
        if invs:
            last = snap[invs[-1].invoice_id]
            unpaid += last.paid == 0
    assert unpaid >= len(churned) - 2


def test_invoice_amounts_follow_billing_frequency(made):
    _, base, _ = made
    c = {r["customer_id"]: r for r in rows(base / "inputs/contracts.csv")}
    for r in rows(base / "inputs/invoices.csv")[:200]:
        k = c[r["customer_id"]]
        share = {"annually": 12, "quarterly": 3, "monthly": 1}[k["billing_frequency"]]
        if r["kind"] == "initial":
            assert Decimal(r["amount_eur"]) == util.cents(Decimal(k["annual_amount_eur"]) * share / 12)
