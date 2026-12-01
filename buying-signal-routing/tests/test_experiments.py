"""The two experiment switches: off by default, and each does exactly one thing when on."""
from datetime import date

import yaml

from helpers import acct, make_ctx, raw
from routing import experiments
from routing.pipeline import run_pipeline
from routing.whatif import change_config


def world():
    return make_ctx([acct("A1", "Alpha Freight", fw=100, tooling="spreadsheets")])      # fit 14: a fresh website visit scores 59


def visit(sid, arrived, event=None):
    return raw(feed="site_analytics", typ="web_visit", name="Alpha Freight", sid=sid, arrived=arrived, event=event or arrived)


def news(sid, arrived):
    return raw(feed="news_wire", typ="company_news", name="Alpha Freight", sid=sid, arrived=arrived, event=arrived)


def hire(sid, arrived):
    return raw(feed="hire_tracker", typ="new_hire", name="Alpha Freight", sid=sid, arrived=arrived, event=arrived)


def outcome(result):
    return [(d["signal_id"], d["final_stage"], d["reason"]) for d in result["decisions"]]


def test_both_switches_are_off_in_the_config_file(cfg):
    assert cfg["scoring"]["solo_blocked_types"] == [] and cfg["suppression"]["breakthrough_types"] == []
    text = (experiments.__file__ and open(experiments.__file__.replace("routing/experiments.py", "config.yaml"), encoding="utf-8").read())
    assert yaml.safe_load(text)["scoring"]["solo_blocked_types"] == []


def test_a_website_visit_alone_does_not_alert_when_the_switch_is_on(cfg):
    rows = [visit("S1", "2026-03-02T10:00:00")]
    assert outcome(run_pipeline(world(), rows, cfg, simulate=False)) == [("S1", "alert", "")]
    on = change_config(cfg, ["scoring", "solo_blocked_types"], ["web_visit"])
    assert outcome(run_pipeline(world(), rows, on, simulate=False)) == [("S1", "scoring", "solo_not_allowed")]


def test_a_website_visit_with_another_type_on_the_account_still_alerts(cfg):
    rows = [news("S1", "2026-03-02T08:00:00"), visit("S2", "2026-03-02T10:00:00")]
    on = change_config(cfg, ["scoring", "solo_blocked_types"], ["web_visit"])
    got = outcome(run_pipeline(world(), rows, on, simulate=False))
    assert got == [("S1", "scoring", "below_threshold"), ("S2", "alert", "")]


def test_only_the_listed_type_is_blocked_alone(cfg):
    rows = [hire("S1", "2026-03-02T10:00:00")]
    on = change_config(cfg, ["scoring", "solo_blocked_types"], ["web_visit"])
    assert outcome(run_pipeline(world(), rows, on, simulate=False)) == [("S1", "alert", "")]


def test_a_listed_type_breaks_through_the_recently_alerted_window(cfg):
    rows = [visit("S1", "2026-03-02T10:00:00"), hire("S2", "2026-03-05T10:00:00"), visit("S3", "2026-03-08T10:00:00", event="2026-03-08T09:00:00")]
    base = outcome(run_pipeline(world(), rows, cfg, simulate=False))
    assert base == [("S1", "alert", ""), ("S2", "suppression", "recently_alerted"), ("S3", "suppression", "recently_alerted")]
    on = change_config(cfg, ["suppression", "breakthrough_types"], ["new_hire", "job_advert"])
    got = outcome(run_pipeline(world(), rows, on, simulate=False))
    assert got[1] == ("S2", "alert", "")                       # the new hire gets through
    assert got[2] == ("S3", "suppression", "recently_alerted")  # the website visit does not, and the window now runs from the new hire


def test_repeat_alerts_counts_alerts_within_the_window():
    from datetime import datetime
    a = lambda acct, day, row: {"account_id": acct, "arrived_at": datetime(2026, 3, day, 10), "row": row}
    assert experiments.repeat_alerts([a("A1", 2, 1), a("A1", 10, 2), a("A1", 30, 3), a("A2", 5, 4)]) == 1
    assert experiments.repeat_alerts([a("A1", 2, 1), a("A2", 5, 2)]) == 0


def test_each_hypothesis_has_checks_with_ordered_ranges():
    assert [e["id"] for e in experiments.EXPERIMENTS] == ["a", "b"]
    for e in experiments.EXPERIMENTS:
        assert e["hypothesis"] and e["checks"] and e["worse_to_watch"]
        for metric, lo, hi, words in e["checks"]:
            assert lo <= hi and words


# ---- the generated page

def test_the_experiment_numbers_are_consistent_and_the_verdicts_follow_the_ranges(cfg, full_run, generated):
    import re
    from routing import backtest, validation
    base = full_run["result"]
    bt = backtest.run_backtest(base, full_run["ctx"], cfg)
    R = {"cfg": cfg, "ctx": full_run["ctx"], "raw": full_run["raw"], "result": base, "backtest": bt,
         "experiments": experiments.run_experiments(full_run["ctx"], full_run["raw"], cfg, base)}
    T = validation.load_truth(generated["answer"])
    for e in R["experiments"]:
        m = validation.experiment_metrics(e["result"], T, base)
        assert len(e["result"]["alerts"]) == len(base["alerts"]) - m["lost"] + m["gained"]
        assert m["tied_reach"] == validation.experiment_metrics(base, T)["tied_reach"] - m["tied_lost"] + m["tied_gained"]
    page = validation.experiments_md(R, generated["answer"], load_gen())
    assert "## Experiment a" in page and "## Experiment b" in page and "not applied" in page and "in-sample" in page
    for block in page.split("## Experiment ")[1:]:
        verdicts = re.findall(r"\| (held|did not hold) \|$", block, flags=re.M)
        said = re.search(r"(\d+) of (\d+) checks held", block)
        assert verdicts.count("held") == int(said.group(1)) and len(verdicts) == int(said.group(2))
    assert cfg["scoring"]["solo_blocked_types"] == [] and cfg["suppression"]["breakthrough_types"] == []     # nothing was applied


def load_gen():
    from routing.generate import load_generator_config
    return load_generator_config()


def test_the_committed_page_exists_and_says_not_applied():
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "reports" / "EXPERIMENTS.md").read_text(encoding="utf-8")
    assert "not applied" in text.lower() or "Neither change is applied" in text
    assert "for the owner to decide" in text
