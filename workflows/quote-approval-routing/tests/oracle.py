"""Independent oracle for the quote approval policy.

This is a second implementation of the same policy, written on purpose in a
different, dumber style than routing/engine.py:

- it does NOT import the engine and does NOT read the YAML policy file
- every policy number is typed in here as a literal
- it uses exact fractions where the engine uses decimals
- it is one flat function full of if statements, no tables and no loops over rules

The exhaustive check runs thousands of generated quotes through both and
compares the answers. Because the two share no code, an agreement means the
engine and the YAML say what the written policy says. If you change the policy
you must change it in two places (the YAML and this file), and that is the point.
"""

import math
from fractions import Fraction


def _is_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isinstance(value, int) or math.isfinite(value)


def _is_whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _round_2(value):
    """Round a Fraction to 2 decimals, halves away from zero (10.005 -> 10.01)."""
    hundredths = math.floor(abs(value) * 100 + Fraction(1, 2))
    return Fraction(hundredths, 100) if value >= 0 else Fraction(-hundredths, 100)


def _stop(outcome, checks):
    unique = []
    for check in checks:
        if check not in unique:
            unique.append(check)
    return {"outcome": outcome, "required_approver": None, "checks_failed": unique,
            "rule_results": None, "numbers": None}


def oracle_route(quote):
    # ---- Not even a quote ---------------------------------------------------
    if not isinstance(quote, dict):
        return _stop("deal_desk", ["malformed_input"])
    all_lines = quote.get("line_items", [])
    if not isinstance(all_lines, list):
        return _stop("deal_desk", ["malformed_input"])
    for line in all_lines:
        if not isinstance(line, dict):
            return _stop("deal_desk", ["malformed_input"])

    recurring = []
    for line in all_lines:
        if line.get("kind") == "recurring":
            recurring.append(line)
    payment_days = quote.get("payment_terms_days")
    quote_discount = quote.get("quote_level_discount_pct")

    # ---- Back to the rep ----------------------------------------------------
    fix = []
    if payment_days is None:
        fix.append("missing_payment_terms")
    for line in recurring:
        if line.get("term_months") is None:
            fix.append("missing_term")
    if _is_number(quote_discount) and quote_discount > 0:
        fix.append("quote_level_discount")
    if len(fix) > 0:
        return _stop("fix_and_resubmit", fix)

    # ---- Outside policy: deal desk ------------------------------------------
    desk = []
    if quote.get("currency") != "EUR":
        desk.append("currency_not_supported")
    if len(recurring) == 0:
        desk.append("no_recurring_lines")
    for line in recurring:
        if line.get("term_months") != recurring[0].get("term_months"):
            desk.append("mixed_terms")
    for line in recurring:
        price = line.get("unit_price")
        credit = _is_number(price) and price < 0
        list_price = line.get("list_unit_price")
        if (list_price is None or list_price == 0) and not credit:
            desk.append("no_list_price")
    for line in all_lines:
        if line.get("kind") == "one_time" and _is_number(line.get("unit_price")) and line.get("unit_price") < 0:
            desk.append("one_time_credit")
    if _is_number(payment_days) and payment_days > 60:
        desk.append("payment_terms_too_long")

    malformed = False
    if not _is_whole(payment_days) or payment_days < 0:
        malformed = True
    if quote_discount is not None and not _is_number(quote_discount):
        malformed = True
    if _is_number(quote_discount) and quote_discount < 0:
        malformed = True
    for line in all_lines:
        if line.get("kind") != "recurring" and line.get("kind") != "one_time":
            malformed = True
    for line in recurring:
        if not _is_number(line.get("unit_price")):
            malformed = True
        if not _is_number(line.get("quantity")) or line.get("quantity") <= 0 or line.get("quantity") > 1000000:
            malformed = True
        if _is_number(line.get("unit_price")) and abs(line.get("unit_price")) > 10000000:
            malformed = True
        if line.get("list_unit_price") is not None:
            if not _is_number(line.get("list_unit_price")) or line.get("list_unit_price") < 0:
                malformed = True
            elif line.get("list_unit_price") > 10000000:
                malformed = True
        if line.get("line_discount_pct") is not None:
            if not _is_number(line.get("line_discount_pct")):
                malformed = True
            elif line.get("line_discount_pct") < 0 or line.get("line_discount_pct") > 100:
                malformed = True
        if line.get("billing_frequency") not in ("monthly", "quarterly", "annually"):
            malformed = True
        if not _is_whole(line.get("term_months")) or line.get("term_months") < 1:
            malformed = True
    if malformed:
        desk.append("malformed_input")
    if len(desk) > 0:
        return _stop("deal_desk", desk)

    # ---- Quote maths, in exact fractions ------------------------------------
    total_list = Fraction(0)
    total_net = Fraction(0)
    for line in recurring:
        if line["billing_frequency"] == "monthly":
            times_per_year = 12
        elif line["billing_frequency"] == "quarterly":
            times_per_year = 4
        else:
            times_per_year = 1
        price = Fraction(str(line["unit_price"]))
        quantity = Fraction(str(line["quantity"]))
        if price < 0:
            total_net = total_net + price * quantity * times_per_year
        else:
            line_discount = line.get("line_discount_pct")
            if line_discount is None:
                line_discount = 0
            keep = (100 - Fraction(str(line_discount))) / 100
            total_list = total_list + Fraction(str(line["list_unit_price"])) * quantity * times_per_year
            total_net = total_net + price * quantity * times_per_year * keep
    total_list = _round_2(total_list)
    total_net = _round_2(total_net)

    # ---- Term type ----------------------------------------------------------
    term = recurring[0]["term_months"]
    every_line_auto_renews = True
    for line in recurring:
        if line.get("auto_renew") is not True:
            every_line_auto_renews = False
    if term == 1 and every_line_auto_renews:
        term_type, term_approver = "month_to_month", "sales_manager"
    elif term == 1:
        term_type, term_approver = None, None
    elif term <= 11:
        term_type, term_approver = "short_fixed", "vp_sales"
    elif term == 12 or term == 24:
        term_type, term_approver = "standard", "none"
    elif term == 36:
        term_type, term_approver = "long_lock", "vp_sales"
    elif term > 36:
        term_type, term_approver = "over_36", "finance"
    else:
        term_type, term_approver = "non_standard", "vp_sales"

    # ---- Two more ways to land on deal desk ---------------------------------
    desk = []
    if total_list <= 0:
        desk.append("zero_annual_list")
    if term_type is None:
        desk.append("term_not_covered")
    if len(desk) > 0:
        return _stop("deal_desk", desk)

    # ---- Rule 1: discount matrix --------------------------------------------
    discount = _round_2((total_list - total_net) * 100 / total_list)
    if total_list <= 20000:
        band = "A"
        if discount <= 10:
            discount_approver = "none"
        elif discount <= 20:
            discount_approver = "sales_manager"
        elif discount <= 30:
            discount_approver = "vp_sales"
        else:
            discount_approver = "finance"
    elif total_list <= 75000:
        band = "B"
        if discount <= 10:
            discount_approver = "none"
        elif discount <= 25:
            discount_approver = "sales_manager"
        elif discount <= 35:
            discount_approver = "vp_sales"
        else:
            discount_approver = "finance"
    else:
        band = "C"
        if discount <= 5:
            discount_approver = "none"
        elif discount <= 15:
            discount_approver = "sales_manager"
        elif discount <= 30:
            discount_approver = "vp_sales"
        else:
            discount_approver = "finance"

    # ---- Rule 3: payment terms ----------------------------------------------
    if payment_days <= 30:
        payment_approver = "none"
    else:
        payment_approver = "finance"

    # ---- Highest approver wins ----------------------------------------------
    if "finance" in (discount_approver, term_approver, payment_approver):
        required = "finance"
    elif "vp_sales" in (discount_approver, term_approver, payment_approver):
        required = "vp_sales"
    elif "sales_manager" in (discount_approver, term_approver, payment_approver):
        required = "sales_manager"
    else:
        required = "none"

    return {
        "outcome": "auto_approved" if required == "none" else "approval_required",
        "required_approver": required,
        "checks_failed": [],
        "rule_results": {"discount": discount_approver, "term": term_approver, "payment_terms": payment_approver},
        "numbers": {
            "annual_list": float(total_list),
            "annual_net": float(total_net),
            "effective_discount_pct": float(discount),
            "band": band,
            "term_months": term,
            "term_type": term_type,
            "payment_terms_days": payment_days,
        },
    }
