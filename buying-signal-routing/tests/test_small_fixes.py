"""Small fixes found by a reader who ran the build on scratch copies (CHANGELOG 28 and later)."""
import copy
from datetime import date

import pytest

from routing import backtest, monitor, reports, volume, whatif
from routing.pipeline import run_pipeline


def _vc(alerted, cleared, difference, p_least, p_most):
    def g(n, hits):
        return {"units": n, "hits": hits, "rate": hits / n if n else float("nan"), "ci": (0.0, 1.0)}
    return {"groups": {"alerted": g(*alerted), "cleared, not alerted": g(*cleared)}, "difference": difference,
            "p_at_least": p_least, "p_at_most": p_most, "by_type": {}}


# ---- fix 1: the threshold sentence follows the numbers

def test_threshold_sentence_says_gain_when_the_alerted_group_is_better_and_chance_is_small():
    kind, text = reports.threshold_verdict(_vc((100, 60), (100, 48), 0.118, 1 / 2001, 1.0), 2000)
    assert kind == "gain" and "shows a gain" in text and "no measurable gain" not in text.split("Rule used")[0]


def test_threshold_sentence_says_no_measurable_gain_when_chance_could_give_it():
    kind, text = reports.threshold_verdict(_vc((100, 43), (100, 44), -0.007, 0.63, 0.42), 2000)
    assert kind == "none" and "no measurable gain" in text
    kind, text = reports.threshold_verdict(_vc((100, 50), (100, 44), 0.06, 0.20, 0.85), 2000)
    assert kind == "none"      # a higher rate is not a gain when chance gives it often


def test_threshold_sentence_says_loss_when_the_alerted_group_is_worse_and_chance_is_small():
    kind, text = reports.threshold_verdict(_vc((100, 40), (100, 58), -0.18, 0.9999, 0.001), 2000)
    assert kind == "loss" and "shows a loss" in text


def test_threshold_sentence_states_its_rule_and_the_edge_of_it():
    _, text = reports.threshold_verdict(_vc((100, 43), (100, 44), -0.007, 0.63, 0.42), 2000)
    assert "Rule used" in text and "0.05" in text
    assert reports.threshold_verdict(_vc((100, 60), (100, 48), 0.12, 0.05, 0.96), 2000)[0] == "none"     # exactly 0.05 is not under 0.05


def test_the_generated_report_sentence_matches_the_numbers_in_the_same_section(cfg, full_run):
    bt = backtest.run_backtest(full_run["result"], full_run["ctx"], cfg)
    vc = bt["alerted_vs_cleared"]
    kind, _ = reports.threshold_verdict(vc, cfg["backtest"]["permutations"])
    expected = "gain" if vc["difference"] > 0 and vc["p_at_least"] < 0.05 else "loss" if vc["difference"] < 0 and vc["p_at_most"] < 0.05 else "none"
    assert kind == expected == "none"


# ---- fix 2: the threshold can be 0

def test_an_empty_cleared_group_gives_no_difference_and_no_crash(cfg):
    day = date(2026, 3, 2)
    elig = [("A1", day, "new_hire"), ("A2", day, "web_visit")]
    v = backtest.alerted_vs_cleared(elig, list(elig), {"A1": [date(2026, 3, 20)]}, cfg)
    assert v["groups"]["cleared, not alerted"]["units"] == 0 and v["groups"]["alerted"]["units"] == 2
    assert v["difference"] is None and v["p_at_least"] is None and v["p_at_most"] is None
    kind, text = reports.threshold_verdict(v, 2000)
    assert kind == "empty" and "is empty" in text


def test_the_pipeline_and_the_reports_run_with_the_threshold_at_zero(cfg, full_run):
    cfg0 = copy.deepcopy(cfg)
    cfg0["scoring"]["alert_threshold"] = 0
    ctx, raw = full_run["ctx"], full_run["raw"]
    result = run_pipeline(ctx, raw, cfg0)
    assert not any(d["reason"] == "below_threshold" for d in result["decisions"])
    bt = backtest.run_backtest(result, ctx, cfg0)
    assert bt["alerted_vs_cleared"]["groups"]["cleared, not alerted"]["units"] == 0
    import run
    vol = volume.stage_table(result, ctx, cfg0)
    vol["extras"] = volume.extras(result, ctx, cfg0)
    new, cmp = whatif.run_change(ctx, raw, cfg0, result, run.WHATIF_PATH, run.WHATIF_VALUE)
    w = {"type": run.WHATIF_PATH[-1], "description": "web_visit type points changed", "cmp": cmp,
         "mean_before": len(result["alerts"]) / vol["rep_days"], "mean_after": len(new["alerts"]) / vol["rep_days"]}
    R = {"cfg": cfg0, "ctx": ctx, "raw": raw, "result": result, "backtest": bt, "volume": vol, "cap_rows": volume.cap_sensitivity(ctx, raw, cfg0),
         "whatif": w, "monitor": monitor.run_monitor(result, cfg0), "examples": run.pick_examples(result["alerts"])}
    text = reports.backtest_report(R)
    assert "is empty" in text and "nan" not in text.lower()
    assert reports.pipeline_report(R) and reports.volume_report(R)


# ---- fix 3: the backtest recovered the planted noise, it did not discover it

def test_the_readme_does_not_say_the_backtest_discovered_the_noise_type():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    text = (root / "README.md").read_text(encoding="utf-8")
    assert "later showed" not in text and "opposite order of value" not in text
    assert "recovered what was planted and did not discover it" in text
    assert "pure noise" in (root / "DESIGN.md").read_text(encoding="utf-8")
    assert "tied_fraction 0" in (root / "generator_config.yaml").read_text(encoding="utf-8")
