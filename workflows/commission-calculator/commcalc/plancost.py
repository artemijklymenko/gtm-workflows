"""The plan cost view: cost as a share of bookings at different attainment levels, and what each component moves."""
from dataclasses import replace
from decimal import Decimal

from .common import add_months, dec, month_of, months_between, quarter_of
from .crediting import quota_for
from .engine import Ledger, compute_month
from .inputs import build_context


def run_lines(ctx):
    ledger, state = Ledger(), {}
    for m in months_between(ctx.cfg["first_attainment_month"], ctx.cfg["last_month"]):
        lines, state = compute_month(ctx, m, state, ledger)
        ledger.add(lines)
    return ledger.lines


def rebuild(ctx, deals=None):
    """The same context with different deals and with the late changes, churn, disputes and approvals left out."""
    from .engine import Ctx
    deals = deals if deals is not None else list(ctx.deals.values())
    c = Ctx(ctx.cfg, ctx.plan, ctx.reps, deals, ctx.qualified, [], [], [], {}, ctx.all_deal_ids)
    return c


def in_window(ctx):
    return [d for d in ctx.deals.values() if not d.pre_window]


def team_quota(ctx):
    """Quota for the twelve months: each AE with a quota, for the months of the window they are in role."""
    cfg = ctx.cfg
    months = months_between(cfg["first_statement_month"], cfg["last_month"])
    total = Decimal(0)
    for rep in ctx.reps.values():
        if rep.role != "Account Executive" or rep.quota is None:
            continue
        n = len(months)
        if rep.start_date:
            first_full = rep.start_date if rep.start_date.day == 1 else add_months(rep.start_date.replace(day=1), 1)
            n = len([m for m in months if m >= month_of(first_full)])
        total += rep.quota * Decimal(n) / Decimal(12)
    return total


def bookings(deals):
    return sum((d.amount for d in deals), Decimal(0))


def cost_of(ctx, deals=None):
    c = rebuild(ctx, deals)
    lines = run_lines(c)
    return sum((dec(x["amount_eur"]) for x in lines), Decimal(0))


def curve(ctx):
    levels = [Decimal(str(x)) for x in ctx.cfg["cost_curve"]["levels"]]
    base_deals = list(ctx.deals.values())
    win = [d for d in base_deals if not d.pre_window]
    tq = team_quota(ctx)
    actual_att = bookings(win) / tq
    rows = []
    # scenario A: every deal scaled by one factor, so the team lands on the level and the spread between reps stays
    # scenario B: each AE's quarter is scaled to land exactly on the level
    credit = {}
    for d in base_deals:
        ae_credit = d.amount * (d.plan["ae"]["short_term_factor"] if d.term < d.plan["ae"]["short_term_months"] else 1)
        if d.sdr_id:
            ae_credit *= 1 - d.plan["sdr"]["credit_share"]
        credit[(d.owner_id, quarter_of(d.close_date))] = credit.get((d.owner_id, quarter_of(d.close_date)), Decimal(0)) + ae_credit
    for lv in levels:
        f = lv / actual_att
        a_deals = [replace(d, amount=d.amount * f) if not d.pre_window else d for d in base_deals]
        b_deals = []
        for d in base_deals:
            q = quarter_of(d.close_date)
            quota = quota_for(ctx.reps[d.owner_id], q, ctx.plan)
            if quota is None or credit[(d.owner_id, q)] == 0:
                b_deals.append(d)
            else:
                b_deals.append(replace(d, amount=d.amount * lv * quota / credit[(d.owner_id, q)]))
        ca, cb = cost_of(ctx, a_deals), cost_of(ctx, b_deals)
        ba = bookings([d for d in a_deals if not d.pre_window])
        bb = bookings([d for d in b_deals if not d.pre_window])
        rows.append({"team_attainment_pct": str(lv * 100), "spread_cost_eur": str(ca.quantize(Decimal("0.01"))), "spread_bookings_eur": str(ba.quantize(Decimal("0.01"))),
                     "spread_cost_pct": str((ca / ba * 100).quantize(Decimal("0.01"))), "even_cost_eur": str(cb.quantize(Decimal("0.01"))),
                     "even_bookings_eur": str(bb.quantize(Decimal("0.01"))), "even_cost_pct": str((cb / bb * 100).quantize(Decimal("0.01")))})
    return rows, actual_att


COMPONENT_OF_TOKEN = {"T1": "base_and_tiers", "T2": "base_and_tiers", "T3": "base_and_tiers", "T4": "base_and_tiers", "EXP": "expansion",
                      "BON": "multiyear_bonus", "QUAL": "sdr_qualified", "SDR": "sdr_sourced_share", "MGR": "manager_override", "RAMP": "ramp_guarantee"}


def _count_rules(cfg, name):
    return len(cfg["rule_components"][name])


def count_tests(cfg, name):
    """How many tests name this component, by the keywords in config.yaml."""
    import re
    words = cfg["component_test_keywords"][name]
    n = 0
    for p in sorted((cfg["_build"] / "tests").glob("test_*.py")):
        for t in re.findall(r"^def (test_\w+)", p.read_text(encoding="utf-8"), flags=re.M):
            if any(w in t for w in words):
                n += 1
    return n


def components(cfg, actual_total, held_euros):
    """What each plan component moves in euros, measured by switching it to a neutral setting and re-running."""
    zero = Decimal(0)

    def edit(fn):
        def f(plan):
            for v in plan.versions:
                fn(v)
        return f

    def neutral_expansion(d):
        return replace(d, source="inbound") if d.source == "expansion" else d

    what_if = {
        "expansion": (None, neutral_expansion),
        "multiyear_bonus": (edit(lambda v: v["ae"].__setitem__("multiyear_bonus_per_extra_year", zero)), None),
        "short_term_factor": (edit(lambda v: v["ae"].__setitem__("short_term_factor", Decimal(1))), None),
        "ramp_guarantee": (edit(lambda v: v["ae"].__setitem__("ramp_guarantee_eur", zero)), None),
        "sdr_qualified": (edit(lambda v: v["sdr"].__setitem__("qualified_fixed_eur", zero)), None),
        "sdr_split_and_tail": (edit(lambda v: (v["sdr"].__setitem__("credit_share", zero), v["sdr"].__setitem__("sourced_rate", zero))), None),
        "manager_override": (edit(lambda v: v["manager"].__setitem__("team_rate", zero)), None),
        "base_and_tiers": (edit(lambda v: (v["ae"].__setitem__("accel_multiplier", Decimal(1)), v["ae"].__setitem__("super_multiplier", Decimal(1)),
                                           v["ae"].__setitem__("low_multiplier", Decimal(1)))), None),
    }
    rows = []
    for name, (pe, de) in what_if.items():
        ctx = build_context(cfg, plan_edit=pe, deal_edit=de)
        c = rebuild(ctx)
        total = sum((dec(x["amount_eur"]) for x in run_lines(c)), Decimal(0))
        base_ctx = rebuild(build_context(cfg))
        base_total = sum((dec(x["amount_eur"]) for x in run_lines(base_ctx)), Decimal(0))
        moved = abs(base_total - total)
        rows.append({"component": name, "euros_moved": moved})
    rows.append({"component": "clawback", "euros_moved": abs(actual_total["clawback"])})
    rows.append({"component": "large_deal_review", "euros_moved": held_euros})
    for r in rows:
        r["rules"] = _count_rules(cfg, r["component"])
        r["tests"] = count_tests(cfg, r["component"])
        r["euros_per_rule_or_test"] = (r["euros_moved"] / (r["rules"] + r["tests"])).quantize(Decimal("0.01"))
        r["euros_moved"] = r["euros_moved"].quantize(Decimal("0.01"))
    return sorted(rows, key=lambda r: (r["euros_per_rule_or_test"], r["component"]))
