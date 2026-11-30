"""Exhaustive check inside pytest: thousands of generated quotes, engine vs independent oracle.

This runs the quicker grid. `python scripts/exhaustive_check.py` runs the full one.
"""

import copy

import pytest

from oracle import oracle_route
from quote_grid import different_fields, find_mismatches, generate_quotes
from routing import route_quote


@pytest.fixture(scope="module")
def quotes():
    return generate_quotes(full=False)


def test_engine_agrees_with_oracle_on_every_generated_quote(quotes, policy):
    mismatches, outcome_counts = find_mismatches(quotes, policy)
    assert len(quotes) > 20000
    assert set(outcome_counts) == {"auto_approved", "approval_required", "fix_and_resubmit", "deal_desk"}
    assert mismatches == [], f"{len(mismatches)} mismatches, first ones: {mismatches[:3]}"


def test_no_generated_quote_crashes_the_engine(quotes, policy):
    crashed = [quote["quote_id"] for quote in quotes if route_quote(quote, policy)["checks_failed"] == ["engine_error"]]
    assert crashed == []


# A check that never fails proves nothing. Each entry below changes one thing in a copy of
# the policy. The oracle still holds the real policy, so the grid must notice every change.
def _band_a_ends_at_20001(policy):
    policy["discount_matrix"][0]["max_annual_list"] = 20001


def _band_c_first_tier_is_6_percent(policy):
    policy["discount_matrix"][2]["tiers"][0]["max_discount_pct"] = 6


def _36_month_term_needs_nobody(policy):
    policy["term_rules"][6]["approver"] = "none"


def _net_31_needs_nobody(policy):
    policy["payment_terms"]["standard_max_days"] = 31


def _net_61_is_still_in_policy(policy):
    policy["payment_terms"]["extended_max_days"] = 61


def _monthly_bills_11_times_a_year(policy):
    policy["billings_per_year"]["monthly"] = 11


def _round_to_one_decimal(policy):
    policy["rounding_decimals"] = 1


WRONG_POLICIES = [_band_a_ends_at_20001, _band_c_first_tier_is_6_percent, _36_month_term_needs_nobody,
                  _net_31_needs_nobody, _net_61_is_still_in_policy, _monthly_bills_11_times_a_year,
                  _round_to_one_decimal]


@pytest.mark.parametrize("make_wrong", WRONG_POLICIES, ids=lambda change: change.__name__.strip("_"))
def test_grid_notices_a_wrong_policy(quotes, policy, make_wrong):
    wrong_policy = copy.deepcopy(policy)
    make_wrong(wrong_policy)
    assert any(different_fields(route_quote(quote, wrong_policy), oracle_route(quote)) for quote in quotes)
