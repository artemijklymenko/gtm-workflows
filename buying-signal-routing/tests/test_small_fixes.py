"""Small fixes found by a reader who ran the build on scratch copies (CHANGELOG 28 and later)."""
from routing import backtest, reports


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
