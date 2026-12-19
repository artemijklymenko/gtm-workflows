"""Input hygiene: is this quote data something the engine can safely do maths on?

Nothing in this file is approval policy. It only spots values that are missing
the right shape (text where a number should be, a negative quantity, an unknown
billing frequency) or are absurdly large (above the policy's sanity limits). The engine sends any quote with such a value to deal desk.
"""

import math


def is_number(value):
    """True for a real, finite number. Text, blanks and True/False do not count."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isinstance(value, int) or math.isfinite(value)   # a huge whole number is finite, and math.isfinite cannot take it


def is_whole_number(value):
    """True for 12. False for 12.5, the text "12" or a blank."""
    return isinstance(value, int) and not isinstance(value, bool)


def looks_like_a_quote(quote):
    """A quote must be a dictionary whose line_items (if any) is a list of dictionaries."""
    if not isinstance(quote, dict):
        return False
    lines = quote.get("line_items", [])
    return isinstance(lines, list) and all(isinstance(line, dict) for line in lines)


def malformed_values(quote, billing_frequencies, limits):
    """Return one plain-English message per value the engine cannot work with.

    `limits` holds the policy's sanity limits: max_quantity and max_unit_price.
    """
    max_quantity, max_price = limits["max_quantity"], limits["max_unit_price"]
    found = []
    days = quote.get("payment_terms_days")
    if not is_whole_number(days) or days < 0:
        found.append("payment_terms_days must be a whole number of days, 0 or more")
    quote_discount = quote.get("quote_level_discount_pct")
    if quote_discount is not None and (not is_number(quote_discount) or quote_discount < 0):
        found.append("quote_level_discount_pct must be a number, 0 or more")

    for line in quote.get("line_items", []):
        name = f"Line '{line.get('name')}'"
        if line.get("kind") not in ("recurring", "one_time"):
            found.append(f"{name}: kind must be recurring or one_time")
        if line.get("kind") != "recurring":
            continue  # one-time lines are ignored for approval, so their numbers are not checked

        list_price = line.get("list_unit_price")
        line_discount = line.get("line_discount_pct")
        unit_price = line.get("unit_price")
        if not is_number(unit_price) or abs(unit_price) > max_price:
            found.append(f"{name}: unit_price must be a number, at most {max_price:,} in size")
        if not is_number(line.get("quantity")) or not 0 < line["quantity"] <= max_quantity:
            found.append(f"{name}: quantity must be a number above 0, at most {max_quantity:,}")
        if list_price is not None and (not is_number(list_price) or not 0 <= list_price <= max_price):
            found.append(f"{name}: list_unit_price must be a number from 0 to {max_price:,}")
        if line_discount is not None and (not is_number(line_discount) or not 0 <= line_discount <= 100):
            found.append(f"{name}: line_discount_pct must be between 0 and 100")
        if line.get("billing_frequency") not in billing_frequencies:
            found.append(f"{name}: billing_frequency must be one of {', '.join(billing_frequencies)}")
        if not is_whole_number(line.get("term_months")) or line["term_months"] < 1:
            found.append(f"{name}: term_months must be a whole number of months, 1 or more")
    return found
