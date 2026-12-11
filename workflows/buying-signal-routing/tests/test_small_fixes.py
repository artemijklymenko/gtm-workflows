"""Small fixes found by a reader who ran the build on scratch copies (CHANGELOG 28 and later)."""
import copy
from datetime import date

import pytest

from routing import backtest, monitor, reports, volume, whatif
from routing.common import REPO_ROOT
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


# ---- fix 4: every use of "tied" names its base

def test_the_tied_bases_are_counted_from_the_answer_file_and_nest(cfg, full_run, generated):
    from routing import backtest, validation
    from routing.generate import load_generator_config
    T = validation.load_truth(generated["answer"])
    bt = backtest.run_backtest(full_run["result"], full_run["ctx"], cfg)
    R = {"cfg": cfg, "ctx": full_run["ctx"], "result": full_run["result"], "backtest": bt}
    funnel, _ = validation.effect_section(R, T, load_generator_config())
    rows = validation.tied_bases(R, T, funnel)
    counts = [c for _, c, _ in rows]
    tied = [t for t in T.values() if t["planted_kind"] == "tied"]
    passed = [t for t in tied if not t["malformed_reason"]]
    first = [t for t in passed if str(t["is_second_report"]) != "1"]
    assert counts[:3] == [len(tied), len(passed), len(first)]
    assert counts[0] >= counts[1] >= counts[2] > 0
    assert counts[3] <= counts[1] and counts[4] <= counts[2] and counts[5] <= counts[3]
    assert all(len(text.split(". ")) <= 3 and "\n" not in text for _, _, text in rows)


def test_the_validation_page_has_the_bases_table_and_the_readme_points_to_it():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    val = (root / "VALIDATION.md").read_text(encoding="utf-8")
    assert "### What 'tied' counts" in val
    for label in ("All tied rows written by the generator", "Tied rows that passed intake", "Tied first reports that passed intake",
                  "Tied rows that became an alert", "Tied alerts with a full 60-day outcome window"):
        assert f"| {label} |" in val
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "What 'tied' counts" in readme and "every sentence below names its base" in readme


# ---- fix 5: the experiments page says what its hypotheses were and were not

def test_experiment_a_prose_matches_its_numbers_and_marks_the_circular_check():
    import re
    from pathlib import Path
    from routing.experiments import EXPERIMENTS
    root = Path(__file__).resolve().parent.parent
    page = (root / "reports" / "EXPERIMENTS.md").read_text(encoding="utf-8")
    a = EXPERIMENTS[0]
    assert not any("a third" in h for h in a["hypothesis"])
    lo, hi = next((lo, hi) for m, lo, hi, _ in a["checks"] if m == "mean_per_rep_day")
    assert f"between {lo:.2f} and {hi:.2f}" in " ".join(a["hypothesis"])
    block = page.split("## Experiment a")[1].split("## Experiment b")[0]
    circular_rows = [r for r in block.splitlines() if r.startswith("|") and "(circular" in r]
    assert len(circular_rows) == 1 and circular_rows[0].rstrip().endswith("| held |")
    assert "Of those, 1 is circular" in block
    assert page.count("were not blind") == 2 and page.count("committed minutes apart") == 2
    assert "not blind" in (root / "README.md").read_text(encoding="utf-8")


# ---- fix 6: run times as ranges

def test_the_readme_gives_run_times_as_ranges():
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
    assert "about 40 seconds" not in text and "about two minutes" not in text
    assert "38 to 58 seconds" in text and "100 to 205 seconds" in text


# ---- fix 7: who the reviewer was

def test_the_readme_describes_the_reviewer_as_the_root_readme_does():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    text = (root / "README.md").read_text(encoding="utf-8")
    assert "A separate reviewer that had not seen the build being made" in text
    assert "A separate reviewer that had not seen the build being made" in (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "independent review of the finished build" not in text
