"""Small builders so each test only spells out what makes its quote special."""


def make_line(name="Platform", **changes):
    """A recurring line: 40,000 a year at list price, 12-month term. Override any field."""
    line = {
        "name": name,
        "kind": "recurring",
        "list_unit_price": 40000,
        "unit_price": 40000,
        "quantity": 1,
        "line_discount_pct": 0,
        "billing_frequency": "annually",
        "term_months": 12,
        "auto_renew": False,
    }
    line.update(changes)
    return line


def make_quote(*lines, **changes):
    """A EUR quote on Net 30. With no lines given it gets one standard line."""
    quote = {
        "currency": "EUR",
        "payment_terms_days": 30,
        "quote_level_discount_pct": 0,
        "line_items": list(lines) or [make_line()],
    }
    quote.update(changes)
    return quote


def one_line_quote(annual_list, discount_pct, **quote_changes):
    """A quote with one annual line at this list value and this line discount."""
    line = make_line(list_unit_price=annual_list, unit_price=annual_list, line_discount_pct=discount_pct)
    return make_quote(line, **quote_changes)
