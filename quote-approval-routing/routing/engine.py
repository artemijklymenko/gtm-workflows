"""Quote approval routing for Nethbrook (a fictional B2B SaaS company).

Give `route_quote` one quote (a dictionary shaped like a CRM quote with line
items) and the policy (loaded from policy/approval_policy.yaml). It answers:
what happens to this quote, who must approve it, and why.

Read top to bottom: small helpers, the checks that run before routing, the
quote maths, the three rules, then `route_quote`, which ties them together.
The numbers and thresholds live in the YAML file; none are typed in here. The
structure of the rules (three rules, bands with tiers, the checks that run
first) is in this code, so adding a band or a new check is a code change.
"""

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

from .input_checks import is_number, looks_like_a_quote, malformed_values

DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[1] / "policy" / "approval_policy.yaml"


def load_policy(path=DEFAULT_POLICY_PATH):
    """Read the approval policy from the YAML file."""
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


# --- Small helpers ----------------------------------------------------------

def to_decimal(value):
    """Turn a quote number into an exact decimal, so the maths has no float noise."""
    return Decimal(str(value))


def round_half_up(value, policy):
    """Round to the policy's number of decimals. Halves go up: 10.005 becomes 10.01."""
    step = Decimal("0.1") ** policy["rounding_decimals"]
    return value.quantize(step, rounding=ROUND_HALF_UP)


def recurring_lines(quote):
    """The line items that count for the approval maths. One-time lines are left out."""
    return [line for line in quote.get("line_items", []) if line.get("kind") == "recurring"]


def one_time_credits(quote):
    """One-time lines with a negative unit price. Other one-time lines are ignored for approval."""
    return [line for line in quote.get("line_items", [])
            if line.get("kind") == "one_time" and is_credit(line)]


def is_credit(line):
    """A line with a negative unit price is a credit."""
    return is_number(line.get("unit_price")) and line["unit_price"] < 0


# --- Checks that run before routing -----------------------------------------
# Each function returns a list of (code, message) pairs. An empty list means fine.

def fix_and_resubmit_problems(quote):
    """Things the rep can fix. If any are found, the quote goes back to the rep."""
    problems = []
    if quote.get("payment_terms_days") is None:
        problems.append(("missing_payment_terms", "Add payment terms to the quote (for example Net 30)"))
    for line in recurring_lines(quote):
        if line.get("term_months") is None:
            problems.append(("missing_term", f"Add a contract term to recurring line '{line.get('name')}'"))
    quote_discount = quote.get("quote_level_discount_pct")
    if is_number(quote_discount) and quote_discount > 0:
        problems.append(("quote_level_discount", "Remove the quote-level discount and put the discount "
                         "on the line items, so the approval maths can see it"))
    return problems


def deal_desk_problems(quote, policy):
    """Things outside the policy. If any are found, a person in RevOps decides."""
    problems = []
    lines = recurring_lines(quote)
    if quote.get("currency") != policy["currency"]:
        problems.append(("currency_not_supported",
                         f"Currency is {quote.get('currency')}; the policy only covers {policy['currency']}"))
    if not lines:
        problems.append(("no_recurring_lines", "Quote has no recurring lines, so there is no annual value to route on"))
    # `lines and` keeps this safe when there are no recurring lines (the check above already flagged that).
    if lines and any(line.get("term_months") != lines[0].get("term_months") for line in lines):
        problems.append(("mixed_terms", "Recurring lines have different contract terms"))
    for line in lines:
        # `in (None, 0)` matches a missing list price and a list price of 0 (or 0.0). A credit needs none.
        if line.get("list_unit_price") in (None, 0) and not is_credit(line):
            problems.append(("no_list_price", f"Recurring line '{line.get('name')}' has no list price, "
                             "so its discount cannot be measured"))
    for line in one_time_credits(quote):
        problems.append(("one_time_credit", f"One-time line '{line.get('name')}' is a credit. A one-time credit "
                         "can hide a discount, so a person must look at it"))
    days = quote.get("payment_terms_days")
    longest = policy["payment_terms"]["extended_max_days"]
    if is_number(days) and days > longest:
        problems.append(("payment_terms_too_long", f"Net {days} payment terms are longer than Net {longest}"))
    for message in malformed_values(quote, list(policy["billings_per_year"]), policy["sanity_limits"]):
        problems.append(("malformed_input", message))
    return problems


# --- Quote maths ------------------------------------------------------------

def quote_numbers(quote, policy):
    """Add up the recurring lines. Returns (annual_list, annual_net, effective_discount_pct).

    Prices are per billing period, so each line is multiplied by its billings per year.
    A credit adds nothing to list and its negative amount to net (a line discount on a
    credit is ignored). The discount is None when there is no list value to measure against.
    """
    annual_list = Decimal(0)
    annual_net = Decimal(0)
    for line in recurring_lines(quote):
        units_per_year = to_decimal(line["quantity"]) * policy["billings_per_year"][line["billing_frequency"]]
        if is_credit(line):
            annual_net += to_decimal(line["unit_price"]) * units_per_year
        else:
            share_paid = 1 - to_decimal(line.get("line_discount_pct") or 0) / 100
            annual_list += to_decimal(line["list_unit_price"]) * units_per_year
            annual_net += to_decimal(line["unit_price"]) * units_per_year * share_paid
    annual_list = round_half_up(annual_list, policy)
    annual_net = round_half_up(annual_net, policy)
    if annual_list <= 0:
        return annual_list, annual_net, None
    discount_pct = round_half_up((annual_list - annual_net) / annual_list * 100, policy)
    return annual_list, annual_net, discount_pct


# --- The three rules --------------------------------------------------------

def band_for(annual_list, policy):
    """The first band whose upper limit covers this annual list value. The last band has no limit."""
    for band in policy["discount_matrix"]:
        if band["max_annual_list"] is None or annual_list <= to_decimal(band["max_annual_list"]):
            return band
    raise ValueError(f"No discount band fits an annual list value of {annual_list}; "
                     "the last band in the policy needs max_annual_list: null")


def discount_rule(annual_list, discount_pct, policy):
    """Rule 1: find the deal-size band, then the first discount tier that fits.

    Returns (band name, approver). Bands and tiers include their upper number.
    """
    band = band_for(annual_list, policy)
    for tier in band["tiers"]:
        if discount_pct <= to_decimal(tier["max_discount_pct"]):
            return band["band"], tier["approver"]
    return band["band"], band["above_tiers_approver"]


def term_rule(term_months, auto_renew, policy):
    """Rule 2: find the row of the term table that covers this term.

    Returns the row, or None when no row covers it (1 month without auto-renew).
    """
    for row in policy["term_rules"]:
        too_short = term_months < row["from_months"]
        too_long = row["to_months"] is not None and term_months > row["to_months"]
        missing_auto_renew = row.get("needs_auto_renew") and not auto_renew
        if not (too_short or too_long or missing_auto_renew):
            return row
    return None


def payment_terms_rule(days, policy):
    """Rule 3: standard payment terms need nobody, extended terms need Finance.

    Anything longer than the extended limit was already sent to deal desk.
    """
    rules = policy["payment_terms"]
    return "none" if days <= rules["standard_max_days"] else rules["extended_approver"]


# --- Putting it together ----------------------------------------------------

def result_before_rules(outcome, problems):
    """Result for a quote that never reached the rules (fix_and_resubmit or deal_desk)."""
    return {
        "outcome": outcome,
        "required_approver": None,
        "checks_failed": list(dict.fromkeys(code for code, _ in problems)),  # no repeats, order kept
        "reasons": [message for _, message in problems],
        "rule_results": None,
        "numbers": None,
    }


def build_reasons(numbers, annual_list, discount_pct, rule_results, term_note, policy):
    """Plain-English lines for the approver's notification: one per rule that needs approval.

    The amount and the percentage are shown from the exact decimals, not from the floats in `numbers`.
    """
    labels = policy["approver_labels"]
    discount = f"{discount_pct:.2f}%"                                  # 22.00% or 10.01%
    annual_list = f"{annual_list:,.2f}".removesuffix(".00")            # 40,000 or 20,000.01
    month_to_month = numbers["term_type"] == "month_to_month"
    term = "Month-to-month term" if month_to_month else f"{numbers['term_months']}-month term"
    days = numbers["payment_terms_days"]
    reasons = []
    if rule_results["discount"] != "none":
        reasons.append(f"Discount {discount} on a {annual_list} annual list value "
                       f"(band {numbers['band']}) needs {labels[rule_results['discount']]}")
    if rule_results["term"] != "none":
        reasons.append(f"{term} needs {labels[rule_results['term']]}" + (f" ({term_note})" if term_note else ""))
    if rule_results["payment_terms"] != "none":
        reasons.append(f"Net {days} payment terms need {labels[rule_results['payment_terms']]}")
    if not reasons:
        reasons.append(f"No approval needed: discount {discount} on a {annual_list} annual list value "
                       f"(band {numbers['band']}), {term.lower()}, Net {days}")
    return reasons


def route_quote(quote, policy):
    """Decide what happens to one quote.

    This never raises an error. If anything unexpected happens the quote goes to
    deal desk, because a quote we cannot evaluate must never be auto-approved.
    """
    try:
        return evaluate_quote(quote, policy)
    except Exception as error:
        return result_before_rules("deal_desk", [("engine_error", f"Quote could not be evaluated ({error})")])


def evaluate_quote(quote, policy):
    """The actual steps: pre-checks first, then the maths, then the three rules."""
    if not looks_like_a_quote(quote):
        return result_before_rules("deal_desk", [("malformed_input", "This is not a quote with a list of line items")])
    problems = fix_and_resubmit_problems(quote)
    if problems:
        return result_before_rules("fix_and_resubmit", problems)
    problems = deal_desk_problems(quote, policy)
    if problems:
        return result_before_rules("deal_desk", problems)

    lines = recurring_lines(quote)
    term_months = lines[0]["term_months"]  # the checks above made sure every line has the same term
    auto_renew = all(line.get("auto_renew") is True for line in lines)
    annual_list, annual_net, discount_pct = quote_numbers(quote, policy)
    term_row = term_rule(term_months, auto_renew, policy)
    unroutable = []        # problems found only once the numbers are known
    if discount_pct is None:
        unroutable.append(("zero_annual_list", "Annual list value is zero, so a discount cannot be measured"))
    if term_row is None:
        unroutable.append(("term_not_covered", f"A {term_months}-month term without auto-renew is not in the policy"))
    if unroutable:
        return result_before_rules("deal_desk", unroutable)

    band, discount_approver = discount_rule(annual_list, discount_pct, policy)
    rule_results = {
        "discount": discount_approver,
        "term": term_row["approver"],
        "payment_terms": payment_terms_rule(quote["payment_terms_days"], policy),
    }
    required = max(rule_results.values(), key=policy["approver_ladder"].index)  # highest on the ladder
    numbers = {
        "annual_list": float(annual_list),
        "annual_net": float(annual_net),
        "effective_discount_pct": float(discount_pct),
        "band": band,
        "term_months": term_months,
        "term_type": term_row["term_type"],
        "payment_terms_days": quote["payment_terms_days"],
    }
    return {
        "outcome": "auto_approved" if required == "none" else "approval_required",
        "required_approver": required,
        "checks_failed": [],
        "reasons": build_reasons(numbers, annual_list, discount_pct, rule_results, term_row.get("note"), policy),
        "rule_results": rule_results,
        "numbers": numbers,
    }
