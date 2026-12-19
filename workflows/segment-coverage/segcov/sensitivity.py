"""Sensitivity grid: rerun the flagging rule and the relocation rule while the settings that still matter change.
Varied: shrinkage strength, the false-flag target (which sets the bar by the selection rule), minimum closed deals,
and the comparator (other reps or the whole segment)."""
import itertools
from collections import defaultdict

from . import assign, nulltest
from . import cells as cells_mod
from .stability import cell_call


def settings(cfg):
    """Every combination of the varied settings, as dicts, in a fixed order. The bar is filled in by `grid`."""
    s = cfg["sensitivity"]
    return [{"k": k, "target": t, "min_deals": m, "leave_one_out": loo}
            for k, t, m, loo in itertools.product(s["shrinkage_k"], s["false_flag_target"], s["min_deals_for_move"], s["leave_one_out"])]


def run_setting(tables, cfg, setting, rule_args):
    """Flags and relocations produced by one setting (with its bar already set). rule_args: (current, manager_of, largest, load_ok)."""
    c = cells_mod.with_overrides(cfg, evidence={"bar_probability": setting["bar"], "min_deals_for_move": setting["min_deals"],
                                                "leave_one_out": setting["leave_one_out"]})
    a = cells_mod.analyse(tables, c, k=setting["k"])
    flags = sorted((cell["rep_id"], cell["segment_id"], call) for cell in a["cells"].values()
                   if (call := cell_call(cell, c)) != "none")
    current, manager_of, largest, load_ok = rule_args
    changes = assign.propose_map(a, current, manager_of, largest, c, load_ok)["changes"]
    return {**setting, "flags": flags, "changes": changes}


def grid(tables, cfg, rule_args, null_runs=None):
    """Run every setting. For each (shrinkage, comparator) the selection rule is applied to a shuffle test to get the bar
    each false-flag target implies. Returns the rows, how many settings flag each cell, and how many propose any slot change."""
    runs = cfg["sensitivity_null_runs"] if null_runs is None else null_runs
    s = cfg["sensitivity"]
    tables_by = {}
    for k, loo in itertools.product(s["shrinkage_k"], s["leave_one_out"]):
        tables_by[(k, loo)] = nulltest.bar_table(tables, cfg, runs=runs, seeds=cfg["bar_selection"]["seeds"][:1],
                                                 min_deals=s["min_deals_for_move"], k=k, leave_one_out=loo)
    rows = []
    for st in settings(cfg):
        pick = nulltest.choose_bar(tables_by[(st["k"], st["leave_one_out"])], st["target"], st["min_deals"])
        rows.append(run_setting(tables, cfg, {**st, "bar": pick["bar"], "bar_met": pick["met"]}, rule_args))
    counts = defaultdict(int)
    for r in rows:
        for f in r["flags"]:
            counts[f] += 1
    return {"rows": rows, "settings": len(rows), "flag_counts": dict(counts),
            "settings_with_any_move": sum(1 for r in rows if r["changes"]),
            "varied": {k: list(v) for k, v in cfg["sensitivity"].items()}}


def by_factor(result, factor):
    """For one varied setting: average number of flagged cells and the number of settings with any slot change, per value."""
    out = {}
    for value in sorted({r[factor] for r in result["rows"]}):
        sel = [r for r in result["rows"] if r[factor] == value]
        out[value] = {"settings": len(sel), "mean_flags": sum(len(r["flags"]) for r in sel) / len(sel),
                      "with_move": sum(1 for r in sel if r["changes"])}
    return out
