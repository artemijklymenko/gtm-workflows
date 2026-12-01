"""Offline tests for the seed case list (hubspot/seed_cases.yaml and seed_cases.py). No HubSpot account is needed."""

import copy
import json
import re
from collections import Counter
from decimal import Decimal

import pytest

import seed_cases
from render_formulas import load_policy
from routing import route_quote


CREDIT_CASES = {"ex05-finance-hidden-discount-and-credit", "ex09-deal-desk-one-time-credit",
                "dd-credit-only-zero-list", "one-time-credit"}


@pytest.fixture(scope="module")
def policy():
    return load_policy()


@pytest.fixture(scope="module")
def cases(policy):
    built, skipped = seed_cases.build_cases(policy)
    assert {case_id for case_id, _ in skipped} == CREDIT_CASES      # HubSpot refuses a negative line item price
    assert all("negative" in reason for _, reason in skipped)
    return built


def outcome(case, policy):
    return route_quote(case["quote"], policy)


def test_the_case_list_is_the_expected_size_and_has_every_category(cases):
    counts = Counter(c["category"] for c in cases)
    assert 30 <= len(cases) <= 50
    assert counts == {"example": 7, "discount_band_edge": 4, "discount_tier_edge": 12, "term_edge": 12, "payment_edge": 4,
                      "precheck_fix": 2, "precheck_deal_desk": 2, "rounding_probe": 1}
    assert len(cases) == 44


def test_every_example_file_is_a_case(cases):
    files = {p.name for p in seed_cases.EXAMPLES.glob("*.json")}
    assert len(files) == 9
    seeded = {c["file"] for c in cases if c["category"] == "example"}
    assert len(seeded) == 7 and seeded < files                  # 05 and 09 hold a negative price and cannot be seeded
    assert {f for f in files - seeded} == {"05_finance_hidden_discount_and_credit.json", "09_deal_desk_one_time_credit.json"}


def test_ids_are_unique_plain_and_never_collide_with_probe_records(cases):
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    for case_id in ids:
        assert re.fullmatch(r"[A-Za-z0-9-]+", case_id)
        assert not case_id.lower().startswith("probe")
        assert seed_cases.quote_title(case_id).startswith("NB-TEST ")
    probe_titles = set()
    for number in (1, 2, 3, 4):
        run = json.load(open(seed_cases.HERE / "results" / f"probe_results_run{number}.json", encoding="utf-8"))
        for request in run["requests"]:
            body = request.get("body") or {}
            probe_titles |= {v for k, v in body.items() if k in ("hs_title", "name") and isinstance(v, str)}
    assert probe_titles, "the probe files were not read"
    for case in cases:
        quote_props, line_props = seed_cases.case_properties(case)
        names = {quote_props["hs_title"]} | {p["name"] for p in line_props}
        assert not names & probe_titles


def test_every_case_has_a_reason_a_currency_and_hubspot_can_hold_it(cases):
    for case in cases:
        assert case["why"]
        assert seed_cases.representable(case["quote"])
        quote_props, line_props = seed_cases.case_properties(case)
        assert quote_props["hs_currency"]                       # a blank currency is never seeded (NOTES.md)
        assert quote_props["hs_title"] == f"NB-TEST {case['id']}"
        assert all(p["name"].startswith(f"NB-TEST {case['id']} / L") for p in line_props)
        assert len({p["name"] for p in line_props}) == len(line_props)


def test_a_case_that_hubspot_cannot_hold_is_skipped_not_built(policy):
    entries = [{"id": "bad", "category": "example", "recipe": "precheck", "check": "no_payment_terms", "why": "x"}]
    built, skipped = seed_cases.build_cases(policy, entries)
    assert len(built) == 1 and skipped == []
    original = seed_cases.RECIPES["precheck"]
    seed_cases.RECIPES["precheck"] = lambda p, c: {"currency": "EUR", "line_items": [{"quantity": "10"}]}
    try:
        built, skipped = seed_cases.build_cases(policy, entries)
    finally:
        seed_cases.RECIPES["precheck"] = original
    assert built == [] and skipped[0][0] == "bad"


def test_each_edge_pair_sits_on_two_sides_of_a_real_edge(cases, policy):
    """At the limit and just over must not give the same approver. This is what makes the pair worth seeding."""
    by_id = {c["id"]: c for c in cases}
    ladder = policy["approver_ladder"]

    def approver(case_id):
        result = outcome(by_id[case_id], policy)
        return ladder.index(result["required_approver"]) if result["required_approver"] else None
    for band in "ABC":
        for boundary in ("first", "last"):
            assert approver(f"tier-{band}-{boundary}-at") < approver(f"tier-{band}-{boundary}-over"), (band, boundary)
    for band in "AB":
        assert approver(f"band-{band}-limit-at") != approver(f"band-{band}-limit-over")
    assert outcome(by_id["net-61"], policy)["outcome"] == "deal_desk"
    assert approver("net-30") < approver("net-31") == approver("net-60")
    assert outcome(by_id["term-01m-fixed"], policy)["outcome"] == "deal_desk"
    assert outcome(by_id["term-01m-autorenew"], policy)["outcome"] == "approval_required"


def test_the_prechecks_hit_the_check_they_are_named_for(cases, policy):
    by_id = {c["id"]: c for c in cases}
    expected = {"fix-no-payment-terms": ("fix_and_resubmit", "missing_payment_terms"),
                "fix-line-without-term": ("fix_and_resubmit", "missing_term"),
                "dd-no-recurring-lines": ("deal_desk", "no_recurring_lines"),
                "dd-no-list-price": ("deal_desk", "no_list_price")}
    for case_id, (wanted, check) in expected.items():
        result = outcome(by_id[case_id], policy)
        assert (result["outcome"], result["checks_failed"]) == (wanted, [check]), case_id
    # The two credit pre-checks cannot be seeded (HubSpot refuses a negative price) but the engine still answers them.
    for entry in seed_cases.load_entries():
        if entry["id"] in ("dd-credit-only-zero-list", "one-time-credit"):
            wanted, check = {"dd-credit-only-zero-list": ("deal_desk", "zero_annual_list"),
                             "one-time-credit": ("deal_desk", "one_time_credit")}[entry["id"]]
            result = route_quote(seed_cases.RECIPES[entry["recipe"]](policy, entry), policy)
            assert (result["outcome"], result["checks_failed"]) == (wanted, [check]), entry["id"]


def test_the_numbers_in_the_ids_match_the_policy(cases, policy):
    for case in cases:
        quote = case["quote"]
        if case["recipe"] == "term_edge":
            months = int(re.fullmatch(r"term-(\d+)m(-.*)?", case["id"]).group(1))
            assert quote["line_items"][0]["term_months"] == months, case["id"]
        if case["recipe"] == "payment_edge":
            assert quote["payment_terms_days"] == int(case["id"].removeprefix("net-")), case["id"]


def test_edge_numbers_follow_the_policy_when_the_policy_changes(policy):
    changed = copy.deepcopy(policy)
    changed["discount_matrix"][0]["tiers"][0]["max_discount_pct"] = 12
    changed["payment_terms"]["extended_max_days"] = 75
    changed["discount_matrix"][0]["max_annual_list"] = 25000
    built, _ = seed_cases.build_cases(changed)
    by_id = {c["id"]: c for c in built}
    assert by_id["tier-A-first-at"]["quote"]["line_items"][0]["line_discount_pct"] == 12
    assert by_id["tier-A-first-over"]["quote"]["line_items"][0]["line_discount_pct"] == 12.01
    assert by_id["net-60"]["quote"]["payment_terms_days"] == 75
    assert by_id["band-A-limit-over"]["quote"]["line_items"][0]["list_unit_price"] == 25000.01


def test_raw_values_are_plain_numbers_without_exponents(cases):
    for case in cases:
        quote_props, line_props = seed_cases.case_properties(case)
        for props in [quote_props] + line_props:
            for name, value in props.items():
                assert not re.fullmatch(r"-?[0-9.]+e[-+]?[0-9]+", value.lower()), (case["id"], name, value)


def test_the_rounding_probe_sits_on_an_exact_half_and_over_a_tier_limit(cases, policy):
    case = next(c for c in cases if c["id"] == "rounding-probe-exact-half")
    line = case["quote"]["line_items"][0]
    assert (line["list_unit_price"], line["unit_price"]) == (40000, 35998)
    assert Decimal(40000 - 35998) / Decimal(40000) * 100 == Decimal("10.005")
    result = outcome(case, policy)
    assert result["numbers"]["effective_discount_pct"] == 10.01          # the engine rounds half up
    assert result["required_approver"] == "sales_manager"                # 10.00 would need nobody: the probe changes the answer
