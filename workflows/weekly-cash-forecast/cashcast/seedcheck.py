"""Does the result survive another random draw of the generated payer behaviour?
Rebuilds the ledger with other seeds, runs the same backtest and early warning, and tabulates the winners. Validation only."""
import tempfile
from pathlib import Path

from . import backtest as bt
from . import gen, validate, warning
from . import ledger as lg
from .util import mondays, write_csv

HEADER = ["seed", "role", "a_4wk_error", "b_4wk_error", "c_4wk_error", "winner_1wk", "winner_4wk", "winner_8wk", "winner_13wk",
          "winner_4wk_margin_points", "deteriorating", "deteriorating_flagged", "events_flagged_early", "events", "false_alarms", "flagged"]


def one(cfg, world, seed):
    cfg = {**cfg, "seed": seed}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        gen.generate(cfg, tmp / "inputs", tmp / "truth")
        L = lg.load_ledger(tmp / "inputs")
        met = bt.metrics(bt.run(L, world, cfg))
        flag_rows, _ = warning.weekly(L, world, cfg, list(mondays(cfg["window_start"], cfg["as_of"])))
        res = validate.evaluate(flag_rows, tmp / "truth", cfg)
    win = {h: bt.pick_method(met, h) for h in cfg["horizons"]}
    ranked = sorted(met[(v, 4)]["wape"] for v in ("A", "B", "C"))
    return {"seed": seed, "a": met[("A", 4)]["wape"], "b": met[("B", 4)]["wape"], "c": met[("C", 4)]["wape"], "win": win,
            "margin": (ranked[1] - ranked[0]) * 100, "res": res}


def run(cfg, world):
    sc = cfg["seed_check"]
    seeds = [cfg["seed"]] + list(sc["seeds"])
    return [dict(one(cfg, world, s), role="build seed" if i == 0 else "other draw") for i, s in enumerate(seeds)]


def rows_csv(results, horizons):
    out = []
    for r in results:
        e = r["res"]
        out.append([r["seed"], r["role"], f"{r['a']:.4f}", f"{r['b']:.4f}", f"{r['c']:.4f}"] + [r["win"][h] for h in horizons] +
                   [f"{r['margin']:.1f}", e["deteriorating"], e["deteriorating_flagged"], e["events_flagged_early"], e["events"], e["false_alarms"], e["flagged"]])
    return out


def summary(results):
    """Plain counts used by the report and the README."""
    others = [r for r in results if r["role"] == "other draw"]
    return {"draws": len(results), "four_week_winners": sorted({r["win"][4] for r in results}),
            "four_week_winner_counts": {m: sum(r["win"][4] == m for r in results) for m in "ABC"},
            "a_beats_b_at_4": sum(r["a"] < r["b"] for r in results),
            "min_det_flagged": min(r["res"]["deteriorating_flagged"] for r in results),
            "max_det_flagged": max(r["res"]["deteriorating_flagged"] for r in results),
            "min_early": min(r["res"]["events_flagged_early"] for r in results), "max_early": max(r["res"]["events_flagged_early"] for r in results),
            "others": len(others)}


def markdown(results, horizons):
    pct = lambda x: f"{round(x * 100)}%"
    s = summary(results)
    L = ["# Seed check: does the result survive another draw of the data?", "",
         "The ledger is generated, so every number in BACKTEST.md and EARLY_WARNING.md rests on one random draw of payer behaviour. "
         f"This page rebuilds the ledger with {s['others']} other seeds, keeps every rule and threshold as it is, and repeats the backtest and the early-warning check. The data is synthetic.", "",
         "| Seed | Draw | A, 4 wk error | B, 4 wk error | C, 4 wk error | Winner at " + ", ".join(f"{h}" for h in horizons) + " wk | Margin at 4 wk | Deteriorating payers flagged | Churn or downgrade flagged 30+ days ahead | False alarms |",
         "|---|---|---:|---:|---:|---|---:|---:|---:|---:|"]
    for r in results:
        e = r["res"]
        L.append(f"| {r['seed']} | {r['role']} | {pct(r['a'])} | {pct(r['b'])} | {pct(r['c'])} | " + ", ".join(r["win"][h] for h in horizons) +
                 f" | {r['margin']:.1f} points | {e['deteriorating_flagged']} of {e['deteriorating']} | {e['events_flagged_early']} of {e['events']} | {e['false_alarms']} of {e['flagged']} flagged |")
    c = s["four_week_winner_counts"]
    L += ["", "## Reading it", "",
          f"- The 4-week winner is A in {c['A']} of {s['draws']} draws, B in {c['B']} and C in {c['C']}. No method wins everywhere, so the winner in the report is a feature of one draw.",
          f"- Own lateness (B) beats the due date (A) at 4 weeks in {s['draws'] - s['a_beats_b_at_4']} of {s['draws']} draws.",
          f"- Customers that churned or downgraded and were flagged at least 30 days ahead range from {s['min_early']} to {s['max_early']} of {results[0]['res']['events']} across draws.",
          f"- Planted deteriorating payers flagged range from {s['min_det_flagged']} to {s['max_det_flagged']} across draws, and the number planted changes with the draw.",
          ""]
    return "\n".join(L)


def write(results, cfg, out_dir, reports_dir):
    write_csv(Path(out_dir) / "seed_check.csv", HEADER[:5] + [f"winner_{h}wk" for h in cfg["horizons"]] + HEADER[9:], rows_csv(results, cfg["horizons"]))
    (Path(reports_dir) / "SEED_CHECK.md").write_text(markdown(results, cfg["horizons"]), encoding="utf-8")
