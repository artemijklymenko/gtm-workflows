"""This period against the prior period, each with the small-sample guard."""
from . import guard, metrics
from .guard import Rate


def _won_items(ctx, months):
    return [(d.amount, 1 if d.outcome == "won" else 0) for d in ctx.cohort(months)]


def _ratio(items):
    tot = sum(a for a, _ in items)
    return sum(a for a, w in items if w) / tot if tot else 0.0


def headline(ctx, prior_snapshot=None):
    """Rows for the headline table. Each row: key, label, unit, period labels, current, prior, verdict (or None)."""
    cfg = ctx.cfg
    (cs, ce), (ps, pe) = ctx.periods()
    rows = []
    seed = cfg["seed"]

    def add(key, label, unit, cur, prior, verdict, cur_n=None, prior_n=None, note=""):
        rows.append({"key": key, "label": label, "unit": unit, "current": cur, "prior": prior,
                     "verdict": verdict, "note": note, "cur_n": cur_n, "prior_n": prior_n})

    n1 = metrics.opportunities_created(ctx, cs, ce)
    n0 = metrics.opportunities_created(ctx, ps, pe)
    add("opps", "Opportunities created", "count", n1, n0, guard.judge_count(n1, n0, cfg), n1, n0)

    cur_amt = [d.creation_amount for d in ctx.in_range(ctx.nb, cs, ce)]
    pri_amt = [d.creation_amount for d in ctx.in_range(ctx.nb, ps, pe)]
    add("pipeline_created", "Pipeline created", "EUR", metrics.pipeline_created(ctx, cs, ce),
        metrics.pipeline_created(ctx, ps, pe), guard.judge_total(cur_amt, pri_amt, cfg), len(cur_amt), len(pri_amt))

    cp = ctx.cohort_periods()
    if cp:
        cm, pm = cp
        wc, wp = metrics.win_rate_count(ctx, cm), metrics.win_rate_count(ctx, pm)
        add("win_rate_count", "Win rate (by count)", "share", wc, wp, guard.judge_rate(wc, wp, cfg), int(wc.den), int(wp.den))
        vc, vp = metrics.win_rate_value(ctx, cm), metrics.win_rate_value(ctx, pm)
        add("win_rate_value", "Win rate (by value)", "share", vc, vp,
            guard.judge_bootstrap(_won_items(ctx, cm), _won_items(ctx, pm), _ratio, cfg, seed + 1),
            len(ctx.cohort(cm)), len(ctx.cohort(pm)))
    else:
        add("win_rate_count", "Win rate (by count)", "share", None, None, None)
        add("win_rate_value", "Win rate (by value)", "share", None, None, None)

    def won(s, e):
        return [d for d in ctx.in_range(ctx.nb, s, e, "close") if d.outcome == "won"]

    wc_, wp_ = won(cs, ce), won(ps, pe)
    avg = lambda items: sum(items) / len(items)  # noqa: E731
    add("avg_deal", "Average deal size", "EUR", metrics.average_deal_size(ctx, cs, ce), metrics.average_deal_size(ctx, ps, pe),
        guard.judge_bootstrap([d.amount for d in wc_], [d.amount for d in wp_], avg, cfg, seed + 2), len(wc_), len(wp_))
    import statistics
    cyc_c = [(d.close - d.created).days for d in wc_]
    cyc_p = [(d.close - d.created).days for d in wp_]
    add("cycle", "Sales cycle length (median days)", "days", metrics.sales_cycle_days(ctx, cs, ce)[0],
        metrics.sales_cycle_days(ctx, ps, pe)[0],
        guard.judge_bootstrap(cyc_c, cyc_p, statistics.median, cfg, seed + 3), len(cyc_c), len(cyc_p))

    pooled = ctx.mature
    add("velocity", "Sales velocity", "EUR per day", metrics.sales_velocity(ctx, cs, ce, pooled),
        metrics.sales_velocity(ctx, ps, pe, pooled), None,
        note="Not tested: a product of four inputs, each tested above. Win rate pooled over all mature months for both periods.")

    from . import cal
    nxt = cal.quarter_after(ctx.as_of)
    now_items = [(d.amount, d.expected) for d in ctx.open_all if d.expected is not None]
    cov_now = metrics.pipeline_coverage(ctx, now_items, nxt)
    cov_then = None
    if prior_snapshot:
        qthen = cal.quarter_after(ctx.pack_date - __import__("datetime").timedelta(days=7 * 13))
        cov_then = metrics.pipeline_coverage(ctx, [(r["amount"], r["expected"]) for r in prior_snapshot], qthen)
    add("coverage", "Pipeline coverage, next quarter", "ratio", cov_now, cov_then, None,
        note="Point in time, not a sample, so no change call. Prior figure is the snapshot 13 weeks ago, for the quarter that followed it.")

    mix_c = metrics.source_mix(ctx, cs, ce)
    mix_p = metrics.source_mix(ctx, ps, pe)
    for s, r in mix_c.items():
        add("mix_" + s, "Source mix: %s" % s, "share", r, mix_p[s], guard.judge_rate(r, mix_p[s], cfg), int(r.den), int(mix_p[s].den))
    return rows


def guard_in_action(rows):
    """The row that looked like a change but was stopped by the guard. Largest apparent move first."""
    cand = [r for r in rows if r["verdict"] is not None and r["verdict"].looked_big and not r["verdict"].called]
    if not cand:
        return None
    return max(cand, key=lambda r: (abs(r["verdict"].relative), r["key"]))
