"""Invoice builder: quote lines in, an invoice schedule out. Money in exact decimals.

Only called for a deal that passed the gate. Invoice 1 carries the one-time lines. Later invoices are created in advance
and dated the first day of their period.
"""
import calendar
from datetime import date, timedelta
from decimal import Decimal

from .gate import normalise_vat_id
from .money import D, cents


def add_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def calendar_start(d, months):
    """First day of the calendar month, quarter or year that holds d."""
    if months == 1:
        return date(d.year, d.month, 1)
    if months == 3:
        return date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)
    return date(d.year, 1, 1)


def make_periods(start, term_months, period_months, prorate):
    """List of (period_start, period_end_exclusive, kind) covering the service term. kind is first_stub, full, last or only."""
    end = add_months(start, term_months)
    p = min(period_months, term_months)
    cuts = []
    if prorate and p == period_months:
        c = calendar_start(start, p)
        c = c if c > start else add_months(c, p)
        while c < end:
            cuts.append(c)
            c = add_months(c, p)
        if cuts and cuts[0] == start:
            cuts = cuts[1:]
        cuts = [start] + cuts
    else:
        k = 0
        while add_months(start, k * p) < end:
            cuts.append(add_months(start, k * p))
            k += 1
    bounds = cuts + [end]
    return [(bounds[i], bounds[i + 1]) for i in range(len(cuts))], p


def split_amount(total, periods, p, term_months, prorate, period_months):
    """Amount per period. Regular amount is total x p / term. A stub first period is pro-rated by days. The last period takes the remainder."""
    n = len(periods)
    if n == 1:
        return [cents(total)]
    regular = total * p / term_months
    amounts = []
    for i, (a, b) in enumerate(periods[:-1]):
        if prorate and i == 0:
            cal_start = calendar_start(a, p)
            if a != cal_start:
                days_in = (add_months(cal_start, p) - cal_start).days
                amounts.append(cents(regular * (b - a).days / days_in))
                continue
        amounts.append(cents(regular))
    amounts.append(cents(total) - sum(amounts))
    return amounts


def vat_for(country, vat_id, cfg):
    """(rate percent as Decimal, note). Simplified, see DESIGN section 9."""
    if country == cfg["company"]["seller_country"]:
        return D(str(cfg["vat"]["rates"][country])), "domestic"
    if country in cfg["vat"]["eu_countries"] and vat_id:
        return Decimal(0), "reverse charge"
    return Decimal(0), "outside scope, simplified"


def build_invoices(deal_id, crm, store, cfg, close_date):
    quote_id = crm.quote_by_deal[deal_id]["quote_id"]
    quote, lines, billing = store.quote(quote_id), store.lines(quote_id), store.billing(crm.customer_id(deal_id))
    country = crm.country(deal_id)
    term = int(quote["term_months"])
    keep = 1 - D(quote["quote_level_discount_pct"] or "0") / 100
    recurring = [ln for ln in lines if ln["kind"] == "recurring"]
    freq = recurring[0]["billing_frequency"] if recurring else "annually"
    period_months = cfg["builder"]["period_months"][freq]
    prorate = bool(cfg["builder"]["prorate_first_period"][freq])
    start = close_date + timedelta(days=cfg["builder"]["service_start_offset_days"])
    periods, p = make_periods(start, term, period_months, prorate)
    n = len(periods)
    per_line = [(ln, split_amount(cents(D(ln["line_value_eur"]) * term / 12 * keep), periods, p, term, prorate, period_months)) for ln in recurring]
    vat_id = normalise_vat_id(billing["vat_id"])
    rate, tax_note = vat_for(country, vat_id, cfg)
    invoices = []
    for i, (a, b) in enumerate(periods):
        last_day = b - timedelta(days=1)
        inv_lines = [{"description": f"{ln['name']} {a.isoformat()} to {last_day.isoformat()}", "amount": str(amounts[i])} for ln, amounts in per_line]
        if i == 0:
            inv_lines += [{"description": ln["name"], "amount": str(cents(D(ln["line_value_eur"]) * keep))} for ln in lines if ln["kind"] == "one_time"]
        net = sum((D(x["amount"]) for x in inv_lines), Decimal(0))
        vat = cents(net * rate / 100)
        invoices.append({
            "idempotency_key": f"{deal_id}:{quote_id}:{i + 1}", "deal_id": deal_id, "quote_id": quote_id, "customer_id": crm.customer_id(deal_id),
            "legal_entity": billing["legal_entity"], "billing_contact_email": billing["billing_contact_email"], "vat_id": vat_id,
            "po_number": billing["po_number"], "currency": quote["currency"], "period_no": i + 1, "period_count": n,
            "period_start": a.isoformat(), "period_end": last_day.isoformat(),
            "invoice_date": None if i == 0 else a.isoformat(), "payment_terms_days": int(quote["payment_terms_days"]),
            "lines": inv_lines, "net": str(net), "vat_rate": str(rate), "vat": str(vat), "gross": str(net + vat), "tax_note": tax_note,
        })
    return invoices


def totals(invoices):
    net = sum((D(i["net"]) for i in invoices), Decimal(0))
    gross = sum((D(i["gross"]) for i in invoices), Decimal(0))
    return net, gross
