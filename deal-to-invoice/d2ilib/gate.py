"""Readiness gate. A deal must pass every check before an invoice is built. Nothing is guessed: a blank stays a failure.

One failure row per failed check, each with a reason code and an owner role.
"""
import re
from collections import namedtuple
from decimal import Decimal, InvalidOperation

from .money import D

Failure = namedtuple("Failure", "deal_id reason owner_role detail")


def needs_vat_id(country, cfg):
    return country in cfg["vat"]["eu_countries"] and country != cfg["company"]["seller_country"]


def vat_id_well_formed(vat_id, country, cfg):
    prefix = cfg["vat"]["prefix"].get(country)
    if not prefix or not vat_id.startswith(prefix):
        return False
    return re.match(cfg["vat"]["id_body_pattern"], vat_id[len(prefix):]) is not None


def _num(text):
    try:
        return D(text)
    except (InvalidOperation, ValueError):
        return None


def rebuilt_total(quote, lines, cfg):
    """Quote total rebuilt from unit price x quantity x factor, or None if a number cannot be read."""
    factor = cfg["gate"]["unit_factor"]
    term, qd = _num(quote["term_months"]), _num(quote["quote_level_discount_pct"] or "0")
    if term is None or qd is None:
        return None
    keep = 1 - qd / 100
    total = Decimal(0)
    for ln in lines:
        price, qty = _num(ln["unit_price"]), _num(ln["quantity"])
        if price is None or qty is None or ln["unit"] not in factor:
            return None
        value = price * qty * factor[ln["unit"]]
        total += (value * term / 12 if ln["kind"] == "recurring" else value) * keep
    return total


def lines_add_up(quote, lines, cfg):
    tol = D(str(cfg["gate"]["line_sum_tolerance_eur"]))
    factor = cfg["gate"]["unit_factor"]
    for ln in lines:
        price, qty, value = _num(ln["unit_price"]), _num(ln["quantity"]), _num(ln["line_value_eur"])
        if None in (price, qty, value) or ln["unit"] not in factor:
            return False
        if abs(price * qty * factor[ln["unit"]] - value) > tol:
            return False
    total, stated = rebuilt_total(quote, lines, cfg), _num(quote["total_contract_value_eur"])
    return total is not None and stated is not None and abs(total - stated) <= tol


def check_data(deal_id, country, billing, quote, lines, cfg):
    """All gate checks on plain records. Returns a list of Failure, empty when the deal is ready."""
    roles, g = cfg["gate"]["owner_roles"], cfg["gate"]
    out = []

    def fail(reason, detail=""):
        out.append(Failure(deal_id, reason, roles[reason], detail))

    if not billing["legal_entity"].strip():
        fail("no_legal_entity")
    if not billing["billing_contact_name"].strip() or not re.match(g["email_pattern"], billing["billing_contact_email"].strip()):
        fail("no_billing_contact")
    if needs_vat_id(country, cfg):
        vid = billing["vat_id"].strip()
        if not vid:
            fail("no_vat_id", f"customer in {country}")
        elif not vat_id_well_formed(vid, country, cfg):
            fail("bad_vat_id_format", vid)
    if billing["po_required"] == "true" and not billing["po_number"].strip():
        fail("no_po_number")
    if not lines_add_up(quote, lines, cfg):
        fail("lines_do_not_add_up")
    allowed = cfg["company"]["allowed_currencies"]
    if quote["currency"] not in allowed or billing["billing_currency"] != quote["currency"]:
        fail("currency_unsupported_or_mismatch", f"quote {quote['currency']}, billing {billing['billing_currency']}")
    if not quote["payment_terms_days"].strip():
        fail("no_payment_terms")
    recurring = [ln for ln in lines if ln["kind"] == "recurring"]
    if not quote["term_months"].strip() or any(not ln["term_months"].strip() for ln in recurring):
        fail("no_term")
    freqs = [ln["billing_frequency"].strip() for ln in recurring]
    periods = cfg["builder"]["period_months"]
    if any(f == "" or f not in periods for f in freqs):
        fail("no_billing_frequency")
    known = {f for f in freqs if f in periods}
    record = billing["billing_frequency"].strip()
    if len(known) > 1 or (known and record and record not in known):
        fail("billing_frequency_conflict", f"lines {sorted(known)}, record {record or 'blank'}")
    return out


def check_deal(deal_id, crm, store, cfg):
    quote_id = crm.quote_by_deal[deal_id]["quote_id"]
    return check_data(deal_id, crm.country(deal_id), store.billing(crm.customer_id(deal_id)), store.quote(quote_id),
                      store.lines(quote_id), cfg)
