"""One function per metric in metrics.yaml. Every table in the pack calls these and nothing else.

Populations are chosen by the caller (a list of deals). The population rule of each metric
is written in metrics.yaml and enforced here where it can be.
"""
import statistics

from . import cal
from .guard import Rate
from .load import STAGES, STAGE_INDEX, WON, LOST


class ImmatureCohort(ValueError):
    """A win rate was asked for a creation month that has not matured."""


def _need_mature(ctx, months):
    bad = [cal.label(m) for m in months if m not in ctx.mature]
    if bad:
        raise ImmatureCohort("Creation month(s) %s are younger than the maturity age of %d days. "
                             "A win rate is not defined for them." % (", ".join(bad), ctx.maturity_days))


def maturity_age_days(ctx):
    return ctx.maturity_days


def opportunities_created(ctx, start, end, deals=None):
    pool = ctx.nb if deals is None else deals
    return len(ctx.in_range(pool, start, end))


def pipeline_created(ctx, start, end, deals=None):
    pool = ctx.nb if deals is None else deals
    return sum(d.creation_amount for d in ctx.in_range(pool, start, end))


def win_rate_count(ctx, months, deals=None):
    _need_mature(ctx, months)
    pool = ctx.cohort(months) if deals is None else deals
    return Rate(sum(1 for d in pool if d.outcome == "won"), len(pool))


def win_rate_value(ctx, months, deals=None):
    _need_mature(ctx, months)
    pool = ctx.cohort(months) if deals is None else deals
    return Rate(sum(d.amount for d in pool if d.outcome == "won"), sum(d.amount for d in pool))


def cohort_won_share(ctx, month, age_months=None, deals=None):
    """Share of the cohort won by the end of calendar month `month + age_months` (or to date).

    Not a win rate. It is defined for any creation month and says nothing final until the cohort is mature.
    Returns None for an age that has not happened yet.
    """
    pool = ctx.by_month.get(month, []) if deals is None else deals
    if age_months is None:
        cutoff = ctx.as_of
    else:
        cutoff = cal.month_end(cal.add_months(month, age_months))
        if cal.add_months(month, age_months) > cal.month_start(ctx.as_of):
            return None
        cutoff = min(cutoff, ctx.as_of)
    won = sum(1 for d in pool if d.outcome == "won" and d.close <= cutoff)
    return Rate(won, len(pool))


def stage_conversion(ctx, months, stage_index, deals=None):
    """Reached stage_index+1 over reached stage_index. Index 4 (Negotiation) converts to Closed Won."""
    _need_mature(ctx, months)
    pool = ctx.cohort(months) if deals is None else deals
    entered = [d for d in pool if ctx.reach[d.deal_id] >= stage_index]
    advanced = [d for d in entered if ctx.reach[d.deal_id] >= stage_index + 1]
    return Rate(len(advanced), len(entered))


def time_in_stage_days(ctx, stage, deals):
    """Median days spent in a stage over completed passes (the deal moved on or was lost from it)."""
    spans = []
    for d in deals:
        h = d.history
        for a, b in zip(h, h[1:]):
            if a.to_stage == stage:
                spans.append((b.at - a.at).total_seconds() / 86400)
    return (statistics.median(spans), len(spans)) if spans else (None, 0)


def stage_moves_out_of_order(ctx, deals):
    """Counts of skipped stages, backward moves and repeated stages in the stage history."""
    skipped = backward = repeated = 0
    for d in deals:
        for m in d.history:
            if not m.from_stage or m.to_stage == LOST or m.from_stage == LOST:
                continue
            a, b = STAGE_INDEX[m.from_stage], STAGE_INDEX[m.to_stage]
            if b > a + 1:
                skipped += 1
            elif b < a:
                backward += 1
            elif b == a:
                repeated += 1
    return {"skipped": skipped, "backward": backward, "repeated": repeated}


def average_deal_size(ctx, start, end, deals=None):
    pool = ctx.nb if deals is None else deals
    won = [d for d in ctx.in_range(pool, start, end, "close") if d.outcome == "won"]
    return Rate(sum(d.amount for d in won), len(won))


def sales_cycle_days(ctx, start, end, deals=None):
    pool = ctx.nb if deals is None else deals
    won = [d for d in ctx.in_range(pool, start, end, "close") if d.outcome == "won"]
    days = [(d.close - d.created).days for d in won]
    return (statistics.median(days), len(days)) if days else (None, 0)


def sales_velocity(ctx, start, end, months):
    """EUR per day: opportunities per day, times win rate by count (matured cohorts), times average deal size, over median cycle days."""
    opps = opportunities_created(ctx, start, end)
    days_in_period = (end - start).days + 1
    wr = win_rate_count(ctx, months).value
    size = average_deal_size(ctx, start, end).value
    cycle, _ = sales_cycle_days(ctx, start, end)
    if wr is None or size is None or not cycle:
        return None
    return (opps / days_in_period) * wr * size / cycle


def quarterly_quota(ctx):
    annual = sum(r["quota"] for r in ctx.reps.values() if r["quota"])
    return annual / ctx.cfg["coverage"]["quarters_per_year"]


def pipeline_coverage(ctx, items, quarter):
    """Open pipeline dated in `quarter` over one quarter of quota.

    items: list of (amount, expected close date). quarter: (first day, last day).
    """
    first, last = quarter
    open_value = sum(a for a, e in items if first <= e <= last)
    quota = quarterly_quota(ctx)
    return {"pipeline": open_value, "quota": quota, "ratio": open_value / quota if quota else None}


def source_mix(ctx, start, end, deals=None):
    pool = ctx.in_range(ctx.nb if deals is None else deals, start, end)
    out = {}
    for s in ctx.cfg["population"]["new_business_sources"]:
        out[s] = Rate(sum(1 for d in pool if d.source == s), len(pool))
    return out


def cost_per_opportunity(ctx, source, months):
    """Spend over opportunities for the source over the given creation months. Months must all have a clean spend row."""
    spend = sum(ctx.spend.amount(source, m) for m in months)
    opps = sum(1 for m in months for d in ctx.by_month.get(m, []) if d.source == source)
    return Rate(spend, opps)


def cost_per_won_deal(ctx, source, months):
    _need_mature(ctx, months)
    spend = sum(ctx.spend.amount(source, m) for m in months)
    won = sum(1 for m in months for d in ctx.by_month.get(m, []) if d.source == source and d.outcome == "won")
    return Rate(spend, won)


def payback_months(ctx, source, months):
    """Cost per won deal over monthly gross profit of an average won deal. None with no wins."""
    cpw = cost_per_won_deal(ctx, source, months).value
    won = [d for m in months for d in ctx.by_month.get(m, []) if d.source == source and d.outcome == "won"]
    if cpw is None or not won:
        return None
    monthly_profit = (sum(d.amount for d in won) / len(won)) / 12 * ctx.cfg["economics"]["gross_margin"]
    return cpw / monthly_profit
