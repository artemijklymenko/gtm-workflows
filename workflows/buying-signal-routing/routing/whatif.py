"""One rule changed at a time: what the change removes and adds, and whether the removed alerts did worse than the kept ones.

A demonstration of the method in DESIGN.md section 7. It is in-sample on synthetic data and is not a recommendation.
"""
import copy
import random
from datetime import date

from .backtest import hit, last_unit_date, new_business_dates
from .pipeline import run_pipeline


def change_config(cfg, path, value):
    """A copy of the config with one value changed. path is a list of keys."""
    c = copy.deepcopy(cfg)
    node = c
    for k in path[:-1]:
        node = node[k]
    node[path[-1]] = value
    return c


def compare_rules(base, new, ctx, cfg, half_split=date(2026, 6, 1)):
    """Counts for alerts kept by both rules, removed by the change, and added by it, with the 60-day outcome."""
    last = last_unit_date(cfg)
    nb = new_business_dates(ctx, cfg)
    win = cfg["backtest"]["outcome_window_days"]
    key = lambda a: (a["account_id"], a["arrived_at"].date())
    b = {key(a) for a in base["alerts"] if a["arrived_at"].date() <= last}
    n = {key(a) for a in new["alerts"] if a["arrived_at"].date() <= last}
    groups = {"kept": b & n, "removed": b - n, "added": n - b}

    def stats(units):
        flags = [hit(nb.get(a, []), d, win) for a, d in sorted(units)]
        return {"n": len(flags), "hits": sum(flags), "rate": sum(flags) / len(flags) if flags else float("nan"), "flags": flags}

    out = {k: stats(v) for k, v in groups.items()}
    for k, v in groups.items():
        for half, sel in (("h1", lambda d: d < half_split), ("h2", lambda d: d >= half_split)):
            s = stats({u for u in v if sel(u[1])})
            out[k][half] = {"n": s["n"], "hits": s["hits"]}
    kept, removed = out["kept"]["flags"], out["removed"]["flags"]
    rng = random.Random(f"whatif:{len(kept)}:{len(removed)}")
    pooled = kept + removed
    obs = sum(kept) / len(kept) - sum(removed) / len(removed) if kept and removed else float("nan")
    P, ge = cfg["backtest"]["permutations"], 0
    if kept and removed:
        for _ in range(P):
            rng.shuffle(pooled)
            d = sum(pooled[:len(kept)]) / len(kept) - sum(pooled[len(kept):]) / len(removed)
            ge += d >= obs
    out["difference"] = obs
    out["p_value"] = (1 + ge) / (1 + P) if kept and removed else None      # no shuffle when a group is empty
    out["alerts_before"], out["alerts_after"] = len(base["alerts"]), len(new["alerts"])
    for k in ("kept", "removed", "added"):
        out[k].pop("flags")
    return out


def run_change(ctx, raw_rows, cfg, base, path, value):
    new_cfg = change_config(cfg, path, value)
    new = run_pipeline(ctx, raw_rows, new_cfg, simulate=False)
    return new, compare_rules(base, new, ctx, cfg)
