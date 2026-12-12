"""Accounts: about 600 fictional companies with firmographic fields."""

from .common import clamp, days, lognormal_around, weighted_choice
from .names import INDUSTRIES, make_company_name
from .reference import covering_aes, segment_lookup

ACCOUNT_COLUMNS = [
    "account_id", "name", "segment_id", "industry", "employees", "country", "owner_ae_id",
    "is_customer", "created_date", "field_workers", "number_of_sites", "current_tooling",
    "hiring_field_staff",
]


def build_accounts(ctx):
    """Create all accounts. Dates and is_customer are filled in later, once deals exist."""
    rng = ctx.rng("accounts")
    cfg = ctx.cfg["accounts"]
    segments = segment_lookup(ctx.company)
    covering = covering_aes(ctx.company)
    taken = {}
    accounts = []

    for seg_id, count in cfg["per_segment"].items():
        seg = segments[seg_id]
        owners = covering[seg_id]
        for i in range(count):
            accounts.append(make_account(rng, cfg, seg, owners[i % len(owners)], taken))

    rng.shuffle(accounts)
    for number, account in enumerate(accounts, start=1):
        account["account_id"] = f"A{number:04d}"
    return accounts


def make_account(rng, cfg, seg, owner_id, taken):
    band = cfg["employees"][seg["size_band"]]
    employees = round(clamp(lognormal_around(rng, band["median"], band["sigma"]), band["min"], band["max"]))
    share = cfg["field_share_by_vertical"][seg["vertical"]] * rng.uniform(*cfg["field_share_noise"])
    field_workers = max(1, round(employees * min(share, cfg["field_share_max"])))
    sites = max(1, round(employees / rng.uniform(*cfg["employees_per_site"])))
    return {
        "name": make_company_name(rng, seg["vertical"], taken),
        "segment_id": seg["id"],
        "industry": rng.choice(INDUSTRIES[seg["vertical"]]),
        "employees": employees,
        "country": weighted_choice(rng, cfg["countries"]),
        "owner_ae_id": owner_id,
        "is_customer": False,
        "created_date": None,
        "field_workers": field_workers,
        "number_of_sites": sites,
        "current_tooling": weighted_choice(rng, cfg["current_tooling"]),
        "hiring_field_staff": "yes" if rng.random() < cfg["hiring_field_staff_share"] else "no",
        "size_band": seg["size_band"],   # working field, not written to the CSV
    }


def finish_accounts(ctx, accounts, deals):
    """Fill in created_date and is_customer from the deals. Returns the accounts, ordered by id."""
    rng = ctx.rng("account_dates")
    cfg = ctx.cfg["accounts"]
    first_deal, won = {}, {}
    for deal in deals:
        first_deal[deal["account_id"]] = min(first_deal.get(deal["account_id"], deal["created"]), deal["created"])
        if deal["outcome"] == "won":
            won[deal["account_id"]] = True

    idle_start, idle_end = cfg["idle_account_created_range"]
    idle_span = (idle_end - idle_start).days
    for account in sorted(accounts, key=lambda a: a["account_id"]):
        if account["account_id"] in first_deal:
            lead = rng.randint(*cfg["created_before_first_deal_days"])
            account["created_date"] = first_deal[account["account_id"]].date() - days(lead)
        else:
            account["created_date"] = idle_start + days(rng.randint(0, idle_span))
        account["is_customer"] = account["account_id"] in won
    return sorted(accounts, key=lambda a: a["account_id"])
