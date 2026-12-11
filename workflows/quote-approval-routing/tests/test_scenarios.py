"""Hand-written scenarios. Every expected answer here was worked out by hand from docs/policy.md."""

import json
from pathlib import Path

import pytest

from helpers import make_line, make_quote, one_line_quote
from routing import route_quote

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "quotes"


# --- The four outcomes ------------------------------------------------------

def test_standard_quote_is_auto_approved(policy):
    result = route_quote(make_quote(), policy)
    assert result["outcome"] == "auto_approved"
    assert result["required_approver"] == "none"
    assert result["rule_results"] == {"discount": "none", "term": "none", "payment_terms": "none"}
    assert result["reasons"] == ["No approval needed: discount 0.00% on a 40,000 annual list value (band B), "
                                 "12-month term, Net 30"]


def test_result_carries_numbers_rule_results_and_reasons(policy):
    quote = one_line_quote(40000, 22)
    quote["line_items"][0]["term_months"] = 36
    result = route_quote(quote, policy)
    assert result["outcome"] == "approval_required"
    assert result["required_approver"] == "vp_sales"
    assert result["rule_results"] == {"discount": "sales_manager", "term": "vp_sales", "payment_terms": "none"}
    assert result["numbers"] == {
        "annual_list": 40000.0, "annual_net": 31200.0, "effective_discount_pct": 22.0, "band": "B",
        "term_months": 36, "term_type": "long_lock", "payment_terms_days": 30,
    }
    assert result["reasons"] == [
        "Discount 22.00% on a 40,000 annual list value (band B) needs Sales Manager",
        "36-month term needs VP Sales (long price lock)",
    ]


def test_highest_approver_across_the_three_rules_wins(policy):
    quote = one_line_quote(40000, 22, payment_terms_days=45)   # discount: Sales Manager, Net 45: Finance
    quote["line_items"][0]["term_months"] = 18                 # non-standard term: VP Sales
    result = route_quote(quote, policy)
    assert result["required_approver"] == "finance"
    assert result["rule_results"] == {"discount": "sales_manager", "term": "vp_sales", "payment_terms": "finance"}
    assert len(result["reasons"]) == 3


def test_month_to_month_needs_sales_manager(policy):
    quote = make_quote(make_line(term_months=1, auto_renew=True))
    result = route_quote(quote, policy)
    assert result["required_approver"] == "sales_manager"
    assert result["reasons"] == ["Month-to-month term needs Sales Manager"]


# --- Quote maths ------------------------------------------------------------

def test_billing_frequency_turns_prices_into_annual_values(policy):
    quote = make_quote(
        make_line("Seats", list_unit_price=100, unit_price=100, quantity=10, billing_frequency="monthly"),      # 12,000
        make_line("Support", list_unit_price=500, unit_price=500, quantity=2, billing_frequency="quarterly"),   # 4,000
        make_line("Platform", list_unit_price=9000, unit_price=9000, quantity=1, billing_frequency="annually"),  # 9,000
    )
    assert route_quote(quote, policy)["numbers"]["annual_list"] == 25000.0


def test_lowered_unit_price_counts_as_discount_even_with_no_line_discount(policy):
    quote = make_quote(make_line(list_unit_price=40000, unit_price=30000, line_discount_pct=0))
    result = route_quote(quote, policy)
    assert result["numbers"]["effective_discount_pct"] == 25.0
    assert result["required_approver"] == "sales_manager"


def test_lowered_price_and_line_discount_stack(policy):
    quote = make_quote(make_line(list_unit_price=40000, unit_price=36000, line_discount_pct=20))   # pays 28,800
    result = route_quote(quote, policy)
    assert result["numbers"]["effective_discount_pct"] == 28.0
    assert result["required_approver"] == "vp_sales"


def test_credit_line_increases_the_discount_but_not_the_list_value(policy):
    quote = make_quote(
        make_line(list_unit_price=100000, unit_price=100000),
        {"name": "Loyalty credit", "kind": "recurring", "unit_price": -20000, "quantity": 1,
         "billing_frequency": "annually", "term_months": 12},
    )
    result = route_quote(quote, policy)
    assert result["numbers"]["annual_list"] == 100000.0
    assert result["numbers"]["annual_net"] == 80000.0
    assert result["numbers"]["effective_discount_pct"] == 20.0
    assert result["required_approver"] == "vp_sales"       # band C: above 15, up to 30


def test_monthly_credit_is_multiplied_by_twelve(policy):
    quote = make_quote(
        make_line(list_unit_price=1000, unit_price=1000, quantity=5, billing_frequency="monthly"),    # 60,000
        make_line("Credit", list_unit_price=None, unit_price=-500, billing_frequency="monthly"),      # -6,000
    )
    result = route_quote(quote, policy)
    assert result["numbers"]["annual_net"] == 54000.0
    assert result["numbers"]["effective_discount_pct"] == 10.0


def test_list_price_and_line_discount_on_a_credit_are_ignored(policy):
    quote = make_quote(
        make_line(list_unit_price=100000, unit_price=100000),
        make_line("Credit", list_unit_price=5000, unit_price=-20000, line_discount_pct=50),
    )
    result = route_quote(quote, policy)
    assert result["numbers"]["annual_list"] == 100000.0    # the credit's list price adds nothing
    assert result["numbers"]["annual_net"] == 80000.0      # the full credit counts, not half of it


def test_one_time_lines_are_ignored(policy):
    free_onboarding = {"name": "Onboarding", "kind": "one_time", "list_unit_price": 50000, "unit_price": 0, "quantity": 1}
    with_one_time = route_quote(make_quote(make_line(), free_onboarding), policy)
    without = route_quote(make_quote(make_line()), policy)
    assert with_one_time == without


def test_positive_and_free_one_time_lines_are_still_ignored(policy):
    lines = [{"name": "Setup", "kind": "one_time", "unit_price": 1500, "quantity": 1},
             {"name": "Free training", "kind": "one_time", "unit_price": 0, "quantity": 1}]
    assert route_quote(make_quote(make_line(), *lines), policy) == route_quote(make_quote(make_line()), policy)


def test_price_above_list_is_not_a_discount(policy):
    quote = make_quote(make_line(list_unit_price=40000, unit_price=44000))
    result = route_quote(quote, policy)
    assert result["numbers"]["effective_discount_pct"] == -10.0
    assert result["outcome"] == "auto_approved"


# --- Checks before routing: back to the rep ---------------------------------

def test_missing_payment_terms_goes_back_to_the_rep(policy):
    quote = make_quote()
    del quote["payment_terms_days"]
    result = route_quote(quote, policy)
    assert result["outcome"] == "fix_and_resubmit"
    assert result["checks_failed"] == ["missing_payment_terms"]
    assert result["required_approver"] is None


def test_recurring_line_without_term_goes_back_to_the_rep(policy):
    line = make_line("Premium support")
    del line["term_months"]
    result = route_quote(make_quote(make_line(), line), policy)
    assert result["outcome"] == "fix_and_resubmit"
    assert result["checks_failed"] == ["missing_term"]
    assert result["reasons"] == ["Add a contract term to recurring line 'Premium support'"]


def test_one_time_line_does_not_need_a_term(policy):
    setup = {"name": "Setup fee", "kind": "one_time", "list_unit_price": 1500, "unit_price": 1500, "quantity": 1}
    assert route_quote(make_quote(make_line(), setup), policy)["outcome"] == "auto_approved"


def test_quote_level_discount_goes_back_to_the_rep(policy):
    result = route_quote(make_quote(quote_level_discount_pct=5), policy)
    assert result["outcome"] == "fix_and_resubmit"
    assert result["checks_failed"] == ["quote_level_discount"]


def test_missing_quote_level_discount_means_zero(policy):
    quote = make_quote()
    del quote["quote_level_discount_pct"]
    assert route_quote(quote, policy)["outcome"] == "auto_approved"


def test_rep_is_told_everything_to_fix_in_one_go(policy):
    line = make_line()
    del line["term_months"]
    quote = make_quote(line, quote_level_discount_pct=5)
    del quote["payment_terms_days"]
    result = route_quote(quote, policy)
    assert result["checks_failed"] == ["missing_payment_terms", "missing_term", "quote_level_discount"]
    assert len(result["reasons"]) == 3


def test_fix_and_resubmit_comes_before_deal_desk(policy):
    quote = make_quote(currency="USD", payment_terms_days=90, quote_level_discount_pct=5)
    result = route_quote(quote, policy)
    assert result["outcome"] == "fix_and_resubmit"
    assert result["checks_failed"] == ["quote_level_discount"]


# --- Checks before routing: deal desk ---------------------------------------

def test_other_currency_goes_to_deal_desk(policy):
    result = route_quote(make_quote(currency="USD"), policy)
    assert result["outcome"] == "deal_desk"
    assert result["checks_failed"] == ["currency_not_supported"]
    assert result["required_approver"] is None


def test_quote_with_only_one_time_lines_goes_to_deal_desk(policy):
    setup = {"name": "Setup fee", "kind": "one_time", "list_unit_price": 1500, "unit_price": 1500, "quantity": 1}
    result = route_quote(make_quote(setup), policy)
    assert result["outcome"] == "deal_desk"
    assert result["checks_failed"] == ["no_recurring_lines"]


def test_quote_with_no_lines_goes_to_deal_desk(policy):
    quote = make_quote()
    quote["line_items"] = []
    assert route_quote(quote, policy)["checks_failed"] == ["no_recurring_lines"]


def test_mixed_terms_go_to_deal_desk(policy):
    quote = make_quote(make_line("Seats", term_months=12), make_line("Add-on", term_months=24))
    result = route_quote(quote, policy)
    assert result["outcome"] == "deal_desk"
    assert result["checks_failed"] == ["mixed_terms"]


@pytest.mark.parametrize("list_price", [None, 0])
def test_recurring_line_without_list_price_goes_to_deal_desk(policy, list_price):
    quote = make_quote(make_line(), make_line("Custom module", list_unit_price=list_price, unit_price=5000))
    result = route_quote(quote, policy)
    assert result["outcome"] == "deal_desk"
    assert result["checks_failed"] == ["no_list_price"]


def test_negative_one_time_line_goes_to_deal_desk(policy):
    # Without this rule the credit is ignored and a 20% discount on 40,000 is auto-approved.
    credit = {"name": "Onboarding credit", "kind": "one_time", "unit_price": -8000, "quantity": 1}
    result = route_quote(make_quote(make_line(), credit), policy)
    assert result["outcome"] == "deal_desk"
    assert result["required_approver"] is None
    assert result["checks_failed"] == ["one_time_credit"]
    assert result["reasons"] == ["One-time line 'Onboarding credit' is a credit. A one-time credit can hide "
                                 "a discount, so a person must look at it"]


def test_each_one_time_credit_is_named_but_the_check_is_listed_once(policy):
    credits = [{"name": f"Credit {n}", "kind": "one_time", "unit_price": -100, "quantity": 1} for n in (1, 2)]
    result = route_quote(make_quote(make_line(), *credits), policy)
    assert result["checks_failed"] == ["one_time_credit"]
    assert len(result["reasons"]) == 2


def test_one_time_credit_is_listed_with_the_other_deal_desk_problems(policy):
    credit = {"name": "Credit", "kind": "one_time", "unit_price": -100, "quantity": 1}
    result = route_quote(make_quote(make_line(), credit, currency="USD", payment_terms_days=90), policy)
    assert result["checks_failed"] == ["currency_not_supported", "one_time_credit", "payment_terms_too_long"]


def test_one_time_credit_does_not_hide_behind_the_fix_and_resubmit_check(policy):
    credit = {"name": "Credit", "kind": "one_time", "unit_price": -100, "quantity": 1}
    result = route_quote(make_quote(make_line(), credit, quote_level_discount_pct=5), policy)
    assert result["outcome"] == "fix_and_resubmit"       # the rep fixes first; deal desk sees it on resubmit


def test_free_line_without_list_price_goes_to_deal_desk(policy):
    quote = make_quote(make_line(), make_line("Free add-on", list_unit_price=None, unit_price=0))
    assert route_quote(quote, policy)["checks_failed"] == ["no_list_price"]


def test_payment_terms_longer_than_net_60_go_to_deal_desk(policy):
    result = route_quote(make_quote(payment_terms_days=90), policy)
    assert result["outcome"] == "deal_desk"
    assert result["checks_failed"] == ["payment_terms_too_long"]
    assert result["reasons"] == ["Net 90 payment terms are longer than Net 60"]


def test_deal_desk_sees_every_problem_at_once(policy):
    quote = make_quote(make_line(term_months=12), make_line("Add-on", term_months=24),
                       currency="GBP", payment_terms_days=75)
    result = route_quote(quote, policy)
    assert result["checks_failed"] == ["currency_not_supported", "mixed_terms", "payment_terms_too_long"]


def test_one_month_term_without_auto_renew_goes_to_deal_desk(policy):
    result = route_quote(make_quote(make_line(term_months=1, auto_renew=False)), policy)
    assert result["outcome"] == "deal_desk"
    assert result["checks_failed"] == ["term_not_covered"]


def test_month_to_month_needs_auto_renew_on_every_line(policy):
    quote = make_quote(make_line("Seats", term_months=1, auto_renew=True),
                       make_line("Add-on", term_months=1, auto_renew=False))
    assert route_quote(quote, policy)["checks_failed"] == ["term_not_covered"]


def test_quote_with_only_credits_goes_to_deal_desk(policy):
    quote = make_quote(make_line("Credit", list_unit_price=None, unit_price=-1000))
    result = route_quote(quote, policy)
    assert result["outcome"] == "deal_desk"
    assert result["checks_failed"] == ["zero_annual_list"]


# --- Malformed input is never approved --------------------------------------

BAD_QUOTES = {
    "not a quote at all": None,
    "text instead of a quote": "quote",
    "line_items is not a list": {"currency": "EUR", "payment_terms_days": 30, "line_items": "Seats"},
    "a line is not a dictionary": {"currency": "EUR", "payment_terms_days": 30, "line_items": ["Seats"]},
    "payment terms as text": make_quote(payment_terms_days="Net 30"),
    "negative payment terms": make_quote(payment_terms_days=-30),
    "payment terms with decimals": make_quote(payment_terms_days=30.5),
    "negative quote-level discount": make_quote(quote_level_discount_pct=-5),
    "unknown line kind": make_quote(make_line(), make_line("Usage", kind="usage")),
    "quantity as text": make_quote(make_line(quantity="10")),
    "zero quantity": make_quote(make_line(quantity=0)),
    "negative quantity": make_quote(make_line(quantity=-3)),
    "unit price missing": make_quote(make_line(unit_price=None)),
    "negative list price": make_quote(make_line(list_unit_price=-40000)),
    "line discount above 100": make_quote(make_line(line_discount_pct=120)),
    "negative line discount": make_quote(make_line(line_discount_pct=-10)),
    "unknown billing frequency": make_quote(make_line(billing_frequency="every_two_years")),
    "missing billing frequency": make_quote(make_line(billing_frequency=None)),
    "term with decimals": make_quote(make_line(term_months=12.5)),
    "term as text": make_quote(make_line(term_months="12")),
    "zero term": make_quote(make_line(term_months=0)),
    "term is a list": make_quote(make_line(term_months=[12])),
    "price is not a finite number": make_quote(make_line(unit_price=float("nan"))),
    "payment terms as a whole-number float (30.0)": make_quote(payment_terms_days=30.0),
    "term as a whole-number float (12.0)": make_quote(make_line(term_months=12.0)),
    "quantity above the limit": make_quote(make_line(quantity=1000001)),
    "quantity of 1e30": make_quote(make_line(quantity=1e30)),
    "unit price above the limit": make_quote(make_line(unit_price=10000001)),
    "unit price of 1e30": make_quote(make_line(unit_price=1e30)),
    "list price above the limit": make_quote(make_line(list_unit_price=10000001)),
    "credit larger than the limit": make_quote(make_line(), make_line("Credit", list_unit_price=None, unit_price=-10000001)),
    "quantity too big to be a float": make_quote(make_line(quantity=10 ** 400)),
}


@pytest.mark.parametrize("description", BAD_QUOTES)
def test_malformed_input_goes_to_deal_desk(policy, description):
    result = route_quote(BAD_QUOTES[description], policy)
    assert result["outcome"] == "deal_desk"
    assert result["checks_failed"] == ["malformed_input"]
    assert result["required_approver"] is None
    assert result["reasons"]


def test_values_exactly_on_the_sanity_limits_are_accepted(policy):
    line = make_line(quantity=1000000, list_unit_price=10000000, unit_price=10000000)
    result = route_quote(make_quote(line), policy)
    assert result["outcome"] == "auto_approved"
    assert result["numbers"]["annual_list"] == 1e13
    credit = make_line("Credit", list_unit_price=None, unit_price=-10000000)
    assert route_quote(make_quote(make_line(), credit), policy)["checks_failed"] == []


def test_a_policy_with_no_band_for_big_deals_fails_closed_instead_of_using_the_last_band(policy):
    import copy

    from routing.engine import band_for
    broken = copy.deepcopy(policy)
    broken["discount_matrix"][2]["max_annual_list"] = 100000     # the open-ended last band now has a limit
    with pytest.raises(ValueError, match="No discount band fits"):
        band_for(150000, broken)
    quote = make_quote(make_line(list_unit_price=150000, unit_price=150000))
    assert route_quote(quote, broken)["checks_failed"] == ["engine_error"]
    assert route_quote(quote, policy)["numbers"]["band"] == "C"


def test_unexpected_error_inside_the_engine_goes_to_deal_desk():
    broken_policy = {}     # no rules at all: the engine cannot evaluate anything
    result = route_quote(make_quote(), broken_policy)
    assert result["outcome"] == "deal_desk"
    assert result["checks_failed"] == ["engine_error"]


# --- The example files ------------------------------------------------------

EXPECTED_FOR_EXAMPLES = {
    "01_auto_approved_standard.json": ("auto_approved", "none"),
    "02_sales_manager_discount.json": ("approval_required", "sales_manager"),
    "03_vp_sales_36_month_term.json": ("approval_required", "vp_sales"),
    "04_finance_net_45.json": ("approval_required", "finance"),
    "05_finance_hidden_discount_and_credit.json": ("approval_required", "finance"),
    "06_sales_manager_month_to_month.json": ("approval_required", "sales_manager"),
    "07_fix_and_resubmit_quote_level_discount.json": ("fix_and_resubmit", None),
    "08_deal_desk_usd_mixed_terms.json": ("deal_desk", None),
    "09_deal_desk_one_time_credit.json": ("deal_desk", None),
}


def test_every_example_file_has_an_expected_answer():
    assert sorted(path.name for path in EXAMPLES.glob("*.json")) == sorted(EXPECTED_FOR_EXAMPLES)


@pytest.mark.parametrize("filename", EXPECTED_FOR_EXAMPLES)
def test_example_file_routes_as_documented(policy, filename):
    quote = json.loads((EXAMPLES / filename).read_text(encoding="utf-8"))
    result = route_quote(quote, policy)
    assert (result["outcome"], result["required_approver"]) == EXPECTED_FOR_EXAMPLES[filename]


# --- The policy file itself -------------------------------------------------

def test_term_table_covers_every_term_exactly_once(policy):
    for months in range(1, 121):
        rows = [row for row in policy["term_rules"]
                if row["from_months"] <= months and (row["to_months"] is None or months <= row["to_months"])]
        assert len(rows) == 1, f"{months} months is covered by {len(rows)} rows"


def test_every_approver_in_the_policy_is_on_the_ladder(policy):
    ladder = policy["approver_ladder"]
    assert ladder == ["none", "sales_manager", "vp_sales", "finance"]
    used = [policy["payment_terms"]["extended_approver"]]
    used += [row["approver"] for row in policy["term_rules"]]
    for band in policy["discount_matrix"]:
        used += [tier["approver"] for tier in band["tiers"]] + [band["above_tiers_approver"]]
    assert set(used) <= set(ladder)
    assert set(policy["approver_labels"]) == set(ladder)
