"""A customer with no health result for the as-of month and a live solution request: kept, weighted like too new, and named."""
import csv
import shutil

import pytest

from health_priority import charts, loader, pipeline, reports, validation

AS_OF = "2026-11-01"


def pick_customer():
    """An active customer with a ranked request and a scored band, taken from the committed data."""
    R = pipeline.build()
    for r in R["eligible"]:
        cid = r["customer_id"]
        if R["customers"][cid]["status"] == "active" and R["now"][cid]["band"] in ("green", "amber", "red"):
            return cid
    raise AssertionError("no suitable customer in the data")


def changed_copy(tmp_path, keep):
    """Copy data/out with the health rows filtered by keep(row). data/out is not touched."""
    folder = tmp_path / "data"
    shutil.copytree(loader.DATA_DIR, folder)
    path = folder / "customer_health_inputs_monthly.csv"
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(r for r in rows if keep(r))
    return folder


CASES = {
    "latest month missing": lambda cid: lambda r: not (r["customer_id"] == cid and r["month"] == AS_OF),
    "no health rows at all": lambda cid: lambda r: r["customer_id"] != cid,
    "rows stop three months early": lambda cid: lambda r: not (r["customer_id"] == cid and r["month"] > "2026-07-01"),
}


@pytest.mark.parametrize("case", list(CASES))
def test_request_is_kept_and_named(tmp_path, case):
    cid = pick_customer()
    R = pipeline.build(str(changed_copy(tmp_path, CASES[case](cid))))
    assert cid in R["stale"]
    assert cid not in R["now"]
    assert any(r["customer_id"] == cid for r in R["eligible"])                # kept in the ranking
    assert {r["customer_id"] for r in R["stale_requests"]} == {cid}
    text = reports.solution_report(R)
    assert f"({cid})" in text and "no health result for 2026-11" in text
    assert "weighted as too new to score" in text


def test_stale_request_weights_match_too_new(tmp_path):
    from health_priority import priority
    cid = pick_customer()
    R = pipeline.build(str(changed_copy(tmp_path, CASES["latest month missing"](cid))))
    cfg = R["cfg"]["priority"]
    req = next(r for r in R["eligible"] if r["customer_id"] == cid)
    arr = R["customers"][cid]["arr_current_eur"]
    expected = priority.score_request(req, arr, "too_new", False, cfg)
    assert expected["retention"] == 0.0 and expected["expansion"] > 0
    row = next(r for r in R["rollup"] if r["solution_id"] == req["solution_id"])
    assert row["customers"] >= 1 and row["revenue_eur"] >= arr


def test_other_reports_still_build(tmp_path):
    cid = pick_customer()
    R = pipeline.build(str(changed_copy(tmp_path, CASES["latest month missing"](cid))))
    assert "Stale inputs: 1 customers" in reports.health_report(R)
    assert validation.validation_md(R)
    rows = charts.pick_heatmap_rows(R["scores"], R["customers"], R["cfg"]["heatmap"], R["cfg"]["as_of_month"])
    assert rows


def test_churned_customer_with_open_request_is_still_excluded(tmp_path):
    R = pipeline.build()
    churned_open = [r for r in R["requests"] if R["customers"][r["customer_id"]]["status"] == "churned"
                    and r["stage"] in ("Open", "Qualified", "Committed")]
    assert churned_open
    assert not any(r["customer_id"] in {c["customer_id"] for c in churned_open} for r in R["eligible"])


def test_committed_data_has_no_stale_requests():
    R = pipeline.build()
    assert R["stale_requests"] == []
    assert "weighted as too new to score" not in reports.solution_report(R)
