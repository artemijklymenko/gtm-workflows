from datetime import date

import pytest

from forecastlib.backtest import context_sentence, horizon_context


def row(quarter, method, weeks, pct):
    return {"quarter": quarter, "method": method, "weeks_to_end": weeks, "pct_error": pct}


ROWS = [row((2026, 1), "raw_commit", 6, -0.10), row((2026, 2), "raw_commit", 6, -0.20), row((2026, 3), "raw_commit", 6, 0.50),
        row((2026, 1), "team_all", 6, -0.30), row((2026, 2), "team_all", 6, -0.10), row((2026, 3), "team_all", 6, -0.20),
        row((2026, 1), "raw_commit", 5, 0.99)]            # a different horizon: must not be used


def test_context_uses_only_finished_quarters_and_the_asked_horizon():
    ctx = horizon_context(ROWS, 6, date(2026, 8, 24), ("raw_commit", "team_all"))
    assert ctx["quarters"] == [(2026, 1), (2026, 2)]          # Q3 ends 30 Sep, so it is not finished on 24 Aug
    assert ctx["n"] == 2
    assert ctx["by_method"]["raw_commit"]["mean"] == pytest.approx(-0.15)
    assert ctx["by_method"]["team_all"]["errors"] == {(2026, 1): -0.30, (2026, 2): -0.10}


def test_context_sentence_gives_direction_size_and_count():
    ctx = horizon_context(ROWS, 6, date(2026, 11, 30), ("raw_commit", "team_all"))
    text = context_sentence(ctx, {"raw_commit": "raw Commit", "team_all": "the challenge figure"})
    assert "raw Commit 7% too high" in text and "the challenge figure 20% too low" in text
    assert "3 finished quarters" in text and text.startswith("At 6 weeks to go")


def test_context_with_no_finished_quarter_says_so():
    ctx = horizon_context(ROWS, 6, date(2026, 1, 5), ("raw_commit",))
    assert ctx["n"] == 0 and "no finished backtest quarter" in context_sentence(ctx, {"raw_commit": "x"})
