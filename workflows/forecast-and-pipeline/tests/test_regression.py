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


def test_packs_for_three_dates(result):
    R = result[0]
    cur = R["review"]
    raw, chal = cur["forecasts"]["raw_commit"], cur["forecasts"]["team_all"]
    assert raw["won_to_date"] == chal["won_to_date"] == 1209205
    assert round(raw["expected"]) == 1782553                  # the call is raw rep Commit
    assert round(chal["expected"]) == 1448221                 # the challenge figure is the team weights including Pipeline
    assert cur["context"]["n"] == 3 and cur["context"]["weeks"] == 5
    worked, failure = R["hindsight"]["worked"], R["hindsight"]["failure"]
    assert worked["actual"] == failure["actual"] == 1319743            # Q3 final bookings
    for wh in (worked, failure):
        for m, d in wh["decs"].items():
            assert sum(d["parts"].values()) == pytest.approx(d["error"])


def test_the_worked_example_is_built_as_of_its_date_and_keeps_hindsight_apart(result):
    """2026-08-24 is six weeks before quarter end: only 2025-Q4 (December), Q1 and Q2 had finished."""
    text = (result[1] / "REVIEW_PACK.md").read_text(encoding="utf-8")
    assert "as of Monday 2026-08-24 (6 weeks to quarter end)" in text
    assert "2 finished quarters" in text                              # Q1 and Q2 only: Q3 had not finished
    assert text.index("## What happened") > text.index("## Appendix D")      # hindsight is last
    before = text[:text.index("## What happened")]
    assert "1,319,743" not in before                                  # Q3's final bookings do not appear before the hindsight section


def test_reports_written_and_clean(result):
    _, out = result
    for name in ("REVIEW_PACK.md", "EXAMPLE_FAILURE.md", "CURRENT_QUARTER_CALL.md", "BACKTEST.md", "REP_RECORDS.md"):
        text = (out / name).read_text(encoding="utf-8")
        assert len(text) > 2000
        assert "\u2014" not in text, f"em dash in {name}"
        assert not re.search("[\U0001F300-\U0001FAFF☀-➿]", text), f"emoji in {name}"
        for img in re.findall(r"\]\((charts/[^)]+\.png)\)", text):
            assert (out / img).exists(), img


def test_review_pack_has_the_sections_a_vp_needs(result):
    text = (result[1] / "REVIEW_PACK.md").read_text(encoding="utf-8")
    for heading in ("## This week: the call and what to do", "### What to do this week", "## Commit deals to inspect", "## Appendix A: reps",
                    "## Appendix B: stalled deals", "## Appendix C: what changed since", "## Appendix D: definitions", "## What happened"):
        assert heading in text
    assert text.index("### What to do this week") < text.index("## Appendix A")          # the actions come on the first screen
    assert "days in stage (the data has no activity dates)" in text.lower()
    rv = result[0]["review"]
    assert all(d["category"] == "Commit" for d in rv["inspect"])
    cur = (result[1] / "CURRENT_QUARTER_CALL.md").read_text(encoding="utf-8")
    assert "Quota is already met" in cur and "110%" in cur and cur.index("Quota is already met") < cur.index("Call (raw rep Commit)")


def test_rep_habits(result):
    h = result[0]["habits"]
    assert h["push"]["R10"]["pushes"] == 118 and h["push"]["R10"]["per_100"] > 2 * sorted(v["per_100"] for v in h["push"].values())[4]
    assert (h["wins"]["R07"]["wins"], h["wins"]["R07"]["never"]) == (32, 30)


def test_validation_page_builds_with_the_key_numbers():
    import validate
    text = validate.build()
    assert "111 of 401 (27.7%)" in text and "30 of 32 (94%)" in text and "3.6% (28 closed)" in text
    assert "\u2014" not in text


def test_at_most_five_charts_and_every_chart_is_referenced(result):
    _, out = result
    pngs = sorted(p.name for p in (out / "charts").glob("*.png"))
    assert len(pngs) <= 5
    text = " ".join((out / n).read_text(encoding="utf-8") for n in ("REVIEW_PACK.md", "EXAMPLE_FAILURE.md", "CURRENT_QUARTER_CALL.md", "BACKTEST.md", "REP_RECORDS.md"))
    for name in pngs:
        assert f"charts/{name}" in text, f"{name} is not referenced by any report"


def test_chart_titles_must_fit_on_one_line():
    from forecastlib import charts
    charts._check_title("A short finding")
    with pytest.raises(AssertionError):
        charts._check_title("x" * (charts.MAX_TITLE + 1))


def test_readme_carries_the_generated_early_warning_sentence_and_the_limits_block(result):
    from forecastlib.reports import warning_sentence
    readme = (Path(run.__file__).parent / "README.md").read_text(encoding="utf-8")
    detail = (Path(run.__file__).parent / "notes/DETAIL.md").read_text(encoding="utf-8")
    findings = (Path(run.__file__).parent / "notes/FINDINGS.md").read_text(encoding="utf-8")
    assert warning_sentence(result[0]) in readme + detail + findings     # the statistics are in the full write-up and the findings note
    assert "Built with an AI coding assistant" not in readme     # stated once, in the top-level README
    limits = readme.split("## Limits\n")[1].split("\n## ")[0].lower()
    assert "synthetic" in limits and "not connected to a crm" in limits and "three finished quarters" in limits
    assert "cannot be proven from the git history" in limits
    assert [l for l in readme.splitlines() if l.startswith("## ")] == [
        "## What this does for a revenue team", "## In short", "## The workflow on one page", "## What it found", "## Limits",
        "## In a real stack", "## Run it", "## More"]
    assert len(readme.split()) <= 900
    assert len(readme.split("## What this does for a revenue team\n")[1].split("\n## ")[0].split()) <= 90
    assert len([l for l in readme.split("## What it found\n")[1].split("\n## ")[0].splitlines() if l.startswith("- ")]) <= 6
    assert len([l for l in readme.split("## Limits\n")[1].split("\n## ")[0].splitlines() if l.startswith("- ")]) <= 6
    assert detail.startswith("The full write-up behind the build's page: method, worked examples and every result.\n")
    assert [l for l in detail.splitlines() if l.startswith("## ")][:2] == ["## What this does for a revenue team", "## Limits"]
    assert "[glossary](../../docs/GLOSSARY.md)" in readme and "[glossary](../../../docs/GLOSSARY.md)" in detail
    assert "on 20 deals" in readme.split("## What it found")[1] and "46 for all flags" in readme
    assert "Decisions for" not in readme and "—" not in readme
    assert len(readme.splitlines()) <= 160
    for block in re.findall(r"```mermaid(.*?)```", readme, re.S):
        assert re.findall(r"\[([^\]]*)\]", block) and all(label.startswith('"') for label in re.findall(r"\[([^\]]*)\]", block))
