from datetime import date

from routing import monitor, volume


def test_stage_table_arithmetic(cfg, full_run):
    t = volume.stage_table(full_run["result"], full_run["ctx"], cfg)
    assert t["reps"] == 8 and t["days"] == 365 and t["rep_days"] == 2920
    rows = {r["stage"]: r for r in t["rows"]}
    st = full_run["result"]["stages"]
    assert rows["instant"]["total"] == st["instant"] and rows["digest"]["total"] == st["digest"]
    assert rows["scored"]["total"] == st["alerts"]
    assert rows["matched"]["total"] >= rows["deduped"]["total"] >= rows["suppressed"]["total"] >= rows["scored"]["total"]
    for r in t["rows"]:
        assert abs(r["mean"] * t["rep_days"] - r["total"]) < 1e-6 and sum(r["dist"].values()) == t["rep_days"]
    assert rows["instant"]["max"] <= cfg["routing"]["daily_cap"]


def test_matched_stage_counts_signals_with_an_account(full_run):
    r = full_run["result"]
    assert sum(volume.per_rep_day(r, full_run["ctx"])["matched"].values()) == sum(1 for d in r["decisions"] if d["account_id"])


def test_percentile():
    assert volume.percentile([0] * 95 + [5] * 5, 0.95) == 5
    assert volume.percentile([], 0.95) == 0


def test_cap_sensitivity_is_consistent(cfg, full_run):
    rows = volume.cap_sensitivity(full_run["ctx"], full_run["raw"], cfg)
    assert [r["cap"] for r in rows] == cfg["routing"]["cap_sensitivity"]
    for r in rows:
        assert r["instant"] + r["digest"] == r["alerts"]
    assert [r["digest"] for r in rows] == sorted((r["digest"] for r in rows), reverse=True)     # a higher cap never sends more to the digest
    assert rows[0]["digest"] > rows[-1]["digest"] or rows[0]["digest"] == rows[-1]["digest"] == 0


def steady(n=60, v=10):
    return [v] * n


def test_a_feed_that_stops_is_flagged(cfg):
    s = steady() + [0, 0, 0, 0]
    assert monitor.feed_flags(s, cfg) == [(61, "stopped")]          # the second zero day


def test_a_feed_running_low_is_flagged_but_one_quiet_day_is_not(cfg):
    assert any(k == "low" for _, k in monitor.feed_flags(steady() + [1, 1, 1], cfg))
    assert monitor.feed_flags(steady() + [1, 10, 10], cfg) == []


def test_a_feed_that_doubles_is_flagged(cfg):
    assert [k for _, k in monitor.feed_flags(steady() + [25], cfg)] == ["doubled"]
    assert monitor.feed_flags(steady() + [20], cfg) == []        # exactly 2 times is not above it


def test_no_flag_before_there_is_history(cfg):
    assert monitor.feed_flags([0, 0, 0, 0, 50], cfg) == []


def test_match_drift(cfg):
    weeks = [0.90] * 10
    assert monitor.match_drift(weeks, cfg) == []
    assert monitor.match_drift(weeks + [0.78], cfg) == [10]
    assert monitor.match_drift(weeks + [0.81], cfg) == []


def test_cap_hit_every_day(cfg):
    assert not monitor.cap_flag([0.1, 0.5, 0.1, 0.5], cfg)
    assert monitor.cap_flag([0.1, 0.4, 0.5], cfg)


def test_unrouted():
    assert monitor.unrouted_flag(1) and not monitor.unrouted_flag(0)


def test_run_monitor_on_the_generated_run(cfg, full_run):
    m = monitor.run_monitor(full_run["result"], cfg)
    assert set(m["feeds"]) == set(cfg["feeds"]) and m["unrouted"] == len(full_run["result"]["unrouted"])


def test_a_quiet_feed_needs_a_longer_silence(cfg):
    quiet = [2] * 60
    assert monitor.feed_flags(quiet + [0, 0, 0], cfg) == []                     # 3 days of silence from a feed that gives 2 a day is ordinary
    assert [k for _, k in monitor.feed_flags(quiet + [0, 0, 0, 0], cfg)] == ["stopped"]      # 4 days: 8 events were expected


def test_a_quiet_feed_does_not_flag_a_small_rise(cfg):
    assert monitor.feed_flags([2] * 60 + [5, 4, 6], cfg) == []
    assert [k for _, k in monitor.feed_flags([2] * 60 + [9], cfg)] == ["doubled"]
