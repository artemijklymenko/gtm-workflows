"""The data layer: loading, quarantine, missing files."""
import csv

import pytest

from dealassist.data import DataError, load_dataset

from helpers import CFG, DS, copy_data


def test_loads_the_shared_tables():
    assert len(DS.deals) == 958 and len(DS.accounts) == 600 and len(DS.customers) == 131
    assert DS.quarantine == []


def test_snapshot_dates_end_on_the_monday_before_the_as_of_date():
    assert DS.snapshot_dates[-1] == "2026-11-23"


def test_pushes_are_week_over_week_jumps_of_seven_days_or_more():
    found = [d for d in DS.deals if DS.pushes(d, 7)]
    assert found
    p = DS.pushes(found[0], 7)[0]
    assert p["days"] >= 7 and p["to"] > p["from"]


def test_missing_file_names_the_file(tmp_path):
    d = copy_data(tmp_path / "d")
    (d / "deals.csv").unlink()
    with pytest.raises(DataError, match="deals.csv"):
        load_dataset(d)


def test_missing_column_names_the_column(tmp_path):
    d = copy_data(tmp_path / "d")
    text = (d / "customers.csv").read_text().replace("renewal_date", "renewal_day", 1)
    (d / "customers.csv").write_text(text)
    with pytest.raises(DataError, match="renewal_date"):
        load_dataset(d)


def test_empty_file_is_an_error_not_a_crash(tmp_path):
    d = copy_data(tmp_path / "d")
    (d / "reps.csv").write_text("")
    with pytest.raises(DataError):
        load_dataset(d)


def test_malformed_rows_are_quarantined_with_a_reason(tmp_path):
    d = copy_data(tmp_path / "d")
    rows = list(csv.DictReader(open(d / "deals.csv")))
    names = list(rows[0])
    rows[0]["amount_eur"] = "not a number"
    rows[1]["close_date"] = "2026-13-45"
    rows[2]["deal_id"] = ""
    rows.append(dict(rows[5]))                                  # a duplicate id
    with open(d / "deals.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=names)
        w.writeheader()
        w.writerows(rows)
    ds = load_dataset(d)
    reasons = " | ".join(q["reason"] for q in ds.quarantine)
    assert len(ds.quarantine) == 4
    assert "bad value" in reasons and "missing deal_id" in reasons and "duplicate deal_id" in reasons
    assert rows[0]["deal_id"] not in ds.deals


def test_negative_amount_is_quarantined(tmp_path):
    d = copy_data(tmp_path / "d")
    rows = list(csv.DictReader(open(d / "deals.csv")))
    names = list(rows[0])
    rows[0]["amount_eur"] = "-5"
    with open(d / "deals.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=names)
        w.writeheader()
        w.writerows(rows)
    assert len(load_dataset(d).quarantine) == 1


def test_missing_notes_file_is_noted_not_fatal(tmp_path):
    ds = load_dataset(CFG["data"]["dir"] and DS.data_dir, tmp_path / "nope.csv")
    assert ds.notes_missing and ds.notes == {}


@pytest.mark.parametrize("bad", ["inf", "1e99", "nan", ""])
def test_absurd_or_missing_amounts_are_quarantined_not_fatal(tmp_path, bad):
    d = copy_data(tmp_path / "d")
    rows = list(csv.DictReader(open(d / "deals.csv")))
    names = list(rows[0])
    rows[0]["amount_eur"] = bad
    with open(d / "deals.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=names)
        w.writeheader()
        w.writerows(rows)
    ds = load_dataset(d)
    assert len(ds.quarantine) == 1 and rows[0]["deal_id"] not in ds.deals
