"""Create deals: legacy customer wins, the new-business flow and expansions on customers."""

from datetime import datetime

from .common import DAYS_PER_YEAR, PERCENT, WORKDAYS_PER_WEEK, add_months, at_time, days, poisson, weighted_choice
from .deal_config import (annual_list_value, build_expansion_config, build_new_config, draw_discount,
                          draw_terms)
from .lifecycle import simulate_deal

COHORT_LEGACY = "legacy_customer"
COHORT_PRE = "pre_window"
COHORT_IN = "in_window"


class AccountPool:
    """Tracks which accounts can take a new deal on a given day."""

    def __init__(self, ctx, accounts):
        self.cfg = ctx.cfg["flow"]
        self.by_segment = {}
        for account in accounts:
            account["customer_since"] = None
            account["busy_until"] = None
            self.by_segment.setdefault(account["segment_id"], []).append(account)

    def pick(self, rng, segment_id, day, virgin_only=False):
        pool = self.by_segment[segment_id]
        want_virgin = virgin_only or rng.random() < self.cfg["virgin_account_preference"]
        for _ in range(self.cfg["account_pick_tries"]):
            account = rng.choice(pool)
            if account["customer_since"] is not None:
                continue
            if want_virgin and account["busy_until"] is not None:
                continue
            busy = account["busy_until"]
            if busy is not None and busy + days(self.cfg["account_cooldown_days"]) >= day:
                continue
            return account
        return None

    def record(self, account, deal, window_end):
        end = deal["end_dt"].date() if deal["end_dt"] else window_end + days(1)
        account["busy_until"] = end
        if deal["outcome"] == "won":
            account["customer_since"] = end


def fit_odds(ctx, account):
    fit = ctx.cfg["win_model"]["fit_odds"]
    odds = fit["tooling"][account["current_tooling"]]
    if account["hiring_field_staff"] == "yes":
        odds *= fit["hiring_field_staff"]
    return odds


def new_deal_record(ctx, rng, account, owner_id, source, created, config=None):
    dc = ctx.cfg["deal_config"]
    band = account["size_band"]
    if config is None:
        config = build_new_config(ctx, rng, account, source)
    listed = annual_list_value(ctx, config)
    discount = draw_discount(rng, dc, band)
    term, payment = draw_terms(rng, dc, band)
    sdr = None
    if source == "outbound_sdr":
        sdr = rng.choice([p["id"] for p in ctx.company["team"] if p["role"] == "SDR"])
    return {
        "account": account, "account_id": account["account_id"], "owner_id": owner_id,
        "segment_id": account["segment_id"], "size_band": band, "source": source, "sdr_id": sdr,
        "created": created, "config": config, "list_annual": listed, "discount_pct": discount,
        "amount": int(round(listed * (1 - discount / PERCENT))), "term": term, "payment_terms": payment,
        "fit_odds": fit_odds(ctx, account),
    }


# ---------- new business ----------

def generate_new_business(ctx, accounts):
    """Legacy customer wins plus the day-by-day flow of new deals. Returns a list of deals."""
    rng = ctx.rng("deals")
    pool = AccountPool(ctx, accounts)
    deals = make_legacy_customers(ctx, rng, pool)

    flow = ctx.cfg["flow"]
    day = ctx.cfg["window"]["warmup_start"]
    while day <= ctx.window_end:
        if day.weekday() < WORKDAYS_PER_WEEK:
            mean = flow["new_business_per_weekday"] * flow["month_factor"][day.month]
            for _ in range(poisson(rng, mean)):
                deal = create_flow_deal(ctx, rng, pool, day)
                if deal is not None:
                    deals.append(deal)
        day += days(1)
    return deals


def create_flow_deal(ctx, rng, pool, day):
    flow = ctx.cfg["flow"]
    segment_id = weighted_choice(rng, flow["segment_share"])
    account = pool.pick(rng, segment_id, day)
    if account is None:
        return None
    source = weighted_choice(rng, flow["source_mix"][account["size_band"]])
    owner_id = account["owner_ae_id"]
    if rng.random() < flow["overflow_share"]:
        owner_id = rng.choice(flow["overflow_ae"][segment_id])
    deal = new_deal_record(ctx, rng, account, owner_id, source, at_time(day, rng, ctx.cfg))
    simulate_deal(ctx, rng, deal)
    if deal["outcome"] == "lost" and deal["end_dt"].date() < ctx.window_start:
        return None                                  # lost before the window: not kept
    deal["cohort"] = COHORT_PRE if day < ctx.window_start else COHORT_IN
    pool.record(account, deal, ctx.window_end)
    return deal


def make_legacy_customers(ctx, rng, pool):
    """Customers won before the window. Each has one closed-won deal."""
    flow = ctx.cfg["flow"]
    lookback = add_months(ctx.window_start, -ctx.cfg["window"]["legacy_lookback_months"])
    team = {p["id"]: p for p in ctx.company["team"]}
    deals = []
    attempts = 0
    while len(deals) < flow["legacy_customers"] and attempts < flow["legacy_customers"] * flow["legacy_attempts_per_customer"]:
        attempts += 1
        segment_id = weighted_choice(rng, flow["segment_share"])
        account = pool.pick(rng, segment_id, ctx.window_start, virgin_only=True)
        if account is None:
            continue
        owner = team[account["owner_ae_id"]]
        earliest = max(lookback, owner["start_date"] + days(ctx.cfg["window"]["legacy_min_days_after_ae_start"]))
        span = (ctx.window_start - earliest).days - 1
        if span < 0:
            continue                                # this AE had not been in seat long enough
        close_day = earliest + days(rng.randint(0, span))
        source = weighted_choice(rng, flow["source_mix"][account["size_band"]])
        deal = new_deal_record(ctx, rng, account, owner["id"], source, None)
        for _ in range(flow["legacy_retries"]):
            simulate_deal(ctx, rng, deal, forced_win=True, fixed_end=at_time(close_day, rng, ctx.cfg))
            if deal["created"].date() >= owner["start_date"]:
                break                               # the AE was already in seat when the deal began
        else:
            continue
        deal["cohort"] = COHORT_LEGACY
        pool.record(account, deal, ctx.window_end)
        deals.append(deal)
    return deals


# ---------- expansions ----------

def generate_expansions(ctx, customers):
    """Upsell deals on existing customers, opened before any churn or downgrade."""
    rng = ctx.rng("expansions")
    exp = ctx.cfg["expansion"]
    deals = []
    for cust in customers:
        rate = exp["rate_per_year"][cust["risk_type"]]
        first = max(ctx.window_start, cust["start_date"] + days(exp["min_tenure_days"]))
        last = ctx.window_end - days(exp["buffer_before_asof_days"])
        if cust["event_date"] is not None:
            last = min(last, cust["event_date"] - days(exp["buffer_before_event_days"]))
        if last <= first:
            continue
        count = poisson(rng, rate * (last - first).days / DAYS_PER_YEAR)
        offsets = sorted(rng.randint(0, (last - first).days) for _ in range(count))
        busy_until = first
        for offset in offsets:
            day = first + days(offset)
            if day <= busy_until:
                continue
            deal = create_expansion(ctx, rng, cust, day)
            deals.append(deal)
            busy_until = deal["end_dt"].date() + days(exp["gap_after_close_days"]) if deal["end_dt"] else ctx.window_end
    return deals


def create_expansion(ctx, rng, cust, day):
    account = cust["account"]
    config = build_expansion_config(ctx, rng, cust)
    deal = new_deal_record(ctx, rng, account, account["owner_ae_id"], "expansion", at_time(day, rng, ctx.cfg), config)
    deal["term"], deal["payment_terms"] = cust["term"], cust["payment_terms"]
    latest = None
    if cust["event_date"] is not None:
        latest = datetime.combine(cust["event_date"], datetime.min.time())
    simulate_deal(ctx, rng, deal, latest_win_end=latest)
    deal["cohort"] = COHORT_IN
    if deal["outcome"] == "won":
        cust["seats"] += config["seats"]
        cust["addons"] = cust["addons"] + config["addons"]
    return deal
