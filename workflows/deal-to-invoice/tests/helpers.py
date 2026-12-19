"""Hand-made records for gate and builder tests."""
from copy import deepcopy

from d2ilib.config import load_config

BILLING = {"customer_id": "C1", "account_id": "A1", "country": "France", "legal_entity": "Acme SAS", "billing_contact_name": "A B",
           "billing_contact_email": "a.b@acme.example", "vat_id": "FR123456789", "po_required": "false", "po_number": "",
           "billing_frequency": "annually", "payment_terms_days": "30", "billing_currency": "EUR"}
QUOTE = {"quote_id": "Q1", "deal_id": "D1", "currency": "EUR", "payment_terms_days": "30", "quote_level_discount_pct": "0",
         "term_months": "12", "total_contract_value_eur": "13200.00"}


def line(n, name, kind, unit, price, qty, value, freq="annually", term="12"):
    return {"quote_id": "Q1", "line_number": str(n), "name": name, "kind": kind, "unit": unit, "unit_price": price, "quantity": str(qty),
            "line_value_eur": value, "billing_frequency": freq if kind == "recurring" else "", "term_months": term if kind == "recurring" else "",
            "line_discount_pct": "0", "list_unit_price": price, "auto_renew": "true" if kind == "recurring" else ""}


# 10 seats at 10.00 a month = 1200 a year; a flat add-on of 6000 a year; one-time 6000.  Total for 12 months: 1200 + 6000 + 6000 = 13200
LINES = [line(1, "Platform", "recurring", "seat_month", "10.00", 10, "1200.00"),
         line(2, "Analytics", "recurring", "year", "6000.00", 1, "6000.00"),
         line(3, "Onboarding", "one_time", "once", "6000.00", 1, "6000.00")]


def fresh():
    return load_config(), deepcopy(BILLING), deepcopy(QUOTE), deepcopy(LINES)
