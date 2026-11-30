"""Exact-text tests for the reasons an approver reads.

Every expected sentence below is typed in by hand. The approver labels are typed in too (not read
from the YAML), so a wrong label in a reason cannot slip through. A reason that names the wrong
approver sends the right quote to the right person with a note that tells them the wrong thing.
"""

import pytest

from helpers import make_line, make_quote, one_line_quote
from routing import route_quote


# --- One test per kind of reason ---------------------------------------------------------------

def test_discount_reason_text(policy):
    result = route_quote(one_line_quote(40000, 22), policy)
    assert result["reasons"] == ["Discount 22.00% on a 40,000 annual list value (band B) needs Sales Manager"]


def test_discount_reason_names_vp_sales_and_finance(policy):
    vp = route_quote(one_line_quote(40000, 30), policy)             # band B: above 25, up to 35
    finance = route_quote(one_line_quote(10000, 31), policy)        # band A: above 30
    assert vp["reasons"] == ["Discount 30.00% on a 40,000 annual list value (band B) needs VP Sales"]
    assert finance["reasons"] == ["Discount 31.00% on a 10,000 annual list value (band A) needs Finance"]


def test_percentage_is_shown_with_two_decimals_from_the_exact_value(policy):
    # 17,999 net on 20,000 list is 10.005%, which rounds half up to 10.01 (a float would risk 10.0).
    quote = make_quote(make_line(list_unit_price=20000, unit_price=17999))
    assert route_quote(quote, policy)["reasons"] == [
        "Discount 10.01% on a 20,000 annual list value (band A) needs Sales Manager"]
    quote = make_quote(make_line(list_unit_price=20000, unit_price=18000.01))   # 9.99995% rounds to 10.00
    assert route_quote(quote, policy)["reasons"][0].startswith("No approval needed: discount 10.00% ")


def test_term_reason_text_with_note(policy):
    result = route_quote(make_quote(make_line(term_months=36)), policy)
    assert result["reasons"] == ["36-month term needs VP Sales (long price lock)"]


def test_term_reason_text_for_pilot_and_over_36(policy):
    pilot = route_quote(make_quote(make_line(term_months=6)), policy)
    long_term = route_quote(make_quote(make_line(term_months=48)), policy)
    assert pilot["reasons"] == ["6-month term needs VP Sales (pilot term, shorter than 12 months)"]
    assert long_term["reasons"] == ["48-month term needs Finance (longer than 36 months)"]


def test_term_reason_text_without_note(policy):
    result = route_quote(make_quote(make_line(term_months=1, auto_renew=True)), policy)
    assert result["reasons"] == ["Month-to-month term needs Sales Manager"]


def test_payment_terms_reason_text(policy):
    result = route_quote(make_quote(payment_terms_days=45), policy)
    assert result["reasons"] == ["Net 45 payment terms need Finance"]


def test_no_approval_needed_reason_text(policy):
    result = route_quote(make_quote(), policy)
    assert result["reasons"] == ["No approval needed: discount 0.00% on a 40,000 annual list value "
                                 "(band B), 12-month term, Net 30"]


# --- Each reason names the approver its own rule asked for -----------------------------------------

def test_every_reason_names_its_own_rules_approver_when_the_rules_disagree(policy):
    # Discount asks Sales Manager, term asks VP Sales, payment terms ask Finance: three different labels.
    quote = one_line_quote(40000, 22, payment_terms_days=45)
    quote["line_items"][0]["term_months"] = 18
    result = route_quote(quote, policy)
    assert result["reasons"] == [
        "Discount 22.00% on a 40,000 annual list value (band B) needs Sales Manager",
        "18-month term needs VP Sales (non-standard term)",
        "Net 45 payment terms need Finance",
    ]


def test_two_rules_asking_for_the_same_approver_each_get_their_own_reason(policy):
    quote = one_line_quote(40000, 22)
    quote["line_items"][0]["term_months"] = 1
    quote["line_items"][0]["auto_renew"] = True            # month-to-month: Sales Manager
    result = route_quote(quote, policy)
    assert result["reasons"] == [
        "Discount 22.00% on a 40,000 annual list value (band B) needs Sales Manager",
        "Month-to-month term needs Sales Manager",
    ]


def test_the_discount_label_does_not_leak_into_the_payment_terms_reason(policy):
    # The reviewer's breakage: the payment terms reason naming the discount rule's approver.
    quote = one_line_quote(40000, 22, payment_terms_days=45)    # discount: Sales Manager, payment: Finance
    reasons = route_quote(quote, policy)["reasons"]
    assert reasons[1] == "Net 45 payment terms need Finance"
    assert "Sales Manager" not in reasons[1]


@pytest.mark.parametrize("filename", ["02_sales_manager_discount.json", "03_vp_sales_36_month_term.json",
                                      "04_finance_net_45.json", "05_finance_hidden_discount_and_credit.json",
                                      "06_sales_manager_month_to_month.json"])
def test_example_reasons_name_the_approver_that_is_routed_to(policy, filename):
    import json
    from test_scenarios import EXAMPLES
    labels = {"sales_manager": "Sales Manager", "vp_sales": "VP Sales", "finance": "Finance"}
    result = route_quote(json.loads((EXAMPLES / filename).read_text(encoding="utf-8")), policy)
    assert any(f"needs {labels[result['required_approver']]}" in r or f"need {labels[result['required_approver']]}" in r
               for r in result["reasons"])


# --- The grid-wide structural check must itself be able to fail ----------------------------------

def test_structural_check_flags_a_reason_with_the_wrong_label(policy):
    from quote_grid import reason_problems
    result = route_quote(one_line_quote(40000, 22, payment_terms_days=45), policy)
    assert reason_problems(result) == []
    result["reasons"][1] = "Net 45 payment terms need Sales Manager"
    assert len(reason_problems(result)) == 1
