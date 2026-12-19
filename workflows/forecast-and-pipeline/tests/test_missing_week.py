"""One weekly snapshot missing from the input: the run carries on, skips that week and says which one."""
import csv
import shutil
from datetime import date

import pytest

import run
from forecastlib.config import REPO_ROOT, load_config
from forecastlib.loader import load_data

DATA = REPO_ROOT / load_config()["data_dir"]
MISSING = "2026-04-20"          # a Monday inside 2026-Q2, between two weeks that are present


def copy_without(tmp_path, week):
    """A copy of the input folder with every row of one weekly snapshot removed. data/out is not touched."""
    folder = tmp_path / "data"
    shutil.copytree(DATA, folder)
    path = folder / "deal_snapshots_weekly.csv"
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    kept = [r for r in rows if r["snapshot_date"] != week]
    assert len(kept) < len(rows)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(kept)
    return folder


@pytest.fixture(scope="module")
def missing_run(tmp_path_factory):
    base = tmp_path_factory.mktemp("missing")
    out = base / "reports"
    R = run.main(out_dir=out, quiet=True, data_dir=copy_without(base, MISSING))
    return R, out


def test_run_finishes_and_names_the_missing_week(missing_run):
    R, out = missing_run
    assert R["missing_weeks"] == [date(2026, 4, 20)]
    text = (out / "BACKTEST.md").read_text(encoding="utf-8")
    assert MISSING in text
    assert "skipped" in text


def test_backtest_counts_only_the_weeks_that_exist(missing_run):
    R, out = missing_run
    rows = [r for r in R["backtest"]["rows"] if r["method"] == "raw_commit"]
    assert len(rows) == 38
    assert date(2026, 4, 20) not in {r["snapshot_date"] for r in rows}
    text = (out / "BACKTEST.md").read_text(encoding="utf-8")
    assert "all 38 forecasts" in text and "all 39 forecasts" not in text


def test_other_quarters_are_unchanged(missing_run):
    R, _ = missing_run
    assert R["backtest"]["actuals"] == {(2026, 1): 1012184, (2026, 2): 1028093, (2026, 3): 1319743}
    q1 = [r for r in R["backtest"]["rows"] if r["quarter"] == (2026, 1) and r["method"] == "raw_commit"]
    assert len(q1) == 13


def test_checks_list_the_gap_by_date(missing_run):
    R, _ = missing_run
    first = R["checks"][0]
    assert first[2] is False and MISSING in first[1]


def test_unmodified_data_has_no_missing_weeks():
    from forecastlib.analysis import missing_weeks
    data = load_data(str(DATA), date(2026, 11, 30))
    assert missing_weeks(data) == []


def test_configured_example_week_missing_stops_with_a_clear_message(tmp_path):
    folder = copy_without(tmp_path, "2026-08-24")      # the worked example's Monday
    with pytest.raises(SystemExit) as err:
        run.main(out_dir=tmp_path / "reports", quiet=True, data_dir=folder)
    assert "2026-08-24" in str(err.value) and "examples" in str(err.value)


@pytest.mark.parametrize("week", ["2026-03-02", "2026-06-01"])    # the 5-weeks-to-go Monday the current-state pack compares against in Q1 and Q2
def test_week_the_current_pack_compares_against_is_skipped_cleanly(tmp_path, week):
    R = run.main(out_dir=tmp_path / "reports", quiet=True, data_dir=copy_without(tmp_path, week))
    assert [d.isoformat() for d in R["missing_weeks"]] == [week]
    text = (tmp_path / "reports" / "CURRENT_QUARTER_CALL.md").read_text(encoding="utf-8")
    assert f"No weekly snapshot exists for {week}" in text
    assert "rests on 2 finished quarters" in text
