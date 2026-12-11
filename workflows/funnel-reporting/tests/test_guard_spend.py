import statistics

import pytest

from fixtures import CFG, write_csv
from funnelpack import guard, spend
from funnelpack.guard import Rate
from funnelpack.load import InputError


def test_count_change_called_on_clear_difference():
    v = guard.judge_count(200, 120, CFG)
    assert v.called and v.direction == "up" and "z =" in v.reason


def test_count_small_difference_is_noise():
    v = guard.judge_count(111, 100, CFG)
    assert not v.called and "inside the noise" in v.reason and v.looked_big


def test_count_under_threshold_is_not_a_change():
    v = guard.judge_count(1000, 1050, CFG)
    assert not v.called and "under the 10% threshold" in v.reason and not v.looked_big


def test_too_few_deals_blocks_even_a_huge_move():
    v = guard.judge_count(19, 3, CFG)
    assert not v.called and "only 3 deals" in v.reason and v.looked_big


def test_minimum_is_inclusive():
    assert guard.judge_count(60, 20, CFG).called
    assert not guard.judge_count(60, 19, CFG).called


def test_rate_big_sample_clear_change():
    v = guard.judge_rate(Rate(300, 1000), Rate(200, 1000), CFG)
    assert v.called and v.direction == "up"


def test_rate_same_move_on_small_sample_not_called():
    v = guard.judge_rate(Rate(30, 100), Rate(20, 100), CFG)  # same +50% move on 100 deals each
    assert not v.called and v.looked_big


def test_rate_direction_down():
    assert guard.judge_rate(Rate(200, 1000), Rate(300, 1000), CFG).direction == "down"


def test_rate_zero_prior_has_no_relative_change():
    v = guard.judge_rate(Rate(5, 50), Rate(0, 50), CFG)
    assert v.relative is None and not v.called


def test_rate_empty_period():
    assert not guard.judge_rate(Rate(0, 0), Rate(1, 30), CFG).called


def test_total_uses_compound_noise():
    cur = [1000.0] * 100
    prior = [1000.0] * 60
    assert guard.judge_total(cur, prior, CFG).called
    assert not guard.judge_total([1000.0] * 30, [1000.0] * 26, CFG).called


def test_bootstrap_is_deterministic_and_detects_a_shift():
    a = [100 + i % 7 for i in range(60)]
    b = [200 + i % 7 for i in range(60)]
    v1 = guard.judge_bootstrap(b, a, statistics.mean, CFG, 7)
    v2 = guard.judge_bootstrap(b, a, statistics.mean, CFG, 7)
    assert v1.called and v1.text == v2.text


def test_bootstrap_noise_not_called():
    a = [100, 300, 50, 400, 120, 90, 500, 60, 220, 80] * 3
    b = [110, 290, 60, 380, 130, 95, 480, 70, 210, 85] * 3
    assert not guard.judge_bootstrap(a, b, statistics.mean, CFG, 7).called


def test_bootstrap_small_sample_skips_resampling():
    v = guard.judge_bootstrap([1.0] * 5, [9.0] * 5, statistics.mean, CFG, 7)
    assert not v.called and "only 5 deals" in v.reason


def test_bootstrap_empty():
    assert not guard.judge_bootstrap([], [1.0] * 30, statistics.mean, CFG, 1).called


def test_verdict_text_wording():
    assert guard.judge_count(111, 100, CFG).text.startswith("no clear change")
    assert guard.judge_count(200, 120, CFG).text.startswith("up")


# spend
HEAD = ["month", "source", "spend_eur"]


def table(tmp_path, rows):
    p = tmp_path / "s.csv"
    write_csv(p, HEAD, rows)
    return spend.load_spend(p, CFG)


def full_rows():
    months = ["2025-12-01", "2026-01-01"] + ["2026-%02d-01" % m for m in range(2, 12)]
    return [[m, s, 1000] for s in ("inbound", "outbound_sdr", "partner") for m in months]


def test_clean_spend_has_no_problems(tmp_path):
    t = table(tmp_path, full_rows())
    assert t.problems == [] and len(t.clean) == 36 and t.quarantined == []


def test_missing_row_is_a_problem(tmp_path):
    rows = [r for r in full_rows() if not (r[1] == "partner" and r[0] == "2026-03-01")]
    t = table(tmp_path, rows)
    assert [(s, m.isoformat(), why) for s, m, why in t.problems] == [("partner", "2026-03-01", "no spend row")]


def test_exact_duplicate_counted_once(tmp_path):
    t = table(tmp_path, full_rows() + [["2026-01-01", "inbound", 1000]])
    assert t.problems == [] and len(t.exact_repeats) == 1 and t.quarantined == []


def test_conflicting_duplicate_drops_the_month(tmp_path):
    t = table(tmp_path, full_rows() + [["2026-01-01", "inbound", 1500]])
    assert [(s, why) for s, m, why in t.problems] == [("inbound", "repeated with different values")]
    assert len(t.quarantined) == 2


@pytest.mark.parametrize("bad,why", [("n/a", "not a number"), ("-50", "negative"), ("", "not a number")])
def test_bad_values_drop_the_month(tmp_path, bad, why):
    rows = full_rows()
    rows[3][2] = bad
    t = table(tmp_path, rows)
    assert len(t.problems) == 1 and why in t.problems[0][2]
    assert len(t.quarantined) == 1


def test_unknown_source_and_bad_month_quarantined(tmp_path):
    t = table(tmp_path, full_rows() + [["2026-01-01", "radio", 5], ["2026-01-15", "inbound", 5], ["soon", "inbound", 5],
                                       ["2024-01-01", "inbound", 5]])
    assert len(t.quarantined) == 4 and t.problems == []


def test_zero_spend_is_valid(tmp_path):
    rows = full_rows()
    rows[0][2] = 0
    assert table(tmp_path, rows).problems == []


def test_spend_missing_file_empty_and_columns(tmp_path):
    with pytest.raises(InputError, match="not found"):
        spend.load_spend(tmp_path / "nope.csv", CFG)
    (tmp_path / "e.csv").write_text("")
    with pytest.raises(InputError, match="missing column"):
        spend.load_spend(tmp_path / "e.csv", CFG)
    write_csv(tmp_path / "h.csv", HEAD, [])
    with pytest.raises(InputError, match="no rows"):
        spend.load_spend(tmp_path / "h.csv", CFG)
    write_csv(tmp_path / "c.csv", ["month"], [["2026-01-01"]])
    with pytest.raises(InputError, match="missing column"):
        spend.load_spend(tmp_path / "c.csv", CFG)
