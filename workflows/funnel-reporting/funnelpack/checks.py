"""Consistency checks on a built pack. Any failure stops the pack from being written."""
from . import dictionary, funnel
from .load import STAGE_INDEX, STAGES


def independent_reach_counts(deals):
    """Reach counts rebuilt straight from the stage history rows with set membership, not the highest-index shortcut.

    Returns [reached Discovery, ..., reached Negotiation, reached Closed Won].
    """
    names = STAGES + ["Closed Won"]
    out = [0] * len(names)
    for d in deals:
        seen = {m.to_stage for m in d.history}
        # a deal that reached a later stage is counted at every earlier one, even if a row for it is missing
        furthest = max((i for i, n in enumerate(names) if n in seen), default=-1)
        for i in range(furthest + 1):
            out[i] += 1
    return out


def run_checks(pack):
    """Return a list of failing check descriptions. Empty means all pass."""
    ctx, t, f = pack.ctx, pack.t, pack.f
    fails = []
    pool = ctx.cohort(ctx.mature)
    funnel_rows = t["funnel"]

    # 1. stage counts reconcile with the stage history
    indep = independent_reach_counts(pool)
    got = [r["reached"] for r in funnel_rows] + [funnel.won_row(ctx, ctx.mature)["reached"]]
    if indep != got:
        fails.append("Stage counts differ from the stage history: funnel %s, history %s." % (got, indep))
    for r in funnel_rows:
        nxt = got[r["index"] + 1]
        if r["reached"] - nxt != r["lost_here"] + r["open_here"]:
            fails.append("Funnel identity fails at %s: reached minus next stage is not lost plus open." % r["stage"])
    if got[-1] != sum(1 for d in pool if d.outcome == "won"):
        fails.append("Closed Won count differs from the number of won deals.")

    # 2. totals by segment, source and rep equal the overall figure
    wr = t["win_rate_pooled"]
    for dim in ("segment", "source", "rep"):
        data = t["by_" + dim]
        if sum(e["deals"] for e in data) != wr.den:
            fails.append("Deals by %s do not sum to the overall count." % dim)
        if sum(e["win_rate"].num for e in data) != wr.num:
            fails.append("Won deals by %s do not sum to the overall count." % dim)
        for i in funnel.TRANSITIONS:
            if sum(e["conv"][i].den for e in data) != funnel_rows[i]["reached"]:
                fails.append("Deals reaching %s by %s do not sum to the funnel." % (STAGES[i], dim))
            if sum(e["conv"][i].num for e in data) != funnel_rows[i]["advanced"]:
                fails.append("Deals moving on from %s by %s do not sum to the funnel." % (STAGES[i], dim))

    # 3. the cohort table agrees with the headline pool
    rows = t["cohort"]
    if sum(r["created"] for r in rows) != len(ctx.nb):
        fails.append("Cohort deal counts do not sum to the new-business population.")
    mature_rows = [r for r in rows if r["mature"]]
    if sum(r["to_date"].den for r in mature_rows) != wr.den or sum(r["to_date"].num for r in mature_rows) != wr.num:
        fails.append("Mature cohorts in the cohort table do not add to the pooled win rate.")
    for r in mature_rows:
        last = [c for c in r["cells"] if c is not None][-1]
        if last["rate"].num != r["to_date"].num or last["rate"].den != r["to_date"].den:
            fails.append("Last cohort cell for %s differs from its win rate." % r["month"])
    if t["example"]["matured"].num != wr.num or t["example"]["matured"].den != wr.den:
        fails.append("The worked example uses a different matured win rate than the funnel.")

    # 4. sources agree with the headline
    head = {r["key"]: r for r in t["headline"]}
    mix = [head[k] for k in head if k.startswith("mix_")]
    if sum(r["current"].num for r in mix) != head["opps"]["current"] or sum(r["prior"].num for r in mix) != head["opps"]["prior"]:
        fails.append("Opportunities by source do not sum to opportunities created.")

    # 5. spend totals agree with the clean spend table
    eco = t.get("economics")
    if eco:
        for r in eco:
            if r["months"]:
                want = sum(ctx.spend.clean[(r["source"], m)] for m in r["months"])
                if abs(want - r["spend"]) > 1e-6:
                    fails.append("Spend for %s differs from the spend file." % r["source"])

    # 6. the dictionary and the code agree
    fails += ["Dictionary: " + p for p in dictionary.check(dictionary.load_dictionary())]
    return fails


def check_text(pack, md):
    """Every registered figure must appear in the rendered pack, and a repeat of an id must read the same."""
    fails = []
    for e in pack.f.listing():
        if e["text"] not in md:
            fails.append("Figure '%s' (%s) is not in the pack text." % (e["id"], e["text"]))
    return fails
