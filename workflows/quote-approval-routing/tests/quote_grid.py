"""Builds the grid of generated quotes for the exhaustive engine-vs-oracle check.

Four parts:
1. rules grid:     every annual list value x discount x term x payment terms
2. maths grid:     every annual list value x discount x discount style x billing frequency
3. pre-check grid: combinations of "something is wrong with this quote" flags
4. junk grid:      every field, one at a time, removed or set to every junk value

Used by tests/test_exhaustive.py (smaller grid) and scripts/exhaustive_check.py (full grid).
"""

from decimal import Decimal
from itertools import combinations, cycle, product

from oracle import oracle_route

from routing.engine import route_quote

# Values sit on, just below and just above every edge in the policy.
ANNUAL_LISTS = ["5000", "19999", "19999.99", "20000", "20000.01", "20001", "40000",
                "74999.99", "75000", "75000.01", "75001", "150000"]
DISCOUNTS = ["0", "4.99", "5", "5.01", "9.99", "10", "10.01", "14.99", "15", "15.01", "19.99", "20",
             "20.01", "24.99", "25", "25.01", "29.99", "30", "30.01", "34.99", "35", "35.01", "50"]
TERMS = [(1, True), (1, False), (2, False), (6, False), (11, False), (12, False), (12, True), (13, False),
         (18, False), (23, False), (24, False), (25, False), (30, False), (35, False), (36, False),
         (37, False), (48, False), (60, True)]          # (term_months, auto_renew)
PAYMENT_TERMS = [0, 15, 30, 31, 45, 60, 61, 90, None]   # None = no payment terms on the quote
STYLES = ["line_discount", "lowered_price", "credit"]   # three ways to give the same discount
FREQUENCIES = ["monthly", "quarterly", "annually"]
BILLINGS = {"monthly": 12, "quarterly": 4, "annually": 1}

# Smaller lists for the quick grid that runs inside pytest.
QUICK_ANNUAL_LISTS = ["19999.99", "20000", "20000.01", "40000", "75000", "75000.01", "150000"]
QUICK_DISCOUNTS = ["0", "5", "5.01", "10", "10.01", "15", "15.01", "20", "20.01", "25", "25.01",
                   "30", "30.01", "35", "35.01", "50"]
QUICK_TERMS = [(1, True), (1, False), (2, False), (11, False), (12, False), (13, False), (23, False),
               (24, False), (25, False), (35, False), (36, False), (37, False)]


def build_quote(annual_list, discount, style, frequency, term, auto_renew, payment_days):
    """One quote whose annual list value and effective discount hit the requested numbers.

    Lines: seats (billed at the requested frequency), a platform fee (billed annually) that
    makes the annual list value exact, and a free one-time onboarding line that must be ignored.
    """
    annual_list, discount = Decimal(annual_list), Decimal(discount)
    seat_list = (annual_list * Decimal("0.6") / (10 * BILLINGS[frequency])).quantize(Decimal("0.01"))
    platform_list = annual_list - seat_list * 10 * BILLINGS[frequency]
    lowered = 1 - discount / 100 if style == "lowered_price" else 1
    line_discount = float(discount) if style == "line_discount" else 0
    shared = {"kind": "recurring", "term_months": term, "auto_renew": auto_renew}
    lines = [
        {"name": "Seats", "list_unit_price": float(seat_list), "unit_price": float(seat_list * lowered),
         "quantity": 10, "line_discount_pct": line_discount, "billing_frequency": frequency, **shared},
        {"name": "Platform fee", "list_unit_price": float(platform_list), "unit_price": float(platform_list * lowered),
         "quantity": 1, "line_discount_pct": line_discount, "billing_frequency": "annually", **shared},
        {"name": "Onboarding", "kind": "one_time", "list_unit_price": 2000, "unit_price": 0, "quantity": 1},
    ]
    if style == "credit" and discount > 0:
        lines.append({"name": "Loyalty credit", "unit_price": float(-annual_list * discount / 100),
                      "quantity": 1, "billing_frequency": "annually", **shared})
    quote = {"quote_id": f"list={annual_list} disc={discount} {style} {frequency} term={term} "
                         f"auto_renew={auto_renew} net={payment_days}",
             "currency": "EUR", "quote_level_discount_pct": 0, "line_items": lines}
    if payment_days is not None:
        quote["payment_terms_days"] = payment_days
    return quote


def _line(quote, name):
    """Find a line by name; returns an empty throwaway dict if a flag already removed it."""
    return next((line for line in quote["line_items"] if line["name"] == name), {})


def _only_credits(quote):
    for line in quote["line_items"]:
        if line["kind"] == "recurring":
            line["unit_price"] = -abs(line["unit_price"]) - 1


# Each flag breaks a quote in one specific way. The first nine are the policy's own pre-checks.
FLAGS = {
    "quote_level_discount": lambda q: q.update(quote_level_discount_pct=5),
    "missing_term": lambda q: _line(q, "Platform fee").pop("term_months", None),
    "usd": lambda q: q.update(currency="USD"),
    "no_recurring_lines": lambda q: q.update(line_items=[line for line in q["line_items"] if line["kind"] != "recurring"]),
    "mixed_terms": lambda q: _line(q, "Platform fee").update(term_months=48),
    "missing_list_price": lambda q: _line(q, "Seats").pop("list_unit_price", None),
    "zero_list_price": lambda q: _line(q, "Platform fee").update(list_unit_price=0),
    "only_credits": _only_credits,
    "one_time_credit": lambda q: _line(q, "Onboarding").update(unit_price=-1500),
    "text_quantity": lambda q: _line(q, "Seats").update(quantity="10"),
    "zero_quantity": lambda q: _line(q, "Platform fee").update(quantity=0),
    "unknown_frequency": lambda q: _line(q, "Seats").update(billing_frequency="every_two_years"),
    "line_discount_over_100": lambda q: _line(q, "Seats").update(line_discount_pct=120),
    "fractional_term": lambda q: _line(q, "Seats").update(term_months=12.5),
    "unknown_kind": lambda q: _line(q, "Onboarding").update(kind="usage"),
    "negative_quote_discount": lambda q: q.update(quote_level_discount_pct=-5),
    "missing_unit_price": lambda q: _line(q, "Platform fee").pop("unit_price", None),
}
POLICY_FLAGS = list(FLAGS)[:9]

# Values a CRM export or a careless integration might put in any field.
JUNK = [None, "", "12", "EUR", "monthly", "one_time", True, False, [], {}, float("nan"), float("inf"),
        -500, -1, 0, 0.001, 1, 2, 12, 12.5, 30, 31, 36, 37, 60, 61, 100, 100.01, 1000000000,
        1000000, 1000001, 10000000, 10000001, 1e30, -1e30]   # the last six sit on and above the sanity limits
QUOTE_FIELDS = ["currency", "payment_terms_days", "quote_level_discount_pct", "line_items"]
LINE_FIELDS = ["name", "kind", "list_unit_price", "unit_price", "quantity", "line_discount_pct",
               "billing_frequency", "term_months", "auto_renew"]


def generate_quotes(full=True):
    """Return the list of generated quotes. full=False gives the quicker grid used in pytest."""
    lists = ANNUAL_LISTS if full else QUICK_ANNUAL_LISTS
    discounts = DISCOUNTS if full else QUICK_DISCOUNTS
    terms = TERMS if full else QUICK_TERMS
    quotes = []

    # 1. Rules grid. Style and frequency rotate so every combination shows up many times.
    variants = cycle(product(STYLES, FREQUENCIES))
    for annual_list, discount, (term, auto_renew), days in product(lists, discounts, terms, PAYMENT_TERMS):
        style, frequency = next(variants)
        quotes.append(build_quote(annual_list, discount, style, frequency, term, auto_renew, days))

    # 2. Maths grid. Standard term and payment terms, so only Rule 1 decides.
    for annual_list, discount, style, frequency in product(lists, discounts, STYLES, FREQUENCIES):
        quotes.append(build_quote(annual_list, discount, style, frequency, 12, False, 30))

    # 3. Pre-check grid. Every single flag, every pair, and every trio of the policy's own flags.
    flag_sets = [()] + list(combinations(FLAGS, 1)) + list(combinations(FLAGS, 2)) + list(combinations(POLICY_FLAGS, 3))
    bases = [("40000", "8"), ("150000", "32")]
    some_terms = [(1, True), (1, False), (12, False), (36, False)]
    for flag_set, (annual_list, discount), (term, auto_renew), days in product(flag_sets, bases, some_terms, PAYMENT_TERMS):
        quote = build_quote(annual_list, discount, "line_discount", "monthly", term, auto_renew, days)
        for flag in flag_set:
            FLAGS[flag](quote)
        quote["quote_id"] += " flags=" + "+".join(flag_set)
        quotes.append(quote)

    # 4. Junk grid. Break one field at a time on an otherwise valid month-to-month quote.
    targets = [(None, field) for field in QUOTE_FIELDS] + list(product(range(4), LINE_FIELDS))
    for (line_number, field), value in product(targets, JUNK + ["<removed>"]):
        quote = build_quote("40000", "8", "credit", "quarterly", 1, True, 30)
        holder = quote if line_number is None else quote["line_items"][line_number]
        if value == "<removed>":
            holder.pop(field, None)
        else:
            holder[field] = value
        quote["quote_id"] = f"junk: line={line_number} field={field} value={value!r}"
        quotes.append(quote)
    return quotes


# Typed in on purpose (not read from the YAML), like the oracle's numbers.
APPROVER_LABELS = {"sales_manager": "Sales Manager", "vp_sales": "VP Sales", "finance": "Finance"}


def reason_problems(result):
    """Structural check of the reasons in one engine result. Returns a list of problems (empty is fine).

    The oracle does not write reasons, because that would copy the engine's wording code. Instead:
    - each rule that asked for an approver has exactly one reason, in the order discount, term, payment terms;
    - that reason names the label of the approver THAT rule asked for, and no other approver's label;
    - when no rule asked for anyone, there is one reason and it says no approval is needed;
    - a quote that stopped early still carries at least one reason per distinct failed check.
    """
    reasons = result["reasons"]
    if result["rule_results"] is None:
        if len(reasons) < max(1, len(result["checks_failed"])):
            return [f"{len(reasons)} reasons for checks {result['checks_failed']}"]
        return []
    asked = [(rule, approver) for rule, approver in result["rule_results"].items() if approver != "none"]
    if not asked:
        return [] if len(reasons) == 1 and reasons[0].startswith("No approval needed: ") else [f"expected one no-approval reason, got {reasons}"]
    if len(reasons) != len(asked):
        return [f"{len(asked)} rules asked for approval but there are {len(reasons)} reasons"]
    problems = []
    for (rule, approver), reason in zip(asked, reasons):
        named = {label for label in APPROVER_LABELS.values() if label in reason}
        if named != {APPROVER_LABELS[approver]}:
            problems.append(f"{rule} asked for {APPROVER_LABELS[approver]} but its reason names {sorted(named)}: {reason!r}")
        start = {"discount": "Discount ", "term": None, "payment_terms": "Net "}[rule]
        if start and not reason.startswith(start):
            problems.append(f"{rule} reason is in the wrong place: {reason!r}")
        if rule == "term" and "term" not in reason.lower():
            problems.append(f"term reason is in the wrong place: {reason!r}")
    return problems


def different_fields(engine_result, oracle_result):
    """Names of the result fields where the engine and the oracle disagree (reasons are checked apart)."""
    return [field for field in oracle_result if engine_result[field] != oracle_result[field]]


def find_mismatches(quotes, policy):
    """Route every quote through the engine and the oracle. Return (mismatches, outcome counts).

    A mismatch is a field the two disagree on, or a reason that fails the structural check.
    """
    mismatches = []
    counts = {}
    for quote in quotes:
        engine = route_quote(quote, policy)
        oracle = oracle_route(quote)
        counts[engine["outcome"]] = counts.get(engine["outcome"], 0) + 1
        different = different_fields(engine, oracle)
        if different:
            mismatches.append({"quote_id": quote["quote_id"], "fields": different,
                               "engine": {field: engine[field] for field in different},
                               "oracle": {field: oracle[field] for field in different}})
        problems = reason_problems(engine)
        if problems:
            mismatches.append({"quote_id": quote["quote_id"], "fields": ["reasons"],
                               "engine": {"reasons": engine["reasons"]}, "oracle": {"reasons": problems}})
    return mismatches, counts
