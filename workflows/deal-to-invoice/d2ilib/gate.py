"""Readiness gate. A deal must pass every check before an invoice is built. Nothing is guessed: a blank stays a failure.

One failure row per failed check, each with a reason code and an owner role.
"""
import re
from collections import namedtuple
from decimal import Decimal, InvalidOperation

from .crm import accepted_quote
from .money import D

Failure = namedtuple("Failure", "deal_id reason owner_role detail")


def needs_vat_id(country, cfg):
    return country in cfg["vat"]["eu_countries"] and country != cfg["company"]["seller_country"]


def normalise_vat_id(vat_id):
    """Strip all whitespace and upper-case, so ' fr 123 456 789 ' and 'FR123456789' are the same ID. Dots and hyphens are not touched."""
    return re.sub(r"\s+", "", vat_id or "").upper()


def vat_id_well_formed(vat_id, country, cfg):
    vat_id = normalise_vat_id(vat_id)
    prefix = cfg["vat"]["prefix"].get(country)
    if not prefix or not vat_id.startswith(prefix):
        return False
    return re.match(cfg["vat"]["id_body_pattern"], vat_id[len(prefix):]) is not None


def whole_number_within(text, bounds):
    """True when text is a whole number (digits only, no sign, no decimal) within bounds['min'] and bounds['max']."""
    t = (text or "").strip()
    return re.fullmatch(r"[0-9]+", t) is not None and bounds["min"] <= int(t) <= bounds["max"]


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
        vid = normalise_vat_id(billing["vat_id"])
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
    elif not whole_number_within(quote["payment_terms_days"], g["payment_terms_days"]):
        fail("invalid_payment_terms", repr(quote["payment_terms_days"]))
    recurring = [ln for ln in lines if ln["kind"] == "recurring"]
    if not quote["term_months"].strip() or any(not ln["term_months"].strip() for ln in recurring):
        fail("no_term")
    else:
        bad = [t for t in [quote["term_months"]] + [ln["term_months"] for ln in recurring] if not whole_number_within(t, g["term_months"])]
        if bad:
            fail("invalid_term", ", ".join(repr(t) for t in sorted(set(bad))))
    freqs = [ln["billing_frequency"].strip() for ln in recurring]
    periods = cfg["builder"]["period_months"]
    if any(f == "" or f not in periods for f in freqs):
        fail("no_billing_frequency")
    known = {f for f in freqs if f in periods}
    record = billing["billing_frequency"].strip()
    if len(known) > 1 or (known and record and record not in known):
        fail("billing_frequency_conflict", f"lines {sorted(known)}, record {record or 'blank'}")
    return out


def quote_annual_recurring(quote, lines):
    """Annual recurring value of the quote after the quote-level discount, from the lines."""
    keep = 1 - D(quote["quote_level_discount_pct"] or "0") / 100
    return sum((D(ln["line_value_eur"]) * keep for ln in lines if ln["kind"] == "recurring"), Decimal(0))


def deal_amount_difference(deal, quote, lines, cfg):
    """Detail text when the deal amount differs from the quote's annual recurring value by more than the tolerance, else None.

    The deal amount is an annual recurring value (data/README.md). The quote total also holds the term and the one-time lines, so it is not compared."""
    tol = D(str(cfg["gate"]["deal_amount_check"]["tolerance_pct"]))
    amount, annual = _num(deal["amount_eur"]), quote_annual_recurring(quote, lines)
    if amount is None or amount <= 0:
        return f"deal amount unreadable ({deal['amount_eur']!r})"
    pct = abs(annual - amount) / amount * 100
    if pct > tol:
        return f"deal amount {amount}, quote annual recurring {annual.quantize(D('0.01'))}, difference {pct.quantize(D('0.01'))} percent"
    return None


def check_deal(deal_id, crm, store, cfg):
    q = accepted_quote(crm, deal_id, cfg)
    roles = cfg["gate"]["owner_roles"]
    if q is None:
        found = crm.quote_by_deal.get(deal_id)
        detail = "no quote for the deal" if found is None else f"quote {found['quote_id']} is {found['status']}"
        return [Failure(deal_id, "no_accepted_quote", roles["no_accepted_quote"], detail)]
    quote_id = q["quote_id"]
    lines = store.lines(quote_id)
    out = check_data(deal_id, crm.country(deal_id), store.billing(crm.customer_id(deal_id)), store.quote(quote_id), lines, cfg)
    if cfg["gate"]["deal_amount_check"]["mode"] == "block":
        d = deal_amount_difference(crm.deals[deal_id], store.quote(quote_id), lines, cfg)
        if d:
            out.append(Failure(deal_id, "deal_amount_differs_from_quote", roles["deal_amount_differs_from_quote"], d))
    return out


def warnings_for(deal_id, crm, store, cfg):
    """Findings that are reported but do not stop the deal (deal_amount_check.mode is warn). A list of (reason, detail)."""
    q = accepted_quote(crm, deal_id, cfg)
    if q is None or cfg["gate"]["deal_amount_check"]["mode"] != "warn":
        return []
    d = deal_amount_difference(crm.deals[deal_id], store.quote(q["quote_id"]), store.lines(q["quote_id"]), cfg)
    return [("deal_amount_differs_from_quote", d)] if d else []
