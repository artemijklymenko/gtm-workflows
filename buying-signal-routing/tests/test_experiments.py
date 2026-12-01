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
