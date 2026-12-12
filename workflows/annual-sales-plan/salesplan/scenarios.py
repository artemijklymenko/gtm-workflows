"""Scenarios, sensitivity and the comparison of the two refinements."""
from . import baseline as B
from . import capacity as C
from . import quota as Q
from . import territory as T
from .config import with_overrides


def scenario_table(cfg, base, season, existing, hires, tgt):
    sc = cfg["scenarios"]
    base_p = C.params(cfg)
    defs = [("Base", base_p, "Plan as built."),
            ("Hiring slips one quarter", dict(base_p, slip=base_p["slip"] + sc["slip_months"]),
             "Every hire starts %d months later than planned." % sc["slip_months"]),
            ("Win rate down two points", dict(base_p, win_delta=base_p["win_delta"] - sc["win_rate_drop"]),
             "New-business win rate in every segment is %d points lower. Expansion is unchanged." % round(100 * sc["win_rate_drop"]))]
    rows = []
    for name, p, desc in defs:
        ev = C.evaluate(base, season, existing, hires, tgt, p)
        _, summ = C.plan_hires(cfg, base, season, existing, tgt, p, None)
        rows.append({"scenario": name, "description": desc, "capacity": ev["capacity"], "target": tgt["total"],
                     "shortfall": ev["shortfall"], "net_gap": tgt["total"] - ev["capacity"],
                     "hires_gap_alone_calls_for": sum(r["gap_hires"] for r in summ)})
    b0 = rows[0]["shortfall"]
    for r in rows:
        r["shortfall_vs_base"] = r["shortfall"] - b0
    return rows


def _shares(cfg, seg, new):
    sh = dict(cfg["target"]["segment_share"])
    others = sum(v for k, v in sh.items() if k != seg)
    rest = 1.0 - new
    return {k: (new if k == seg else v * rest / others) for k, v in sh.items()}


def sensitivity(cfg, data, base, season, existing, hires):
    """One assumption at a time. Metric: EUR by which capacity misses target with the base hiring plan held."""
    sen = cfg["sensitivity"]
    base_p = C.params(cfg)

    def ev_of(c=None, p=None, b=None, s=None):
        c = c or cfg
        b = b or base
        s = s or season
        t = C.targets(c, b)
        return C.evaluate(b, s, existing, hires, t, p or base_p)

    base_ev = ev_of()
    base_m = base_ev["shortfall"]
    items = []

    def add(name, low_label, high_label, lo_ev, hi_ev, basev):
        lo, hi = lo_ev["shortfall"], hi_ev["shortfall"]
        items.append({"assumption": name, "low_case": low_label, "high_case": high_label, "base_value": basev,
                      "shortfall_low": lo, "shortfall_high": hi, "shortfall_base": base_m,
                      "swing": abs(hi - lo),
                      "capacity_low": lo_ev["capacity"], "capacity_high": hi_ev["capacity"],
                      "capacity_swing": abs(hi_ev["capacity"] - lo_ev["capacity"])})

    g = sen["growth_rate"]
    add("Growth on baseline", "%d%%" % round(100 * g[0]), "%d%%" % round(100 * g[1]),
        ev_of(with_overrides(cfg, target={"growth_rate": g[0]})), ev_of(with_overrides(cfg, target={"growth_rate": g[1]})),
        "%d%%" % round(100 * cfg["target"]["growth_rate"]))
    a = sen["attrition_annual"]
    add("Annual attrition", "%d%%" % round(100 * a[0]), "%d%%" % round(100 * a[1]),
        ev_of(p=dict(base_p, attrition=a[0])), ev_of(p=dict(base_p, attrition=a[1])),
        "%d%%" % round(100 * cfg["capacity"]["attrition_annual"]))
    add("Ramp length", "one month faster", "one month slower",
        ev_of(p=dict(base_p, ramp=sen["ramp_faster"])), ev_of(p=dict(base_p, ramp=sen["ramp_slower"])), "six months")
    pm = sen["productivity_multiplier"]
    add("Productivity per slot", "%d%%" % round(100 * pm[1]), "%d%%" % round(100 * pm[0]),
        ev_of(p=dict(base_p, prod_mult=pm[1])), ev_of(p=dict(base_p, prod_mult=pm[0])), "FY2026 level")
    w = sen["win_rate_delta"]
    add("New-business win rate", "+%d points" % round(100 * w[1]), "%d points" % round(100 * w[0]),
        ev_of(p=dict(base_p, win_delta=w[1])), ev_of(p=dict(base_p, win_delta=w[0])), "FY2026 rates")
    add("Hire start", "as planned", "%d months later" % sen["hire_slip_months"][0],
        base_ev, ev_of(p=dict(base_p, slip=base_p["slip"] + sen["hire_slip_months"][0])), "March 2027")
    if cfg["capacity"]["seasonality"]:
        add("Seasonality by quarter", "on (as built)", "off (flat quarters)",
            base_ev, ev_of(p=dict(base_p, seasonal=False)), "on")
    c_thin = with_overrides(cfg, baseline={"thin_segment_won_deals": 0})
    b_thin = B.build(data, c_thin)
    add("Thin-segment blend", "as built", "off (use raw segment productivity)",
        base_ev, ev_of(c=c_thin, b=b_thin), "on")
    ls = cfg["target"]["segment_share"].get("LOG_ENT", 0.0)
    add("Logistics Enterprise share of target", "%d%%" % round(100 * (ls - 0.05)), "%d%%" % round(100 * (ls + 0.05)),
        ev_of(with_overrides(cfg, target={"segment_share": _shares(cfg, "LOG_ENT", ls - 0.05)})),
        ev_of(with_overrides(cfg, target={"segment_share": _shares(cfg, "LOG_ENT", ls + 0.05)})), "%d%%" % round(100 * ls))
    items.sort(key=lambda r: (-r["swing"], r["assumption"]))
    return items, base_m


def support_floor_table(cfg, base, season, existing, tgt, scored, p):
    """Hire count and shortfall at several territory support floors. Floor 0 means no territory limit."""
    rows = []
    for fl in cfg["sensitivity"]["support_floor"]:
        c = with_overrides(cfg, territory={"support_floor": fl})
        support = T.hire_support(base, scored, c, base["slots"])[0] if fl > 0 else None
        hires, summ = C.plan_hires(c, base, season, existing, tgt, p, support)
        ev = C.evaluate(base, season, existing, hires, tgt, p)
        names = sorted({h["segment"] for h in hires})
        rows.append({"floor": fl, "hires": len(hires), "segments": ";".join(names),
                     "shortfall": ev["shortfall"], "capacity": ev["capacity"]})
    return rows


def refinements(cfg, data, base, season, existing, hires, tgt, scored_on, terr_on, quota_on, factors):
    """Measure how much each refinement changes the plan. Returns rows and the name of the one that matters least."""
    base_p = C.params(cfg)
    # seasonality off: same hires, flat quarters
    ev_on = C.evaluate(base, season, existing, hires, tgt, base_p)
    ev_off = C.evaluate(base, season, existing, hires, tgt, dict(base_p, seasonal=False))
    h_off, _ = C.plan_hires(cfg, base, season, existing, tgt, dict(base_p, seasonal=False), None)
    h_on, _ = C.plan_hires(cfg, base, season, existing, tgt, base_p, None)
    d_cap = abs(ev_on["capacity"] - ev_off["capacity"])
    d_short = abs(ev_on["shortfall"] - ev_off["shortfall"])
    # expansion score off: territories and quotas redone
    c2 = with_overrides(cfg, territory={"expansion_score": False})
    sc2 = T.score_accounts(data, c2, base, factors)
    t2 = T.rebalance(data, c2, sc2, hires)
    q2 = Q.build(data, c2, t2, hires, tgt, base_p["ramp"])
    q_on = {r["rep_id"]: r["quota"] for r in quota_on["rows"]}
    q_off = {r["rep_id"]: r["quota"] for r in q2["rows"]}
    moved_quota = sum(abs(q_on[k] - q_off[k]) for k in q_on) / 2.0
    on_moves = {(m["account_id"], m["to"]) for m in terr_on["moves"]}
    off_moves = {(m["account_id"], m["to"]) for m in t2["moves"]}
    rows = [
        {"refinement": "Seasonality by quarter", "what_changes": "monthly phasing of capacity and the timing value of a hire",
         "eur_changed": d_cap, "pct_of_target": d_cap / tgt["total"],
         "detail": "Annual capacity differs by EUR %d, shortfall by EUR %d, hires the gap calls for: %d with it, %d without."
                   % (round(d_cap), round(d_short), len(h_on), len(h_off)),
         "accounts_or_hires_changed": abs(len(h_on) - len(h_off))},
        {"refinement": "Expansion potential score for customers", "what_changes": "which accounts move and what each AE's quota is",
         "eur_changed": moved_quota, "pct_of_target": moved_quota / tgt["total"],
         "detail": "Quota worth EUR %d changes hands. %d of %d moves differ." % (
             round(moved_quota), len(on_moves ^ off_moves), len(on_moves | off_moves)),
         "accounts_or_hires_changed": len(on_moves ^ off_moves)},
    ]
    least = min(rows, key=lambda r: r["eur_changed"])["refinement"]
    return rows, least
