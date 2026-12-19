"""Leak finder: where conversion is furthest below the rest, ranked by the pipeline value now sitting there."""
from . import metrics
from .funnel import TRANSITIONS, stage_label
from .load import STAGES

FAMILIES = [("segment",), ("source",), ("segment", "source")]


def _key(d, fam):
    return tuple(getattr(d, a) for a in fam)


def find_leaks(ctx, months=None):
    """Return {'rows': [...], 'candidates': n, 'thin': n}. Cells under the minimum sample are counted, never ranked."""
    months = ctx.mature if months is None else months
    cfg = ctx.cfg["leaks"]
    pool = ctx.cohort(months)
    sources = ctx.cfg["population"]["new_business_sources"]
    open_now = [d for d in ctx.open_all if d.source in sources]
    rows, e2e, thin, tested = [], [], 0, 0
    for fam in FAMILIES:
        keys = sorted({_key(d, fam) for d in pool})
        for k in keys:
            cell = [d for d in pool if _key(d, fam) == k]
            rest = [d for d in pool if _key(d, fam) != k]
            c_all = metrics.win_rate_count(ctx, months, cell)
            r_all = metrics.win_rate_count(ctx, months, rest)
            if c_all.den < cfg["min_entered"] or r_all.den < cfg["min_entered"]:
                thin += 1
            else:
                tested += 1
                gap = r_all.value - c_all.value
                if gap >= cfg["min_gap"]:
                    opened = [d for d in open_now if _key(d, fam) == k]
                    value = sum(d.amount for d in opened)
                    e2e.append({"family": fam, "key": k, "stage_index": len(STAGES), "step": "Whole funnel, Discovery to Closed Won",
                                "cell": c_all, "rest": r_all, "gap": gap, "open_deals": len(opened), "open_value": value,
                                "at_stake": gap * value})
            for i in TRANSITIONS:
                c = metrics.stage_conversion(ctx, months, i, cell)
                r = metrics.stage_conversion(ctx, months, i, rest)
                if c.den < cfg["min_entered"] or r.den < cfg["min_entered"]:
                    thin += 1
                    continue
                tested += 1
                gap = r.value - c.value
                if gap < cfg["min_gap"]:
                    continue
                at_stage = [d for d in open_now if _key(d, fam) == k and d.stage == STAGES[i]]
                value = sum(d.amount for d in at_stage)
                rows.append({"family": fam, "key": k, "stage_index": i, "step": "%s to %s" % (STAGES[i], stage_label(i + 1)),
                             "cell": c, "rest": r, "gap": gap, "open_deals": len(at_stage), "open_value": value,
                             "at_stake": gap * value})
    rows.sort(key=lambda r: (-r["at_stake"], -r["gap"], r["family"], r["key"], r["stage_index"]))
    e2e.sort(key=lambda r: (-r["at_stake"], -r["gap"], r["family"], r["key"]))
    return {"rows": rows, "end_to_end": e2e, "tested": tested, "thin": thin}


def top_by_family(result, n):
    out = {}
    for fam in FAMILIES:
        out[fam] = [r for r in result["rows"] if r["family"] == fam][:n]
    return out
