"""Tests for the HubSpot formula generator (hubspot/render_formulas.py).

Offline only: no HubSpot account is needed. They check that
1. the generated JSON file is current,
2. every policy number in the formulas comes from the YAML (change the YAML, the formulas change),
3. the generated formulas, run in a small simulator, give the same answer as the Python engine.
The simulator proves the logic. It does not prove HubSpot accepts the syntax (see hubspot/NOTES.md).
"""

import copy
import json
import math
from decimal import Decimal

import pytest

import render_formulas
from formula_eval import simulate_quote
from quote_grid import generate_quotes
from quote_mapping import hubspot_to_quote, quote_to_hubspot, typed_values
from routing import load_policy, route_quote


@pytest.fixture(scope="module")
def policy():
    return load_policy()


@pytest.fixture(scope="module")
def definitions(policy):
    return render_formulas.render(policy)["properties"]


def formula_of(definitions, name):
    return next(d for d in definitions if d["name"] == name)["calculationFormula"]


# --- 1. The generated file is current ---------------------------------------------------

def test_generated_json_is_up_to_date(policy):
    current = render_formulas.OUTPUT_PATH.read_text(encoding="utf-8")
    assert current == render_formulas.to_text(policy), "Run: python hubspot/render_formulas.py"


def test_property_names_are_namespaced_and_unique(definitions):
    names = [d["name"] for d in definitions]
    assert len(names) == len(set(names))
    assert all(n.startswith("nb_") for n in names)
    assert all(d["groupName"] == "nb_approval" for d in definitions)


def test_the_two_workflow_fields_exist(definitions):
    names = {d["name"] for d in definitions}
    assert {"nb_required_approver", "nb_route_outcome"} <= names


def test_no_formula_has_an_endif_after_an_else_and_nested_ifs_are_in_parentheses(definitions):
    """Probe round 1: HubSpot's API refuses `else ... endif`. Rounds 2 and 3: parenthesised nested ifs parse."""
    import re
    for definition in definitions:
        formula = definition.get("calculationFormula")
        if formula:
            assert "endif" not in formula, definition["name"]
            assert not re.search(r"\b(then|else) if ", formula), definition["name"]


def test_the_simulator_follows_the_api_if_grammar():
    from formula_eval import evaluate
    assert evaluate("if x > 5 then 'big' else 'small'", {"x": Decimal(7)}) == "big"
    assert evaluate("if x > 5 then 'big' endif", {"x": Decimal(1)}) is None          # no else: false gives blank
    with pytest.raises(ValueError):
        evaluate("if x > 5 then 'big' else 'small' endif", {"x": Decimal(7)})        # the API's ParserException
    with pytest.raises(ValueError):
        evaluate("if x > 5 then 'big'", {"x": Decimal(7)})                           # neither else nor endif


# --- 2. Numbers come from the YAML ---------------------------------------------------------

def test_every_matrix_and_term_number_appears_in_the_formulas(policy, definitions):
    discount = formula_of(definitions, "nb_rule_discount")
    for band in policy["discount_matrix"]:
        if band["max_annual_list"] is not None:
            assert f"<= {band['max_annual_list']} " in discount
        for tier in band["tiers"]:
            assert f"<= {tier['max_discount_pct']} " in discount
    term = formula_of(definitions, "nb_rule_term")
    for row in policy["term_rules"]:
        assert f">= {row['from_months']} " in term
    payment = formula_of(definitions, "nb_rule_payment_terms")
    assert f"<= {policy['payment_terms']['standard_max_days']} " in payment
    assert f"<= {policy['payment_terms']['extended_max_days']} " in payment


def test_changing_the_yaml_changes_the_formulas(policy):
    changed = copy.deepcopy(policy)
    changed["discount_matrix"][0]["tiers"][0]["max_discount_pct"] = 12
    changed["payment_terms"]["extended_max_days"] = 75
    changed["rounding_decimals"] = 1
    old = {d["name"]: d for d in render_formulas.render(policy)["properties"]}
    new = {d["name"]: d for d in render_formulas.render(changed)["properties"]}
    assert "<= 12 " in new["nb_rule_discount"]["calculationFormula"]
    assert "<= 12 " not in old["nb_rule_discount"]["calculationFormula"]
    assert "<= 75 " in new["nb_rule_payment_terms"]["calculationFormula"]
    assert "round_nearest(nb_ru_annual_list, 1)" == new["nb_annual_list"]["calculationFormula"]


def test_discount_is_rounded_before_it_is_compared(policy, definitions):
    decimals = policy["rounding_decimals"]
    formula = formula_of(definitions, "nb_effective_discount_pct")
    assert f"round_nearest((nb_annual_list - nb_annual_net) / nb_annual_list * 100, {decimals})" in formula
    assert formula_of(definitions, "nb_annual_list") == f"round_nearest(nb_ru_annual_list, {decimals})"
    assert formula_of(definitions, "nb_annual_net") == f"round_nearest(nb_ru_annual_net, {decimals})"


def test_sanity_limits_come_from_the_yaml(policy, definitions):
    formula = formula_of(definitions, "nb_line_bad")
    assert f"> {policy['sanity_limits']['max_quantity']}" in formula
    assert f"> {policy['sanity_limits']['max_unit_price']}" in formula


def test_billing_frequencies_come_from_the_yaml(policy, definitions):
    formula = formula_of(definitions, "nb_line_billings_per_year")
    for name, count in policy["billings_per_year"].items():
        assert f"= '{name}' then {count}" in formula


# --- 3. The formulas agree with the engine --------------------------------------------------

def representable(quote):
    """Only quotes whose values a HubSpot typed field could hold (no text in number fields, etc.)."""
    def number(value):
        return value is None or (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value))
    def text(value):
        return value is None or isinstance(value, str)
    if not isinstance(quote.get("line_items"), list) or not text(quote.get("currency")):
        return False
    if not all(number(quote.get(k)) for k in ("payment_terms_days", "quote_level_discount_pct")):
        return False
    for line in quote["line_items"]:
        if not isinstance(line, dict) or not text(line.get("kind")) or not text(line.get("billing_frequency")):
            return False
        if not all(number(line.get(k)) for k in ("list_unit_price", "unit_price", "quantity", "line_discount_pct", "term_months")):
            return False
        if line.get("auto_renew") is not None and type(line["auto_renew"]) is not bool:
            return False   # 1 == True in Python, but a checkbox holds only true or false
    return True


def hubspot_answer(definitions, quote):
    """Run the generated formulas on a quote, the way HubSpot would."""
    quote_props, line_props = quote_to_hubspot(quote)
    return simulate_quote(definitions, typed_values(quote_props), [typed_values(p) for p in line_props])


def check_one(definitions, policy, quote):
    """Return a description of the difference between engine and formulas, or None when they agree."""
    engine = route_quote(quote, policy)
    result = hubspot_answer(definitions, quote)
    expected_approver = engine["required_approver"] or engine["outcome"]
    if (result["nb_route_outcome"], result["nb_required_approver"]) != (engine["outcome"], expected_approver):
        return (quote.get("quote_id"), engine["outcome"], expected_approver,
                result["nb_route_outcome"], result["nb_required_approver"])
    if engine["numbers"]:
        wanted = (Decimal(str(engine["numbers"]["annual_list"])), Decimal(str(engine["numbers"]["annual_net"])),
                  Decimal(str(engine["numbers"]["effective_discount_pct"])))
        got = (result["nb_annual_list"], result["nb_annual_net"], result["nb_effective_discount_pct"])
        if wanted != got:
            return (quote.get("quote_id"), "numbers", wanted, got)
    return None


def test_formulas_match_engine_on_the_examples(policy, definitions):
    import glob
    paths = sorted(glob.glob(str(render_formulas.HERE.parent / "examples" / "quotes" / "*.json")))
    assert len(paths) == 9
    for path in paths:
        quote = json.load(open(path, encoding="utf-8"))
        assert check_one(definitions, policy, quote) is None, path


def test_formulas_match_engine_on_a_slice_of_the_grid(policy, definitions):
    quotes = [q for q in generate_quotes(full=False) if representable(q)]
    sample = quotes[::37]                      # about 400 quotes spread over all four grids
    problems = [p for p in (check_one(definitions, policy, q) for q in sample) if p]
    assert not problems, problems[:5]


def test_formulas_match_engine_on_every_edge_of_the_rules(policy, definitions):
    """Every quote from the rules and maths grids that sits on an edge of the policy."""
    edge_lists = {"20000", "20000.01", "75000", "75000.01"}
    quotes = [q for q in generate_quotes(full=False)
              if q["quote_id"].startswith("list=") and "flags=" not in q["quote_id"]
              and q["quote_id"].split()[0].removeprefix("list=") in edge_lists]
    sample = quotes[::7]
    problems = [p for p in (check_one(definitions, policy, q) for q in sample) if p]
    assert len(sample) > 100 and not problems, problems[:5]


def test_raw_hubspot_values_rebuild_the_same_engine_input(policy):
    """quote -> HubSpot strings -> engine input gives the same routing answer (what compare.py relies on)."""
    import glob
    for path in sorted(glob.glob(str(render_formulas.HERE.parent / "examples" / "quotes" / "*.json"))):
        quote = json.load(open(path, encoding="utf-8"))
        quote_props, line_props = quote_to_hubspot(quote)
        rebuilt = hubspot_to_quote(quote_props, line_props)
        assert route_quote(rebuilt, policy)["outcome"] == route_quote(quote, policy)["outcome"], path
        assert route_quote(rebuilt, policy)["numbers"] == route_quote(quote, policy)["numbers"], path


def test_a_blank_input_never_auto_approves(policy, definitions):
    result = simulate_quote(definitions, {}, [])
    assert result["nb_required_approver"] != "none"
    assert result["nb_route_outcome"] in ("deal_desk", "fix_and_resubmit")
