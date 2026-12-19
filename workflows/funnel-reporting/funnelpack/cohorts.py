"""The creation-month by months-since-creation table."""
from . import cal, metrics

MAX_AGE = 11


def cohort_table(ctx):
    """Rows by creation month. Each cell: None (has not happened), or dict with rate and a settled flag."""
    rows = []
    for m in ctx.months:
        cells = []
        for k in range(MAX_AGE + 1):
            r = metrics.cohort_won_share(ctx, m, k)
            if r is None:
                cells.append(None)
                continue
            cutoff = min(cal.month_end(cal.add_months(m, k)), ctx.as_of)
            settled = (cutoff - cal.month_end(m)).days >= ctx.maturity_days
            cells.append({"rate": r, "settled": settled})
        last = metrics.cohort_won_share(ctx, m)
        rows.append({"month": m, "created": len(ctx.by_month[m]), "cells": cells, "mature": m in ctx.mature,
                     "to_date": last})
    return rows


def maturity_example(ctx):
    """The worked example: the same formula on young and on mature cohorts."""
    young = [m for m in ctx.months if m not in ctx.mature][-3:]
    young_pool = ctx.cohort(young)
    won_young = sum(1 for d in young_pool if d.outcome == "won")
    from .guard import Rate
    naive = Rate(won_young, len(young_pool))
    matured = metrics.win_rate_count(ctx, ctx.mature)
    all_months = Rate(sum(1 for d in ctx.nb if d.outcome == "won"), len(ctx.nb))
    return {"young_months": young, "naive": naive, "matured": matured, "all_created": all_months}
