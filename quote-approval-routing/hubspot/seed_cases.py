"""The seed cases: test quotes built from the policy file and the example files.

`build_cases(policy)` reads hubspot/seed_cases.yaml and returns one case per entry, each with an engine-format quote.
The numbers of the policy-edge cases come from the policy, not from the data file.
`case_properties(case)` turns a case into the raw HubSpot values that the seed step writes and the compare step expects.
No network. Used by step_seed.py, step_compare.py and the tests.
"""

import json
import math
from decimal import Decimal
from pathlib import Path

import yaml

from quote_mapping import quote_to_hubspot

HERE = Path(__file__).resolve().parent
CASES_PATH = HERE / "seed_cases.yaml"
EXAMPLES = HERE.parent / "examples" / "quotes"
PREFIX = "NB-TEST"
EXPIRY = "2027-12-31"           # the quote expiry the probes used; HubSpot accepted it


def quote_title(case_id):
    return f"{PREFIX} {case_id}"


def line_title(case_id, position, name):
    """The name of a seeded line. `position` counts from 1."""
    return f"{PREFIX} {case_id} / L{position} {name}"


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


def negative_price(quote):
    """True if any line has a negative unit price (a credit). HubSpot refuses it on create and on update."""
    return any(isinstance(line.get("unit_price"), (int, float)) and line["unit_price"] < 0
               for line in quote.get("line_items", []) if isinstance(line, dict))


def number(value):
    """A Decimal as an int when it is whole, else a float. str() of the result has no exponent for these sizes."""
    value = Decimal(value)
    return int(value) if value == value.to_integral_value() else float(value)


# --- Builders -------------------------------------------------------------------------------------

def platform(list_price, discount_pct=0, term=12, auto_renew=False):
    return {"name": "Platform", "kind": "recurring", "list_unit_price": number(list_price), "unit_price": number(list_price),
            "quantity": 1, "line_discount_pct": number(discount_pct), "billing_frequency": "annually",
            "term_months": term, "auto_renew": auto_renew}


def onboarding(price=0):
    return {"name": "Onboarding", "kind": "one_time", "list_unit_price": 2000, "unit_price": number(price), "quantity": 1}


def base_quote(policy, case, lines, **changes):
    """A quote in the policy currency on standard payment terms. Override any field with `changes`."""
    quote = {"quote_id": case["id"], "name": case["why"], "currency": policy["currency"],
             "payment_terms_days": policy["payment_terms"]["standard_max_days"], "quote_level_discount_pct": 0,
             "line_items": lines}
    quote.update(changes)
    return {k: v for k, v in quote.items() if v is not None}


def band_by_name(policy, name):
    return next(b for b in policy["discount_matrix"] if b["band"] == name)


def tier_approver(band, discount):
    """The approver a band names for a discount. Used only to choose test data, never as an expected value."""
    for tier in band["tiers"]:
        if Decimal(str(discount)) <= Decimal(str(tier["max_discount_pct"])):
            return tier["approver"]
    return band["above_tiers_approver"]


def mid_list(policy, name):
    """An annual list value in the middle of a band (twice the lower limit for the last band)."""
    bands = policy["discount_matrix"]
    index = next(i for i, b in enumerate(bands) if b["band"] == name)
    low = Decimal(str(bands[index - 1]["max_annual_list"])) if index else Decimal(0)
    high = bands[index]["max_annual_list"]
    return (low + Decimal(str(high))) / 2 if high is not None else low * 2


def differing_discount(policy, lower, upper):
    """The smallest whole discount that the two bands answer with different approvers."""
    for pct in range(1, 100):
        if tier_approver(lower, pct) != tier_approver(upper, pct):
            return pct
    raise ValueError("The two bands never differ")


def build_band_edge(policy, case):
    bands = policy["discount_matrix"]
    index = next(i for i, b in enumerate(bands) if b["band"] == case["band"])
    limit = Decimal(str(bands[index]["max_annual_list"]))
    discount = differing_discount(policy, bands[index], bands[index + 1])
    annual_list = limit if case["side"] == "at" else limit + Decimal("0.01")
    return base_quote(policy, case, [platform(annual_list, discount), onboarding()])


def build_tier_edge(policy, case):
    band = band_by_name(policy, case["band"])
    tier = band["tiers"][0 if case["boundary"] == "first" else -1]
    limit = Decimal(str(tier["max_discount_pct"]))
    discount = limit if case["side"] == "at" else limit + Decimal("0.01")
    return base_quote(policy, case, [platform(mid_list(policy, case["band"]), discount), onboarding()])


def standard_list(policy):
    """A list value in the second band, with no discount: the discount rule asks for nobody."""
    return mid_list(policy, policy["discount_matrix"][1]["band"])


def term_months(policy, case):
    row = policy["term_rules"][case["row"]]
    return row["from_months"] if case["edge"] == "from" else row["to_months"]


def build_term_edge(policy, case):
    line = platform(standard_list(policy), 0, term_months(policy, case), case.get("auto_renew", False))
    return base_quote(policy, case, [line, onboarding()])


def payment_days(policy, case):
    rules = policy["payment_terms"]
    limit = rules["standard_max_days"] if case["limit"] == "standard" else rules["extended_max_days"]
    return limit if case["side"] == "at" else limit + 1


def build_payment_edge(policy, case):
    return base_quote(policy, case, [platform(standard_list(policy)), onboarding()],
                      payment_terms_days=payment_days(policy, case))


def build_precheck(policy, case):
    price = standard_list(policy)
    check = case["check"]
    if check == "no_payment_terms":
        return base_quote(policy, case, [platform(price), onboarding()], payment_terms_days=None)
    if check == "line_without_term":
        line = platform(price)
        del line["term_months"]
        return base_quote(policy, case, [line, onboarding()])
    if check == "no_recurring_lines":
        return base_quote(policy, case, [onboarding()])
    if check == "no_list_price":
        line = platform(price)
        del line["list_unit_price"]
        return base_quote(policy, case, [line, onboarding()])
    if check == "credit_only":
        credit = {"name": "Credit", "kind": "recurring", "unit_price": -1000, "quantity": 1,
                  "billing_frequency": "annually", "term_months": 12, "auto_renew": False}
        return base_quote(policy, case, [credit])
    if check == "one_time_credit":
        second = policy["discount_matrix"][1]["tiers"][1]["max_discount_pct"]       # a credit worth a Sales Manager discount
        credit = {"name": "Onboarding credit", "kind": "one_time", "unit_price": -number(Decimal(str(price)) * Decimal(str(second)) / 100),
                  "quantity": 1}
        return base_quote(policy, case, [platform(price), credit])
    raise ValueError(f"Unknown pre-check {check}")


def build_rounding_probe(policy, case):
    """List 40,000, net 35,998: the effective discount is 10.005 percent, an exact half of the rounding step.

    The engine rounds half up and gets 10.01, which is over the 10 percent limit of the first tier in band B (Sales Manager).
    A floating point round_nearest could give 10.00 (nobody). This case is a probe: a difference is a finding, not a fault to fix.
    """
    line = platform(40000, 0)
    line["unit_price"] = 35998
    return base_quote(policy, case, [line, onboarding()])


def build_example(policy, case):
    quote = json.loads((EXAMPLES / case["file"]).read_text(encoding="utf-8"))
    quote["name"] = case["why"]
    quote["quote_id"] = case["id"]
    return quote


RECIPES = {"example": build_example, "band_edge": build_band_edge, "tier_edge": build_tier_edge,
           "term_edge": build_term_edge, "payment_edge": build_payment_edge, "precheck": build_precheck,
           "rounding_probe": build_rounding_probe}


def load_entries(path=CASES_PATH):
    return yaml.safe_load(path.read_text(encoding="utf-8"))["cases"]


def build_cases(policy, entries=None):
    """Return (cases, skipped). A case is the data-file entry plus its engine-format `quote`.

    A case that HubSpot cannot hold is left out and listed in `skipped` with the reason.
    """
    cases, skipped = [], []
    for entry in (entries if entries is not None else load_entries()):
        quote = RECIPES[entry["recipe"]](policy, entry)
        if not representable(quote):
            skipped.append((entry["id"], "HubSpot cannot hold these values"))
            continue
        if negative_price(quote):
            # Live result, 2026-12-01: POST and PATCH on a line item both refuse a negative price (INVALID_PRICE).
            skipped.append((entry["id"], "HubSpot refuses a negative line item price (credit)"))
            continue
        if not quote.get("currency"):
            skipped.append((entry["id"], "no currency"))      # a blank currency is never seeded
            continue
        cases.append({**entry, "quote": quote})
    return cases, skipped


def case_properties(case):
    """(quote properties, [line properties]) as raw HubSpot strings, with the seeded names and the currency set."""
    quote_props, line_props = quote_to_hubspot(case["quote"])
    quote_props["hs_title"] = quote_title(case["id"])
    quote_props["hs_expiration_date"] = EXPIRY
    lines = case["quote"].get("line_items", [])
    for position, (props, line) in enumerate(zip(line_props, lines), start=1):
        props["name"] = line_title(case["id"], position, line.get("name"))
    return quote_props, line_props
