"""Quotes and quote lines, built from the deals that reached Proposal or later."""

from .common import MONTHS_PER_YEAR, PERCENT, days, weighted_choice
from .reference import product_lookup

QUOTE_COLUMNS = [
    "quote_id", "deal_id", "account_id", "owner_ae_id", "created_date", "status", "currency",
    "payment_terms_days", "quote_level_discount_pct", "term_months", "list_annual_recurring_eur",
    "net_annual_recurring_eur", "one_time_total_eur", "total_contract_value_eur",
]
LINE_COLUMNS = [
    "quote_id", "line_number", "name", "kind", "unit", "list_unit_price", "unit_price", "quantity",
    "line_discount_pct", "billing_frequency", "term_months", "auto_renew", "line_value_eur",
]

CREDIT_NAME = "Service credit"


def build_quotes(ctx, deals):
    """Returns (quote rows, line rows)."""
    rng = ctx.rng("quotes")
    cfg = ctx.cfg["quotes"]
    reached = [d for d in deals if reached_stage_in_window(ctx, d, cfg["min_stage"])]
    chosen = sorted(rng.sample(reached, min(cfg["target_count"], len(reached))), key=lambda d: d["deal_id"])
    products = product_lookup(ctx.company)
    # Exceptions are planted by count, so every data set has a few of each kind.
    everyone = range(len(chosen))
    discounted = [i for i in everyone if chosen[i]["discount_pct"] > 0]
    flagged = {
        "quote_level_discount": set(rng.sample(discounted, cfg["quote_level_discount"]["count"])),
        "credit": set(rng.sample(everyone, cfg["credit"]["count"])),
        "missing_payment_terms": set(rng.sample(everyone, cfg["missing_payment_terms_count"])),
    }
    quotes, lines = [], []
    for number, deal in enumerate(chosen, start=1):
        quote_id = f"Q{number:04d}"
        flags = {name: (number - 1) in indexes for name, indexes in flagged.items()}
        quote, quote_lines = build_quote(ctx, rng, cfg, products, deal, quote_id, flags)
        quotes.append(quote)
        lines.extend(quote_lines)
    return quotes, lines


def reached_stage_in_window(ctx, deal, stage):
    """True if the deal entered `stage` inside the window. Older deals get no quote in this data."""
    return any(h["stage"] == stage and h["changed_at"].date() >= ctx.window_start for h in deal["history"])


def split_discount(rng, cfg, total_pct, use_quote_level):
    """Return (line discount, quote-level discount) that together give the deal's discount."""
    qld = cfg["quote_level_discount"]
    if total_pct <= 0 or not use_quote_level:
        return float(total_pct), 0
    quote_level = min(rng.randint(*qld["range"]), total_pct)
    line = PERCENT * (1 - (1 - total_pct / PERCENT) / (1 - quote_level / PERCENT))
    return round(line, 1), quote_level


def build_quote(ctx, rng, cfg, products, deal, quote_id, flags):
    config = deal["config"]
    line_disc, quote_disc = split_discount(rng, cfg, deal["discount_pct"], flags["quote_level_discount"])
    frequency = weighted_choice(rng, cfg["billing_frequency_mix"])
    auto_renew = rng.random() < cfg["auto_renew_share"]
    term = deal["term"]

    specs = []                                        # (product name, quantity)
    if config["seats"] > 0:
        tier_product = next(p for p in ctx.company["products"] if p["tier"] == config["tier"])
        specs.append((tier_product["name"], config["seats"]))
    for name in config["addons"]:
        quantity = config["support_seats"] if products[name]["unit"] == "seat_month" else 1
        specs.append((name, quantity))
    if config["onboarding"]:
        specs.append((config["onboarding"], 1))

    lines = [make_line(quote_id, products[name], quantity, line_disc, frequency, term, auto_renew)
             for name, quantity in specs]
    if flags["credit"]:
        lines.append(credit_line(rng, cfg, quote_id, lines, frequency, term, auto_renew))
    for number, line in enumerate(lines, start=1):
        line["line_number"] = number

    list_annual = sum(line_list_annual(l) for l in lines if l["kind"] == "recurring")
    net_annual = sum(l["line_value_eur"] for l in lines if l["kind"] == "recurring") * (1 - quote_disc / PERCENT)
    one_time = sum(l["line_value_eur"] for l in lines if l["kind"] == "one_time") * (1 - quote_disc / PERCENT)
    tcv = net_annual * term / MONTHS_PER_YEAR + one_time

    payment = deal["payment_terms"]
    if flags["missing_payment_terms"]:
        payment = None
    proposal_row = next(h for h in deal["history"] if h["stage"] == cfg["min_stage"])
    created = proposal_row["changed_at"].date() + days(rng.randint(*cfg["created_lag_days"]))
    created = min(created, ctx.window_end)
    if deal["end_dt"] is not None:
        created = min(created, deal["end_dt"].date())
    quote = {
        "quote_id": quote_id, "deal_id": deal["deal_id"], "account_id": deal["account_id"],
        "owner_ae_id": deal["owner_id"], "created_date": created, "status": quote_status(rng, cfg, deal),
        "currency": ctx.company["company"]["currency"], "payment_terms_days": payment,
        "quote_level_discount_pct": quote_disc, "term_months": term,
        "list_annual_recurring_eur": round(list_annual, 2), "net_annual_recurring_eur": round(net_annual, 2),
        "one_time_total_eur": round(one_time, 2), "total_contract_value_eur": round(tcv, 2),
    }
    return quote, lines


def make_line(quote_id, product, quantity, discount_pct, frequency, term, auto_renew):
    recurring = product["kind"] == "recurring"
    unit_price = round(product["list_price"] * (1 - discount_pct / PERCENT), 2)
    return {
        "quote_id": quote_id, "name": product["name"], "kind": product["kind"], "unit": product["unit"],
        "list_unit_price": product["list_price"], "unit_price": unit_price, "quantity": quantity,
        "line_discount_pct": discount_pct, "billing_frequency": frequency if recurring else None,
        "term_months": term if recurring else None, "auto_renew": auto_renew if recurring else None,
        "line_value_eur": round(unit_price * quantity * (MONTHS_PER_YEAR if product["unit"] == "seat_month" else 1), 2),
    }


def credit_line(rng, cfg, quote_id, lines, frequency, term, auto_renew):
    """A negative recurring line, for example a goodwill credit."""
    list_annual = sum(line_list_annual(l) for l in lines if l["kind"] == "recurring")
    amount = -round(list_annual * rng.uniform(*cfg["credit"]["share_of_list"]), 2)
    return {
        "quote_id": quote_id, "name": CREDIT_NAME, "kind": "recurring", "unit": "year",
        "list_unit_price": amount, "unit_price": amount, "quantity": 1, "line_discount_pct": 0.0,
        "billing_frequency": frequency, "term_months": term, "auto_renew": auto_renew, "line_value_eur": amount,
    }


def line_list_annual(line):
    multiplier = MONTHS_PER_YEAR if line["unit"] == "seat_month" else 1
    return line["list_unit_price"] * line["quantity"] * multiplier


def quote_status(rng, cfg, deal):
    rule = cfg["status_by_outcome"][deal["outcome"]]
    return rule if isinstance(rule, str) else weighted_choice(rng, rule)
