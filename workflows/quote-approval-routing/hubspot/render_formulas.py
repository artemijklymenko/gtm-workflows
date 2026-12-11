"""Turn policy/approval_policy.yaml into HubSpot property definitions.

No number in the formulas is typed by hand: every band, tier, term row, payment
limit, billing frequency, sanity limit and the rounding step is read from the YAML.
To change a number, edit the YAML and run this script again. The structure of the
formulas (which rules and checks exist) is in this script, so a new check is a code change:

    python workflows/quote-approval-routing/hubspot/render_formulas.py            # rewrite the JSON
    python workflows/quote-approval-routing/hubspot/render_formulas.py --check    # fail if the JSON is stale

The output is a list of property definitions in the order they must be created
(inputs, line calculations, rollups, quote calculations). It is written to
generated/property_definitions.json.

Formula dialect: HubSpot's API grammar (bare property names, string(x), bool(x),
if ... then ... elseif ... else ..., with no endif after an else). See NOTES.md.
"""

import json
import sys
from decimal import Decimal
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
POLICY_PATH = HERE.parent / "policy" / "approval_policy.yaml"
OUTPUT_PATH = HERE / "generated" / "property_definitions.json"
GROUP = "nb_approval"

# Where each raw input lives in HubSpot. "native" fields already exist in every portal;
# the others are custom nb_ inputs that step 3 creates. Step 1 (discovery) confirms or
# changes this table. Everything below reads names from here, so a change is one edit.
LINE_INPUTS = {
    "kind": {"name": "nb_line_kind", "native": False},
    "list_unit_price": {"name": "nb_list_unit_price", "native": False},
    "unit_price": {"name": "price", "native": True},
    "quantity": {"name": "quantity", "native": True},
    "line_discount_pct": {"name": "hs_discount_percentage", "native": True},
    "billing_frequency": {"name": "recurringbillingfrequency", "native": True},
    "term_months": {"name": "nb_term_months", "native": False},
    "auto_renew": {"name": "nb_auto_renew", "native": False},
}
QUOTE_INPUTS = {
    "currency": {"name": "hs_currency", "native": True},
    "payment_terms_days": {"name": "nb_payment_terms_days", "native": False},
    "quote_level_discount_pct": {"name": "nb_quote_discount_pct", "native": False},
}
NO_TERM_YET = 1000000   # stands in for "no term" on lines that must not lower the quote's minimum term


def load_policy(path=POLICY_PATH):
    """Read the policy YAML."""
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


# --- Small formula-building helpers ------------------------------------------

def num(value):
    """Write a policy number the way a formula wants it: 20000, 7.5."""
    text = format(Decimal(str(value)).normalize(), "f")
    return text


def quoted(text):
    """A string literal."""
    return f"'{text}'"


def group(expression):
    """Put an `if` expression in parentheses, so a following `else` can only belong to the outer `if`."""
    return f"({expression})" if expression.lstrip().startswith("if ") else expression


def if_chain(pairs, otherwise):
    """Build `if c1 then v1 elseif c2 then v2 else otherwise` from (condition, value) pairs.

    The API grammar has no `endif` after an `else` (the probe showed a ParserException). A value that is
    itself an `if` is put in parentheses.
    """
    parts = []
    for index, (condition, value) in enumerate(pairs):
        parts.append(f"{'if' if index == 0 else 'elseif'} {condition} then {group(value)}")
    return " ".join(parts) + f" else {group(otherwise)}"


def any_of(conditions):
    return " or ".join(conditions)


# Blank rules, read from the live account (NOTES.md, probe rounds 2 to 4): a blank in a comparison blanks the
# whole `if`, `and` and `or` read left to right, and `is_present` on text or a checkbox needs string() or bool().
# A bare name reads as a number, so a calculated text property read in another formula needs string() too.
# So every comparison on a possibly blank value is written behind its own is_present check, or the value is
# wrapped so a blank becomes an explicit default.

def blank_to(name, default):
    """A number property, or `default` when it is blank. Written in parentheses."""
    return f"(if is_present({name}) then {name} else {default})"


def text_is(source, value):
    """True only when a text property is present and equals value. Never blank. `source` is string(name)."""
    return f"is_present({source}) and {source} = {quoted(value)}"


def positive(name):
    """True only when a number property is present and above 0. Never blank."""
    return f"is_present({name}) and {name} > 0"


def prop(name, label, kind, **extra):
    """One property definition. kind is input, calculated or rollup."""
    definition = {"name": name, "label": label, "kind": kind, "groupName": GROUP, "objectType": extra.pop("object"),
                  "type": extra.pop("type", "number"), "fieldType": extra.pop("fieldType", "number")}
    if kind == "calculated":
        definition["fieldType"] = "calculation_equation"
    definition.update(extra)
    return definition


def calc(object_type, name, label, formula, type_="number", description=""):
    """A calculated property."""
    return prop(name, label, "calculated", object=object_type, type=type_, calculationFormula=formula,
                description=description)


def rollup(name, label, source, function, description=""):
    """A rollup of a line item property onto the quote. The API may not support creating these."""
    return prop(name, label, "rollup", object="quotes", description=description,
                rollup={"source_object": "line_items", "source_property": source, "function": function})


# --- Inputs -------------------------------------------------------------------

def input_properties(policy):
    """The custom input fields (native ones already exist). Select options come from the YAML."""
    frequencies = list(policy["billings_per_year"])
    return [
        prop(LINE_INPUTS["kind"]["name"], "NB line kind", "input", object="line_items", type="enumeration",
             fieldType="select", options=["recurring", "one_time"],
             description="recurring counts for approval; one_time is ignored unless its price is negative"),
        prop(LINE_INPUTS["list_unit_price"]["name"], "NB list unit price", "input", object="line_items",
             description="List price per billing period. Stored apart because reps can edit the unit price"),
        prop(LINE_INPUTS["term_months"]["name"], "NB term (months)", "input", object="line_items"),
        prop(LINE_INPUTS["auto_renew"]["name"], "NB auto-renew", "input", object="line_items", type="bool",
             fieldType="booleancheckbox"),
        prop(QUOTE_INPUTS["payment_terms_days"]["name"], "NB payment terms (days)", "input", object="quotes",
             description="30 means Net 30"),
        prop(QUOTE_INPUTS["quote_level_discount_pct"]["name"], "NB quote-level discount (%)", "input",
             object="quotes", description="Any value above 0 sends the quote back to the rep"),
    ], frequencies


# --- Line item calculations ---------------------------------------------------

def line_properties(policy):
    """Calculated fields on each line item. One-time lines produce zeros so they never count."""
    i = {key: value["name"] for key, value in LINE_INPUTS.items()}
    kind, freq = f"string({i['kind']})", f"string({i['billing_frequency']})"
    unit, qty, list_price = i["unit_price"], i["quantity"], i["list_unit_price"]
    disc, term, auto = i["line_discount_pct"], i["term_months"], f"bool({i['auto_renew']})"
    recurring = "nb_line_is_recurring = 1"
    frequencies = list(policy["billings_per_year"])
    max_quantity = num(policy["sanity_limits"]["max_quantity"])
    max_price = num(policy["sanity_limits"]["max_unit_price"])

    bad_values = any_of([
        f"not is_present({unit})",
        f"not is_present({qty})",
        f"{qty} <= 0",
        f"{qty} > {max_quantity}",
        f"({unit} > {max_price} or 0 - {unit} > {max_price})",
        f"(is_present({list_price}) and {list_price} > {max_price})",
        f"(is_present({list_price}) and {list_price} < 0)",
        f"(is_present({disc}) and ({disc} < 0 or {disc} > 100))",
        "nb_line_billings_per_year = 0",
        f"(is_present({term}) and ({term} < 1 or round_down({term}, 0) != {term}))",
    ])
    kind_known = f"is_present({kind}) and ({kind} = 'recurring' or {kind} = 'one_time')"
    auto_on = f"is_present({auto}) and {auto}"            # auto is bool(name); blank gives blank, so guard it

    return [
        calc("line_items", "nb_line_is_recurring", "NB line is recurring",
             f"if {text_is(kind, 'recurring')} then 1 else 0"),
        calc("line_items", "nb_line_is_credit", "NB line is credit",
             f"if {recurring} and is_present({unit}) and {unit} < 0 then 1 else 0",
             description="A recurring line with a negative unit price"),
        calc("line_items", "nb_line_one_time_credit", "NB one-time line is a credit",
             f"if {text_is(kind, 'one_time')} and is_present({unit}) and {unit} < 0 then 1 else 0",
             description="A one-time line with a negative unit price. The quote goes to deal desk"),
        calc("line_items", "nb_line_billings_per_year", "NB billings per year",
             if_chain([(f"not is_present({freq})", "0")]
                      + [(f"{freq} = {quoted(name)}", num(policy["billings_per_year"][name])) for name in frequencies], "0"),
             description="0 means the billing frequency is not one the policy knows"),
        calc("line_items", "nb_line_discount_used", "NB line discount used (%)",
             f"if is_present({disc}) then {disc} else 0"),
        calc("line_items", "nb_line_bad", "NB line unreadable",
             f"if not ({kind_known}) then 1 elseif {recurring} and ({bad_values}) then 1 else 0",
             description="1 when a value cannot be worked with. The quote goes to deal desk"),
        calc("line_items", "nb_line_missing_term", "NB line missing term",
             f"if {recurring} and not is_present({term}) then 1 else 0"),
        calc("line_items", "nb_line_no_list_price", "NB line without list price",
             f"if {recurring} and nb_line_is_credit = 0 and (not is_present({list_price}) or {list_price} = 0) "
             "then 1 else 0"),
        calc("line_items", "nb_line_no_autorenew", "NB line not auto-renewing",
             f"if {recurring} and not ({auto_on}) then 1 else 0"),
        calc("line_items", "nb_line_term_hi", "NB line term (for max)",
             f"if {recurring} and is_present({term}) then {term} else 0"),
        calc("line_items", "nb_line_term_lo", "NB line term (for min)",
             f"if {recurring} and is_present({term}) then {term} else {NO_TERM_YET}"),
        calc("line_items", "nb_line_annual_list", "NB line annual list value",
             f"if {recurring} and nb_line_is_credit = 0 and is_present({list_price}) and is_present({qty}) "
             f"then {list_price} * {qty} * nb_line_billings_per_year else 0",
             description="List price x quantity x billings per year. Credits add nothing"),
        calc("line_items", "nb_line_annual_net", "NB line annual net value",
             f"if {recurring} and is_present({unit}) and is_present({qty}) then "
             f"(if nb_line_is_credit = 1 then {unit} * {qty} * nb_line_billings_per_year "
             f"else {unit} * {qty} * nb_line_billings_per_year * (1 - nb_line_discount_used / 100)) "
             "else 0",
             description="Unit price x quantity x billings per year, less the line discount. A credit's own discount is ignored"),
    ]


def rollup_properties():
    """Sums, minimums and maximums of the line fields, onto the quote. No filters are needed."""
    return [
        rollup("nb_ru_annual_list", "NB annual list (raw)", "nb_line_annual_list", "sum"),
        rollup("nb_ru_annual_net", "NB annual net (raw)", "nb_line_annual_net", "sum"),
        rollup("nb_ru_recurring_lines", "NB recurring lines", "nb_line_is_recurring", "sum"),
        rollup("nb_ru_bad_lines", "NB unreadable lines", "nb_line_bad", "sum"),
        rollup("nb_ru_missing_term_lines", "NB lines missing a term", "nb_line_missing_term", "sum"),
        rollup("nb_ru_no_list_price_lines", "NB lines without list price", "nb_line_no_list_price", "sum"),
        rollup("nb_ru_no_autorenew_lines", "NB lines not auto-renewing", "nb_line_no_autorenew", "sum"),
        rollup("nb_ru_one_time_credit_lines", "NB one-time credit lines", "nb_line_one_time_credit", "sum"),
        rollup("nb_ru_term_max", "NB longest term", "nb_line_term_hi", "max"),
        rollup("nb_ru_term_min", "NB shortest term", "nb_line_term_lo", "min"),
    ]


# --- Quote calculations -------------------------------------------------------

def discount_formula(policy):
    """Rule 1: pick the band from annual list, then the first tier the discount fits in."""
    bands = []
    for band in policy["discount_matrix"]:
        tiers = [(f"nb_effective_discount_pct <= {num(tier['max_discount_pct'])}", quoted(tier["approver"]))
                 for tier in band["tiers"]]
        inner = if_chain(tiers, quoted(band["above_tiers_approver"]))
        limit = band["max_annual_list"]
        bands.append((None if limit is None else f"nb_annual_list <= {num(limit)}", inner))
    *limited, last = bands
    return if_chain(limited, last[1])


def term_formula(policy):
    """Rule 2: the first term row that covers the longest term. 'uncovered' goes to deal desk."""
    pairs = []
    for row in policy["term_rules"]:
        longest = blank_to("nb_ru_term_max", 0)
        tests = [f"{longest} >= {num(row['from_months'])}"]
        if row["to_months"] is not None:
            tests.append(f"{longest} <= {num(row['to_months'])}")
        if row.get("needs_auto_renew"):
            tests.append(f"{blank_to('nb_ru_no_autorenew_lines', 0)} = 0")
        pairs.append((" and ".join(tests), quoted(row["approver"])))
    return if_chain(pairs, "'uncovered'")


def payment_formula(policy):
    """Rule 3: standard terms need nobody, extended terms need the named approver."""
    days = QUOTE_INPUTS["payment_terms_days"]["name"]
    rules = policy["payment_terms"]
    inner = if_chain([(f"{days} <= {num(rules['standard_max_days'])}", "'none'"),
                      (f"{days} <= {num(rules['extended_max_days'])}", quoted(rules["extended_approver"]))],
                     "'too_long'")
    return f"if is_present({days}) then {group(inner)} else 'missing'"


def rank_formula(source, policy):
    """Turn an approver name into its place on the ladder. Anything unknown ranks highest (fail closed)."""
    ladder = policy["approver_ladder"]
    pairs = [(f"string({source}) = {quoted(name)}", str(index)) for index, name in enumerate(ladder)]
    return if_chain(pairs, str(len(ladder) - 1))


def fix_message_formula(policy):
    """One readable message for the rep, listing every fix that applies (all 8 combinations)."""
    messages = {
        "nb_fix_no_payment_terms": "Add payment terms to the quote (for example Net 30). ",
        "nb_fix_missing_term": "Add a contract term to every recurring line. ",
        "nb_fix_quote_discount": "Remove the quote-level discount and put it on the line items. ",
    }
    flags = list(messages)
    pairs = []
    for mask in range(1, 2 ** len(flags)):
        chosen = [flag for index, flag in enumerate(flags) if mask >> index & 1]
        condition = " and ".join(f"{flag} = {1 if flag in chosen else 0}" for flag in flags)
        pairs.append((condition, quoted("".join(messages[flag] for flag in chosen).strip())))
    return if_chain(pairs, "''")


def quote_properties(policy):
    """Calculated fields on the quote, ending in nb_required_approver and nb_route_outcome."""
    q = {key: value["name"] for key, value in QUOTE_INPUTS.items()}
    days, quote_discount, currency = q["payment_terms_days"], q["quote_level_discount_pct"], q["currency"]
    decimals = policy["rounding_decimals"]
    ladder = policy["approver_ladder"]
    top = len(ladder) - 1
    longest = num(policy["payment_terms"]["extended_max_days"])

    readable = " and ".join([
        "is_present(nb_ru_annual_list)", "is_present(nb_ru_annual_net)", "is_present(nb_ru_bad_lines)",
        "is_present(nb_ru_term_max)", "is_present(nb_ru_term_min)", "is_present(nb_ru_no_autorenew_lines)",
        "is_present(nb_ru_no_list_price_lines)", "is_present(nb_ru_one_time_credit_lines)",
        "is_present(nb_ru_missing_term_lines)", "nb_ru_bad_lines = 0",
        f"not (is_present({days}) and ({days} < 0 or round_down({days}, 0) != {days}))",
        f"not (is_present({quote_discount}) and {quote_discount} < 0)",
    ])
    by_rank = if_chain([(f"nb_required_rank = {index}", quoted(name)) for index, name in enumerate(ladder)],
                       "'deal_desk'")
    fix_total = "nb_fix_total > 0"

    return [
        calc("quotes", "nb_annual_list", "NB annual list value",
             f"round_nearest({blank_to('nb_ru_annual_list', 0)}, {decimals})",
             description="Rounded before any comparison. A blank rollup counts as 0 here; nb_dd_unreadable still catches it"),
        calc("quotes", "nb_annual_net", "NB annual net value", f"round_nearest({blank_to('nb_ru_annual_net', 0)}, {decimals})"),
        calc("quotes", "nb_effective_discount_pct", "NB effective discount (%)",
             f"if nb_annual_list > 0 then round_nearest((nb_annual_list - nb_annual_net) / nb_annual_list * 100, "
             f"{decimals}) else 0", description="Calculated from the rounded totals, then rounded"),
        calc("quotes", "nb_rule_discount", "NB rule 1: discount", discount_formula(policy), "string"),
        calc("quotes", "nb_rule_term", "NB rule 2: contract term", term_formula(policy), "string"),
        calc("quotes", "nb_rule_payment_terms", "NB rule 3: payment terms", payment_formula(policy), "string"),
        calc("quotes", "nb_rank_discount", "NB rank: discount", rank_formula("nb_rule_discount", policy)),
        calc("quotes", "nb_rank_term", "NB rank: term", rank_formula("nb_rule_term", policy)),
        calc("quotes", "nb_rank_payment_terms", "NB rank: payment terms", rank_formula("nb_rule_payment_terms", policy)),
        calc("quotes", "nb_required_rank", "NB required rank",
             "max(nb_rank_discount, nb_rank_term, nb_rank_payment_terms)",
             description="Highest approver any rule names"),
        calc("quotes", "nb_fix_no_payment_terms", "NB fix: no payment terms",
             f"if is_present({days}) then 0 else 1"),
        calc("quotes", "nb_fix_missing_term", "NB fix: line without term",
             f"if {positive('nb_ru_missing_term_lines')} then 1 else 0"),
        calc("quotes", "nb_fix_quote_discount", "NB fix: quote-level discount",
             f"if is_present({quote_discount}) and {quote_discount} > 0 then 1 else 0"),
        calc("quotes", "nb_fix_total", "NB fix: total",
             "nb_fix_no_payment_terms + nb_fix_missing_term + nb_fix_quote_discount"),
        calc("quotes", "nb_fix_messages", "NB fix: message to rep", fix_message_formula(policy), "string"),
        calc("quotes", "nb_dd_currency", "NB deal desk: currency",
             f"if {text_is(f'string({currency})', policy['currency'])} then 0 else 1"),
        calc("quotes", "nb_dd_no_recurring", "NB deal desk: no recurring lines",
             f"if {positive('nb_ru_recurring_lines')} then 0 else 1"),
        calc("quotes", "nb_dd_mixed_terms", "NB deal desk: mixed terms",
             "if is_present(nb_ru_term_max) and is_present(nb_ru_term_min) and nb_ru_term_max = nb_ru_term_min "
             "then 0 else 1"),
        calc("quotes", "nb_dd_no_list_price", "NB deal desk: line without list price",
             f"if {positive('nb_ru_no_list_price_lines')} then 1 else 0"),
        calc("quotes", "nb_dd_one_time_credit", "NB deal desk: one-time credit",
             f"if {positive('nb_ru_one_time_credit_lines')} then 1 else 0"),
        calc("quotes", "nb_dd_payment_too_long", "NB deal desk: payment terms too long",
             f"if is_present({days}) and {days} > {longest} then 1 else 0"),
        calc("quotes", "nb_dd_zero_list", "NB deal desk: no annual list value",
             "if nb_annual_list > 0 then 0 else 1"),
        calc("quotes", "nb_dd_term_not_covered", "NB deal desk: term not in policy",
             "if string(nb_rule_term) = 'uncovered' then 1 else 0"),
        calc("quotes", "nb_dd_unreadable", "NB deal desk: unreadable or blank input",
             f"if {readable} then 0 else 1",
             description="Safety net: any blank rollup or unreadable value counts"),
        calc("quotes", "nb_dd_total", "NB deal desk: total",
             "nb_dd_currency + nb_dd_no_recurring + nb_dd_mixed_terms + nb_dd_no_list_price + "
             "nb_dd_one_time_credit + nb_dd_payment_too_long + nb_dd_zero_list + nb_dd_term_not_covered + nb_dd_unreadable"),
        calc("quotes", "nb_required_approver", "Required approver",
             f"if {fix_total} then 'fix_and_resubmit' elseif nb_dd_total = 0 and is_present(nb_required_rank) "
             f"then {group(by_rank)} else 'deal_desk'", "string",
             description="The one field the approval workflow branches on"),
        calc("quotes", "nb_route_outcome", "Route outcome",
             f"if {fix_total} then 'fix_and_resubmit' elseif nb_dd_total = 0 and is_present(nb_required_rank) "
             "then (if nb_required_rank = 0 then 'auto_approved' else 'approval_required') "
             "else 'deal_desk'", "string"),
    ]


def render(policy):
    """Every property definition, in creation order, as a JSON-ready dictionary."""
    inputs, frequencies = input_properties(policy)
    properties = inputs + line_properties(policy) + rollup_properties() + quote_properties(policy)
    return {
        "generated_from": "policy/approval_policy.yaml",
        "do_not_edit": "Run render_formulas.py to regenerate this file",
        "group": {"name": GROUP, "label": "NB approval"},
        "inputs": {"line_items": LINE_INPUTS, "quotes": QUOTE_INPUTS, "billing_frequencies": frequencies},
        "properties": properties,
    }


def to_text(policy):
    """The exact text of the JSON file."""
    return json.dumps(render(policy), indent=2) + "\n"


def main():
    text = to_text(load_policy())
    if "--check" in sys.argv:
        current = OUTPUT_PATH.read_text(encoding="utf-8") if OUTPUT_PATH.exists() else ""
        if current != text:
            print("generated/property_definitions.json is out of date. Run render_formulas.py.")
            sys.exit(1)
        print("generated/property_definitions.json is up to date.")
        return
    OUTPUT_PATH.parent.mkdir(exist_ok=True)
    OUTPUT_PATH.write_text(text, encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH.relative_to(HERE.parent.parent.parent)}")


if __name__ == "__main__":
    main()
