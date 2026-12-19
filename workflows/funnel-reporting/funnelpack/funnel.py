"""Stage funnel, time in stage, and the same by segment, source and rep. Every figure comes from metrics.py."""
import datetime as dt

from . import metrics
from .load import STAGES, WON

TRANSITIONS = list(range(len(STAGES)))  # 0 Discovery to Qualified ... 4 Negotiation to Closed Won


def stage_label(i):
    return STAGES[i] if i < len(STAGES) else WON


def funnel_table(ctx, months, deals=None):
    """One row per stage: reached, moved on, conversion, median days in stage, lost here, still open here."""
    pool = ctx.cohort(months) if deals is None else deals
    rows = []
    for i in TRANSITIONS:
        conv = metrics.stage_conversion(ctx, months, i, pool)
        med, n_pass = metrics.time_in_stage_days(ctx, STAGES[i], pool)
        at = [d for d in pool if ctx.reach[d.deal_id] == i]
        rows.append({
            "stage": STAGES[i], "index": i,
            "reached": int(conv.den), "advanced": int(conv.num), "rate": conv.value,
            "median_days": med, "passes": n_pass,
            "lost_here": sum(1 for d in at if d.outcome == "lost"),
            "open_here": sum(1 for d in at if d.outcome == "open"),
            "thin": conv.den < ctx.cfg["thin_cell_min_entered"],
        })
    return rows


def won_row(ctx, months, deals=None):
    pool = ctx.cohort(months) if deals is None else deals
    won = [d for d in pool if d.outcome == "won"]
    return {"stage": WON, "reached": len(won)}


def stale_open(ctx, months, deals=None):
    """Open deals in the cohort with no stage change for the configured number of days."""
    pool = ctx.cohort(months) if deals is None else deals
    limit = dt.timedelta(days=ctx.cfg["stale_open_days"])
    cutoff = dt.datetime.combine(ctx.as_of, dt.time(23, 59, 59))
    opens = [d for d in pool if d.outcome == "open"]
    stale = [d for d in opens if cutoff - d.history[-1].at > limit]
    return len(opens), len(stale)


def dimension_getters(ctx, ds_segments):
    return {
        "segment": (lambda d: d.segment, lambda k: ds_segments.get(k, k)),
        "source": (lambda d: d.source, lambda k: k),
        "rep": (lambda d: d.owner, lambda k: ctx.reps.get(k, {}).get("name", k)),
    }


def by_dimension(ctx, months, getter, label):
    """Rows by key: deals created, conversion at each step, win rate by count. Sorted by key."""
    pool = ctx.cohort(months)
    keys = sorted({getter(d) for d in pool})
    out = []
    for k in keys:
        sub = [d for d in pool if getter(d) == k]
        convs = [metrics.stage_conversion(ctx, months, i, sub) for i in TRANSITIONS]
        wr = metrics.win_rate_count(ctx, months, sub)
        out.append({"key": k, "label": label(k), "deals": len(sub), "conv": convs, "win_rate": wr})
    return out
