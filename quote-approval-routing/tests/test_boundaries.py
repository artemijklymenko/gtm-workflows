"""Boundary tests: every band edge and every threshold, exactly at it, just below and just above.

The expected answers are typed in by hand from docs/policy.md. They do not come from
the YAML file or from the oracle, so this is a third, separate statement of the policy.
"""

import pytest

from helpers import make_line, make_quote, one_line_quote
from routing import route_quote

# (annual list value, discount %, expected approver from Rule 1)
DISCOUNT_CASES = [
    # Band A: up to and including 20,000
    (10000, 0, "none"), (10000, 9.99, "none"), (10000, 10, "none"), (10000, 10.01, "sales_manager"),
    (10000, 19.99, "sales_manager"), (10000, 20, "sales_manager"), (10000, 20.01, "vp_sales"),
    (10000, 29.99, "vp_sales"), (10000, 30, "vp_sales"), (10000, 30.01, "finance"), (10000, 100, "finance"),
    # Band B: above 20,000, up to and including 75,000
    (50000, 0, "none"), (50000, 9.99, "none"), (50000, 10, "none"), (50000, 10.01, "sales_manager"),
    (50000, 24.99, "sales_manager"), (50000, 25, "sales_manager"), (50000, 25.01, "vp_sales"),
    (50000, 34.99, "vp_sales"), (50000, 35, "vp_sales"), (50000, 35.01, "finance"), (50000, 100, "finance"),
    # Band C: above 75,000
    (100000, 0, "none"), (100000, 4.99, "none"), (100000, 5, "none"), (100000, 5.01, "sales_manager"),
    (100000, 14.99, "sales_manager"), (100000, 15, "sales_manager"), (100000, 15.01, "vp_sales"),
    (100000, 29.99, "vp_sales"), (100000, 30, "vp_sales"), (100000, 30.01, "finance"), (100000, 100, "finance"),
]


@pytest.mark.parametrize("annual_list, discount, expected", DISCOUNT_CASES)
def test_discount_thresholds(policy, annual_list, discount, expected):
    result = route_quote(one_line_quote(annual_list, discount), policy)
    assert result["numbers"]["effective_discount_pct"] == discount
    assert result["rule_results"]["discount"] == expected
    assert result["required_approver"] == expected


# (annual list value, expected band)
BAND_EDGE_CASES = [
    (0.01, "A"), (19999.99, "A"), (20000, "A"), (20000.01, "B"),
    (74999.99, "B"), (75000, "B"), (75000.01, "C"), (5000000, "C"),
]


@pytest.mark.parametrize("annual_list, expected_band", BAND_EDGE_CASES)
def test_band_edges(policy, annual_list, expected_band):
    result = route_quote(one_line_quote(annual_list, 0), policy)
    assert result["numbers"]["band"] == expected_band


# The same discount lands on a different approver on each side of a band edge.
# (annual list value, discount %, expected approver)
BAND_EDGE_CHANGES_THE_ANSWER = [
    (20000, 22, "vp_sales"),            # band A: above 20 needs VP Sales
    (20000.01, 22, "sales_manager"),    # band B: up to 25 needs Sales Manager
    (75000, 8, "none"),                 # band B: up to 10 needs nobody
    (75000.01, 8, "sales_manager"),     # band C: above 5 needs Sales Manager
    (75000, 32, "vp_sales"),            # band B: up to 35 needs VP Sales
    (75000.01, 32, "finance"),          # band C: above 30 needs Finance
]


@pytest.mark.parametrize("annual_list, discount, expected", BAND_EDGE_CHANGES_THE_ANSWER)
def test_band_edge_changes_the_approver(policy, annual_list, discount, expected):
    assert route_quote(one_line_quote(annual_list, discount), policy)["required_approver"] == expected


# (term in months, auto_renew, expected approver from Rule 2, expected term type)
TERM_CASES = [
    (1, True, "sales_manager", "month_to_month"),
    (2, False, "vp_sales", "short_fixed"), (6, False, "vp_sales", "short_fixed"), (11, False, "vp_sales", "short_fixed"),
    (12, False, "none", "standard"), (12, True, "none", "standard"),
    (13, False, "vp_sales", "non_standard"), (23, False, "vp_sales", "non_standard"),
    (24, False, "none", "standard"),
    (25, False, "vp_sales", "non_standard"), (35, False, "vp_sales", "non_standard"),
    (36, False, "vp_sales", "long_lock"),
    (37, False, "finance", "over_36"), (60, False, "finance", "over_36"), (120, True, "finance", "over_36"),
]


@pytest.mark.parametrize("term, auto_renew, expected, expected_type", TERM_CASES)
def test_term_thresholds(policy, term, auto_renew, expected, expected_type):
    result = route_quote(make_quote(make_line(term_months=term, auto_renew=auto_renew)), policy)
    assert result["rule_results"]["term"] == expected
    assert result["numbers"]["term_type"] == expected_type
    assert result["required_approver"] == expected


# (payment terms in days, expected outcome, expected approver)
PAYMENT_CASES = [
    (0, "auto_approved", "none"), (15, "auto_approved", "none"), (29, "auto_approved", "none"),
    (30, "auto_approved", "none"),
    (31, "approval_required", "finance"), (45, "approval_required", "finance"),
    (59, "approval_required", "finance"), (60, "approval_required", "finance"),
    (61, "deal_desk", None), (90, "deal_desk", None),
]


@pytest.mark.parametrize("days, expected_outcome, expected_approver", PAYMENT_CASES)
def test_payment_terms_thresholds(policy, days, expected_outcome, expected_approver):
    result = route_quote(make_quote(payment_terms_days=days), policy)
    assert result["outcome"] == expected_outcome
    assert result["required_approver"] == expected_approver


# --- The rounding rule ------------------------------------------------------
# Money and the discount % are rounded to 2 decimals, halves up, before any comparison.

# (net price on a 20,000 list price, expected rounded discount %, expected approver)
ROUNDING_CASES = [
    (17999.20, 10.0, "none"),              # 10.004% rounds down to 10.00: still inside "up to 10"
    (17999.00, 10.01, "sales_manager"),    # 10.005% is a half: rounds up to 10.01
    (17998.80, 10.01, "sales_manager"),    # 10.006% rounds up to 10.01
]


@pytest.mark.parametrize("net_price, expected_discount, expected", ROUNDING_CASES)
def test_discount_is_rounded_half_up_to_two_decimals(policy, net_price, expected_discount, expected):
    quote = make_quote(make_line(list_unit_price=20000, unit_price=net_price))
    result = route_quote(quote, policy)
    assert result["numbers"]["effective_discount_pct"] == expected_discount
    assert result["required_approver"] == expected


def test_annual_list_is_rounded_to_cents_before_picking_the_band(policy):
    just_under_half_a_cent = route_quote(one_line_quote(20000.004, 0), policy)
    half_a_cent = route_quote(one_line_quote(20000.005, 0), policy)
    assert just_under_half_a_cent["numbers"]["annual_list"] == 20000.0
    assert just_under_half_a_cent["numbers"]["band"] == "A"
    assert half_a_cent["numbers"]["annual_list"] == 20000.01
    assert half_a_cent["numbers"]["band"] == "B"


def test_exactly_ten_percent_stays_ten_percent(policy):
    # With ordinary computer decimals (floats) this quote works out at 10.000000000000007%,
    # which would wrongly tip it over the "up to 10" threshold. The engine uses exact decimals.
    quote = make_quote(
        make_line("Seats", list_unit_price=100, unit_price=100, quantity=10, line_discount_pct=10,
                  billing_frequency="monthly"),
        make_line("Platform fee", list_unit_price=7999, unit_price=7999, line_discount_pct=10),
    )
    result = route_quote(quote, policy)
    assert result["numbers"]["annual_list"] == 19999.0
    assert result["numbers"]["effective_discount_pct"] == 10.0
    assert result["outcome"] == "auto_approved"
