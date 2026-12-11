import csv
import filecmp
from pathlib import Path

import pytest

from dqmon.config import load_config
from dqmon.gen_inputs import generate
from dqmon.rules import load_rules


@pytest.fixture(scope="session")
def gen(tmp_path_factory):
    cfg = load_config()
    base = tmp_path_factory.mktemp("gen")
    summary = generate(cfg, base / "in", base / "ans")
    return base, summary, cfg


def rows(p):
    return list(csv.DictReader(open(p, newline="", encoding="utf-8")))


def test_sizes(gen):
    base, s, _ = gen
    assert 1700 <= s["contacts"] <= 2000
    assert s["accounts"] >= 600
    assert len(rows(base / "in" / "crm_users.csv")) == 20


def test_same_seed_same_bytes(gen, tmp_path):
    base, _, cfg = gen
    generate(cfg, tmp_path / "in", tmp_path / "ans")
    for f in sorted((base / "in").glob("*.csv")) + sorted((base / "ans").glob("*.csv")):
        other = tmp_path / ("in" if f.parent.name == "in" else "ans") / f.name
        assert filecmp.cmp(f, other, shallow=False), f.name


def test_every_field_rule_is_planted(gen):
    base, _, _ = gen
    planted = {r["rule_id"] for r in rows(base / "ans" / "planted_problems.csv")}
    field_rules = {k for k, v in load_rules().items() if "DUP" not in k}
    assert field_rules <= planted


def test_every_duplicate_kind_is_planted(gen):
    base, _, _ = gen
    kinds = {r["kind"] for r in rows(base / "ans" / "duplicate_pairs.csv")}
    for k in ("suffix", "spacing", "typo", "same_domain", "same_name_city", "email_case", "two_emails",
              "lookalike_different_company", "natural_near_name"):
        assert k in kinds
    assert any(k.startswith("little_in_common") for k in kinds)


def test_lookalikes_are_different_countries(gen):
    base, _, _ = gen
    pairs = [p for p in rows(base / "ans" / "duplicate_pairs.csv") if p["kind"] == "lookalike_different_company"]
    assert len(pairs) == 3
    acc = {r["account_id"]: r for r in rows(base / "in" / "crm_accounts.csv")}
    import json
    for r in rows(base / "in" / "arrivals.csv"):
        if r["object"] == "account" and r["op"] == "create":
            acc[r["id"]] = json.loads(r["payload"])
    for p in pairs:
        a, b = acc[p["id_a"]], acc[p["id_b"]]
        assert a["country"] != b["country"] and p["is_duplicate"] == "false"
        assert a["domain"] != b["domain"]


def test_arrivals_cover_the_45_days(gen):
    base, _, cfg = gen
    days = {r["date"] for r in rows(base / "in" / "arrivals.csv")}
    assert min(days) >= cfg["start_date"].isoformat() and max(days) <= cfg["as_of_date"].isoformat()
    assert len(days) >= 40


def test_export_has_no_record_created_after_export_date(gen):
    base, _, cfg = gen
    for r in rows(base / "in" / "crm_accounts.csv") + rows(base / "in" / "crm_deals.csv"):
        assert r["created_date"] < cfg["start_date"].isoformat()


def test_one_user_inactive_at_start(gen):
    base, _, _ = gen
    inactive = [u for u in rows(base / "in" / "crm_users.csv") if u["active"] == "false"]
    assert [u["rep_id"] for u in inactive] == ["R09"]


def test_domains_use_the_reserved_example_tld(gen):
    base, _, _ = gen
    assert all(r["domain"].endswith(".example") or r["domain"] == "" for r in rows(base / "in" / "crm_accounts.csv"))
