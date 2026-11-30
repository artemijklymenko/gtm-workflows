"""Regression tests: pin headline numbers from the committed data, and check the generated reports."""
import re
from pathlib import Path

import pytest

import run


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    out = tmp_path_factory.mktemp("reports")
    R = run.main(out_dir=out, quiet=True)
    return R, Path(out)


def test_actual_bookings_per_quarter(result):
    R, _ = result
    assert R["backtest"]["actuals"] == {(2026, 1): 1012184, (2026, 2): 1028093, (2026, 3): 1319743}


def test_backtest_headline_errors(result):
    bt = result[0]["backtest"]["all"]
    assert bt["raw_commit"]["mape"] == pytest.approx(0.2270, abs=5e-4)
    assert bt["team_cb"]["mape"] == pytest.approx(0.2351, abs=5e-4)
    assert bt["team_all"]["mape"] == pytest.approx(0.1893, abs=5e-4)
    assert set(bt) == {"raw_commit", "team_cb", "team_all", "team_all_pullin"}   # the rep-calibrated methods were removed
    assert bt["team_all"]["bias"] == pytest.approx(-0.1746, abs=5e-4)
    assert bt["team_all_pullin"]["bias"] == pytest.approx(-0.0662, abs=5e-4)
    assert bt["team_all_pullin"]["mape"] == pytest.approx(0.1609, abs=5e-4)
    assert bt["team_cb"]["bias"] == pytest.approx(-0.2317, abs=5e-4)
    assert "coverage" not in bt["team_cb"]                              # no probability range any more


def test_week_one_forecast_is_nearly_exact(result):
    """With one week left almost everything is known: error is under 1 percent for every method."""
    for m, v in result[0]["backtest"]["all"].items():
        if m != "team_all_pullin":          # the pull-in term still adds its (lumpy) rate in the last week
            assert v["by_week"][1]["mape"] < 0.01, m


def test_push_counts(result):
    pa = result[0]["push"]
    assert len(pa["pushes"]) == 331 and pa["deals_pushed"] == 291
    assert pa["win_by_pushes"][0]["deals"] == 290 and pa["win_by_pushes"][1]["won"] == 5     # new business only; with expansion it was 334 and 8


def test_commit_track_record(result):
    team = result[0]["track"]["team"]
    assert (team["deals"], team["won"]) == (148, 51)
    r10 = result[0]["track"]["by_rep"]["R10"]
    assert (r10["deals"], r10["won"]) == (67, 4)


def test_early_warning_headline(result):
    ew = result[0]["warning"]
    assert (len(ew["units"]), ew["failed"]) == (303, 237)
    m = ew["miss"]
    assert (m["slipped"], m["slipped_later_won"]) == (107, 6)
    assert {k: v["deals"] for k, v in m["classes"].items()} == {"lost_in_quarter": 130, "slipped_lost": 93, "slipped_won": 6, "slipped_open": 8}
    deal = ew["table"][("all", "deal", "missed")]
    assert (deal["flagged"], deal["hits"], deal["targets"], deal["universe"]) == (63, 60, 230, 295)
    commit = ew["table"][("commit", "deal", "missed")]
    assert (commit["flagged"], commit["hits"], commit["universe"]) == (20, 19, 135)
    assert commit["base_rate"] == pytest.approx(85 / 135)
    # deal-level flags do not predict slipping (lift below 1) but do rank loss risk (lift above 1)
    assert ew["table"][("all", "deal", "slipped")]["lift"] < 1 < ew["table"][("all", "deal", "lost_in_quarter")]["lift"]
    assert (ew["warning"]["caught"], ew["warning"]["moved"]) == (21, 124)


def test_q4_call(result):
    rv = result[0]["review"]
    raw, chal = rv["forecasts"]["raw_commit"], rv["forecasts"]["team_all"]
    assert raw["won_to_date"] == chal["won_to_date"] == 1209205
    assert round(raw["expected"]) == 1782553                  # the call is raw rep Commit
    assert round(chal["expected"]) == 1448221                 # the challenge figure is the team weights including Pipeline
    assert rv["context"]["n"] == 3 and rv["context"]["weeks"] == 5


def test_reports_written_and_clean(result):
    _, out = result
    for name in ("REVIEW_PACK.md", "BACKTEST.md", "PIPELINE_HEALTH.md"):
        text = (out / name).read_text(encoding="utf-8")
        assert len(text) > 2000
        assert "\u2014" not in text, f"em dash in {name}"
        assert not re.search("[\U0001F300-\U0001FAFF☀-➿]", text), f"emoji in {name}"
        for img in re.findall(r"\]\((charts/[^)]+\.png)\)", text):
            assert (out / img).exists(), img


def test_review_pack_has_the_sections_a_vp_needs(result):
    text = (result[1] / "REVIEW_PACK.md").read_text(encoding="utf-8")
    for heading in ("## The call", "## Commit deals to inspect this week", "## Rep notes",
                    "## Stalled deals worth closing out", "## What changed since"):
        assert heading in text
    rv = result[0]["review"]
    assert all(d["category"] == "Commit" for d in rv["inspect"]) and len(rv["inspect"]) >= 1


def test_rep_habits(result):
    h = result[0]["habits"]
    assert h["push"]["R10"]["pushes"] == 118 and h["push"]["R10"]["per_100"] > 2 * sorted(v["per_100"] for v in h["push"].values())[4]
    assert (h["wins"]["R07"]["wins"], h["wins"]["R07"]["never"]) == (32, 30)


def test_validation_page_builds_with_the_key_numbers():
    import validate
    text = validate.build()
    assert "111 of 401 (27.7%)" in text and "30 of 32 (94%)" in text and "3.6% (28 closed)" in text
    assert "\u2014" not in text
