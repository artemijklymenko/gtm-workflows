"""Backtest: did alerted accounts open a new deal within the window more often than comparable accounts that were not?

The decisions come from the pipeline, which runs in arrival order and may use only what was known then (the mutation
test proves it). This module looks FORWARD from each decision to the deals created afterwards. That is the point of
a backtest, and it is the only place that does.

Comparable accounts: on the same date, in the same fit band, known, not a customer, no open deal, not do-not-contact,
not alerted in the last 14 days. A shuffle test then picks the same number of accounts at random from that pool,
many times, and counts how often chance alone gives at least as many deals.
"""
import math
import random
from collections import defaultdict
from datetime import date, datetime, timedelta

from .scoring import fit_band, fit_points
from .suppress import Suppressor


def new_business_dates(ctx, cfg):
    """Created dates of new-business deals per account (expansion deals are not counted as a new deal)."""
    skip = set(cfg["backtest"]["new_deal_excludes_sources"])
    return {a: sorted(d["created"] for d in deals if d["source"] not in skip) for a, deals in ctx.deals_by_account.items()}


def hit(dates, day, window_days):
    """A new deal created after `day` and no later than `day` plus the window."""
    end = day + timedelta(days=window_days)
    return any(day < c <= end for c in dates)


def wilson(k, n, z):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


HALF_SPLIT = date(2026, 6, 1)    # first half: arrivals before this date, second half: on or after it


def half_of(day):
    return "first half" if day < HALF_SPLIT else "second half"


def last_unit_date(cfg):
    return cfg["window"]["end"] - timedelta(days=cfg["backtest"]["outcome_window_days"])


def units_from_result(result, cfg):
    """Two unit lists, each (account, date, type): signals that cleared suppression, and alerts (instant or digest)."""
    eligible, alerted = set(), []
    for d in result["decisions"]:
        if d["final_stage"] in ("scoring", "routing", "alert") and d["account_id"]:
            eligible.add((d["account_id"], datetime.fromisoformat(d["arrived_at"]).date(), d["type"]))
    for a in result["alerts"]:
        alerted.append((a["account_id"], a["arrived_at"].date(), a["type"]))
    return sorted(eligible), sorted(alerted)


def build_pools(ctx, cfg, days, alerts, nb_dates):
    """For each date: band -> list of (account, hit flag) for accounts that could have been alerted that day."""
    sup = Suppressor(ctx, cfg)
    recent = cfg["suppression"]["recently_alerted_days"]
    win = cfg["backtest"]["outcome_window_days"]
    alert_days = defaultdict(list)
    for acct, day, _ in alerts:
        alert_days[acct].append(day)
    bands = {a: fit_band(fit_points(acc, cfg), cfg) for a, acc in ctx.accounts.items()}
    pools = {}
    for day in sorted(days):
        by_band = defaultdict(list)
        for acct in sorted(ctx.accounts):
            if not sup.eligible_without_signal(acct, day):
                continue
            if any(0 < (day - d).days <= recent for d in alert_days.get(acct, [])):
                continue
            by_band[bands[acct]].append((acct, hit(nb_dates.get(acct, []), day, win)))
        pools[day] = by_band
    return pools, bands


def evaluate_group(units, pools, bands, cfg, name):
    """Exact counts, matched comparison, interval and shuffle test for one group of (account, date) units."""
    b = cfg["backtest"]
    units = sorted(set((a, d) for a, d, *_ in units))
    strata = defaultdict(list)
    for a, d in units:
        strata[(d, bands[a])].append(a)
    n = hits = 0
    ctrl_n = ctrl_hits = 0
    expected = 0.0
    matched_units = 0
    skipped = 0
    perm = []
    for (d, band), accts in sorted(strata.items()):
        pool = pools[d][band]
        flags = {a: h for a, h in pool}
        in_pool = [a for a in accts if a in flags]
        skipped += len(accts) - len(in_pool)
        k = len(in_pool)
        if k == 0:
            continue
        n += k
        hits += sum(flags[a] for a in in_pool)
        members = set(in_pool)
        controls = [h for a, h in pool if a not in members]
        ctrl_n += len(controls)
        ctrl_hits += sum(controls)
        if controls:
            expected += k * sum(controls) / len(controls)
            matched_units += k
        perm.append((k, [int(h) for _, h in pool]))
    rate = hits / n if n else 0.0
    lo, hi = wilson(hits, n, b["interval_z"])
    exp_rate = expected / matched_units if matched_units else float("nan")
    rng = random.Random(f"{b['permutation_seed']}:{name}")
    P = b["permutations"]
    sims = [0] * P
    fixed = 0
    for k, flags in perm:
        N, H = len(flags), sum(flags)
        if H == 0:
            continue
        if k >= N or H == N:
            fixed += min(k, N) if H == N else H
            continue
        if k == 1:
            p = H / N
            draws = [rng.random() for _ in range(P)]
            sims = [s + (x < p) for s, x in zip(sims, draws)]
        else:
            sims = [s + sum(rng.sample(flags, k)) for s in sims]
    sims = sorted(s + fixed for s in sims)
    at_least = sum(1 for s in sims if s >= hits)
    return {"name": name, "units": n, "hits": hits, "rate": rate, "ci": (lo, hi), "ctrl_units": ctrl_n, "ctrl_hits": ctrl_hits,
            "ctrl_rate": ctrl_hits / ctrl_n if ctrl_n else float("nan"), "matched_rate": exp_rate,
            "lift": rate / exp_rate if exp_rate and exp_rate == exp_rate else float("nan"),
            "null_mean_hits": sum(sims) / P, "null_max_hits": sims[-1], "null_hi_hits": sims[int(0.975 * P) - 1], "null_hi_lift": (sims[int(0.975 * P) - 1] / n) / exp_rate if n and exp_rate else float("nan"),
            "p_value": (1 + at_least) / (1 + P), "permutations": P, "not_in_pool": skipped, "small": n < b["small_sample_units"]}


def alerted_vs_cleared(eligible, alerted, nb, cfg):
    """Alerted account-days against account-days that cleared suppression and were not alerted (scored below the threshold).

    No comparison pool and no matching: both groups carry a signal that cleared dedupe and suppression. This asks whether
    the scoring step picked better account-days than 'alert on everything that clears suppression'. Units are (account, day, type).
    A label shuffle gives the chance of a difference this large between two groups of these sizes."""
    b = cfg["backtest"]
    win = b["outcome_window_days"]
    alert_days = {(a, d) for a, d, _ in alerted}
    groups = {"alerted": sorted({(a, d) for a, d, _ in alerted}),
              "cleared, not alerted": sorted({(a, d) for a, d, _ in eligible if (a, d) not in alert_days})}

    def stats(units):
        flags = [hit(nb.get(a, []), d, win) for a, d in units]
        n, k = len(flags), sum(flags)
        lo, hi = wilson(k, n, b["interval_z"])
        return {"units": n, "hits": k, "rate": k / n if n else float("nan"), "ci": (lo, hi), "flags": flags}

    out = {g: stats(u) for g, u in groups.items()}
    x, y = out["alerted"]["flags"], out["cleared, not alerted"]["flags"]
    P = b["permutations"]
    if x and y:
        obs = out["alerted"]["rate"] - out["cleared, not alerted"]["rate"]
        rng = random.Random(f"{b['permutation_seed']}:alerted-vs-cleared")
        pooled, ge, lo_ge = x + y, 0, 0
        for _ in range(P):
            rng.shuffle(pooled)
            diff = sum(pooled[:len(x)]) / len(x) - sum(pooled[len(x):]) / len(y)
            ge += diff >= obs
            lo_ge += diff <= obs
        p_at_least, p_at_most = (1 + ge) / (1 + P), (1 + lo_ge) / (1 + P)
    else:
        # One group is empty (for example with alert_threshold at 0, nothing scores below it): no difference and no shuffle.
        obs = p_at_least = p_at_most = None
    by_type = {}
    for typ in cfg["signal_types"]:
        a_t = sorted({(a, d) for a, d, ty in alerted if ty == typ})
        c_t = sorted({(a, d) for a, d, ty in eligible if ty == typ and (a, d) not in alert_days})
        by_type[typ] = {"alerted": stats(a_t), "cleared, not alerted": stats(c_t)}
    for g in out.values():
        g.pop("flags")
    for r in by_type.values():
        for g in r.values():
            g.pop("flags")
    return {"groups": out, "difference": obs, "p_at_least": p_at_least, "p_at_most": p_at_most, "by_type": by_type}


def first_alert_per_account(units):
    """One unit per account: its first alert (by date, then type) among `units`, each (account, date, type)."""
    first = {}
    for u in sorted(units, key=lambda u: (u[1], u[2], u[0])):
        first.setdefault(u[0], u)
    return sorted(first.values())


def run_backtest(result, ctx, cfg, groups_only=None):
    """Evaluate the rule as a whole and each signal type, on alerts and on signals that cleared suppression."""
    last = last_unit_date(cfg)
    eligible, alerted = units_from_result(result, cfg)
    all_elig_n, all_alert_n = len(eligible), len(alerted)
    eligible = [u for u in eligible if u[1] <= last]
    alerted_in = [u for u in alerted if u[1] <= last]
    nb = new_business_dates(ctx, cfg)
    days = {d for _, d, _ in eligible} | {d for _, d, _ in alerted_in}
    pools, bands = build_pools(ctx, cfg, days, alerted, nb)
    out = {"last_date": last, "alerts_total": all_alert_n, "alerts_in_window": len(alerted_in), "eligible_total": all_elig_n,
           "eligible_in_window": len(eligible), "alerts": {}, "eligible": {}, "pools": pools, "bands": bands,
           "alerted_in_window": alerted_in, "eligible_units": eligible}
    out["alerted_vs_cleared"] = alerted_vs_cleared(eligible, alerted_in, nb, cfg)
    out["halves"] = {}
    for half in ("first half", "second half"):
        out["halves"][half] = {}
        for g in ["all"] + list(cfg["signal_types"]):
            sel = (lambda u: True) if g == "all" else (lambda u, g=g: u[2] == g)
            out["halves"][half][g] = evaluate_group([u for u in alerted_in if sel(u) and half_of(u[1]) == half], pools, bands, cfg, f"alerts:{g}:{half}")
    nb_all = [d for ds in nb.values() for d in ds]
    out["deals_by_half"] = {h: sum(1 for d in nb_all if half_of(d) == h) for h in ("first half", "second half")}
    out["account_level"] = {}
    out["alert_accounts"] = len({a for a, _, _ in alerted_in})
    wanted = groups_only or ["all"] + list(cfg["signal_types"])
    for g in wanted:
        sel = (lambda u: True) if g == "all" else (lambda u, g=g: u[2] == g)
        out["alerts"][g] = evaluate_group([u for u in alerted_in if sel(u)], pools, bands, cfg, f"alerts:{g}")
        out["account_level"][g] = evaluate_group(first_alert_per_account([u for u in alerted_in if sel(u)]), pools, bands, cfg, f"accounts:{g}")
        if groups_only is None:
            out["eligible"][g] = evaluate_group([u for u in eligible if sel(u)], pools, bands, cfg, f"eligible:{g}")
    return out
