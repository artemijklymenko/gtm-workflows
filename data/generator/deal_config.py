"""What a deal contains (seats, tier, add-ons), what it lists at, and its commercial terms."""

from .common import MONTHS_PER_YEAR, weighted_choice
from .reference import product_lookup

SUPPORT = "Premium Support"


def seat_price(ctx, tier):
    for product in ctx.company["products"]:
        if product["tier"] == tier:
            return product["list_price"]
    raise KeyError(tier)


def build_new_config(ctx, rng, account, source):
    """Seats, tier and add-ons for a new customer deal."""
    cfg = ctx.cfg["deal_config"]
    band = account["size_band"]
    tier = weighted_choice(rng, cfg["tier_mix"][band])
    seats = account["field_workers"] * rng.uniform(*cfg["seat_ratio"][band])
    if source == "partner":
        seats *= cfg["partner_seat_multiplier"]
    seats = min(cfg["max_seats"], max(cfg["min_seats"], round(seats)))
    addons = [name for name, chance in cfg["addon_attach"][band].items() if rng.random() < chance]
    onboarding = None
    if rng.random() < cfg["onboarding_attach"]:
        onboarding = "Onboarding Package Enterprise" if band == "Enterprise" else "Onboarding Package Standard"
    return {
        "tier": tier,
        "seats": seats,
        "addons": addons,
        "support_seats": seats if SUPPORT in addons else 0,
        "onboarding": onboarding,
    }


def build_expansion_config(ctx, rng, customer):
    """Either more seats, or one add-on the customer does not own yet."""
    exp = ctx.cfg["expansion"]
    all_addons = list(ctx.cfg["deal_config"]["addon_attach"]["Mid-Market"])
    available = [name for name in all_addons if name not in customer["addons"]]
    if not available or rng.random() < exp["seat_add_share"]:
        seats = max(exp["min_seat_add"], round(customer["seats"] * rng.uniform(*exp["seat_add_fraction"])))
        support = seats if SUPPORT in customer["addons"] else 0
        return {"tier": customer["tier"], "seats": seats, "addons": [], "support_seats": support, "onboarding": None}
    name = rng.choice(available)
    support = customer["seats"] if name == SUPPORT else 0
    return {"tier": customer["tier"], "seats": 0, "addons": [name], "support_seats": support, "onboarding": None}


def annual_list_value(ctx, config):
    """Annual recurring list value of a configuration, before any discount."""
    products = product_lookup(ctx.company)
    total = config["seats"] * seat_price(ctx, config["tier"]) * MONTHS_PER_YEAR
    for name in config["addons"]:
        product = products[name]
        if product["unit"] == "seat_month":
            total += product["list_price"] * config["support_seats"] * MONTHS_PER_YEAR
        else:
            total += product["list_price"]
    return total


def draw_discount(rng, cfg, band):
    """Percent discount. Most are small. A few are deep."""
    if rng.random() < cfg["deep_discount_share"]:
        return rng.choice(cfg["deep_discount_values"])
    return weighted_choice(rng, cfg["discount_levels"][band])


def draw_terms(rng, cfg, band):
    """Contract months and payment days for a size band."""
    return (weighted_choice(rng, cfg["contract_term_mix"][band]),
            weighted_choice(rng, cfg["payment_terms_mix"][band]))
