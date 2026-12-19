"""Source economics on mature creation months with a clean spend row."""
from . import metrics


def source_economics(ctx):
    """One row per source. None when there is no spend table."""
    if ctx.spend is None:
        return None
    rows = []
    for s in ctx.cfg["population"]["new_business_sources"]:
        months = [m for m in ctx.mature if ctx.spend.usable(s, m)]
        dropped = [m for m in ctx.mature if not ctx.spend.usable(s, m)]
        if not months:
            rows.append({"source": s, "months": [], "dropped": dropped})
            continue
        cpo = metrics.cost_per_opportunity(ctx, s, months)
        cpw = metrics.cost_per_won_deal(ctx, s, months)
        won = [d for m in months for d in ctx.by_month[m] if d.source == s and d.outcome == "won"]
        rows.append({"source": s, "months": months, "dropped": dropped, "spend": cpo.num, "opps": int(cpo.den),
                     "cost_per_opp": cpo.value, "won": int(cpw.den), "cost_per_won": cpw.value,
                     "avg_won": (sum(d.amount for d in won) / len(won)) if won else None,
                     "payback": metrics.payback_months(ctx, s, months),
                     "thin": cpw.den < ctx.cfg["economics"]["min_won_for_cost_per_won"]})
    return rows
