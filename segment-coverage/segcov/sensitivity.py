"""Sensitivity grid: rerun the flagging rule and the relocation rule while the settings that still matter change.
Varied: shrinkage strength, evidence bar, minimum closed deals, and the comparator (other reps or the whole segment)."""
import itertools
from collections import defaultdict

from . import assign, cells as cells_mod
from .stability import cell_call


def settings(cfg):
    """Every combination of the varied settings, as dicts, in a fixed order."""
    s = cfg["sensitivity"]
    return [{"k": k, "bar": bar, "min_deals": m, "leave_one_out": loo}
            for k, bar, m, loo in itertools.product(s["shrinkage_k"], s["bar_probability"], s["min_deals_for_move"], s["leave_one_out"])]


def run_setting(tables, cfg, setting, rule_args):
    """Flags and relocations produced by one setting. rule_args: (current, manager_of, largest, load_ok)."""
    c = cells_mod.with_overrides(cfg, evidence={"bar_probability": setting["bar"], "min_deals_for_move": setting["min_deals"],
                                                "leave_one_out": setting["leave_one_out"]})
    a = cells_mod.analyse(tables, c, k=setting["k"])
    flags = sorted((cell["rep_id"], cell["segment_id"], call) for cell in a["cells"].values()
                   if (call := cell_call(cell, c)) != "none")
    current, manager_of, largest, load_ok = rule_args
    changes = assign.propose_map(a, current, manager_of, largest, c, load_ok)["changes"]
    return {**setting, "flags": flags, "changes": changes}


def grid(tables, cfg, rule_args):
    """Run every setting. Returns the rows, how many settings flag each cell, and how many settings propose any slot change."""
    rows = [run_setting(tables, cfg, s, rule_args) for s in settings(cfg)]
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
