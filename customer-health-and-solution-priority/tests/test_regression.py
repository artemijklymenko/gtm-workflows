"""Headline numbers from the committed data. If the data or config changes, these fail on purpose."""
import pytest
from health_priority import pipeline


@pytest.fixture(scope="module")
def R():
    return pipeline.build()


def test_population(R):
    assert len(R["customers"]) == 131
    assert len(R["scores"]) == 131
    assert len(R["requests"]) == 220


def test_current_bands(R):
    counts = {b: sum(1 for r in R["now"].values() if r["band"] == b) for b in ("green", "amber", "red", "too_new")}
    assert counts == {"green": 74, "amber": 6, "red": 15, "too_new": 25}
    assert len(R["at_risk"]) == 15
    assert len(R["too_new"]) == 25
    assert {r["customer_id"]: r["silent_decline"] for r in R["at_risk"]}["C0007"] is True
    statuses = [r["status"] for r in R["at_risk"]]
    assert [statuses.count(x) for x in ("open", "renewed, red again", "already downgraded")] == [9, 2, 4]
    assert statuses[:9] == ["open"] * 9
    assert R["stale"] == []


def test_backtest_headlines(R):
    bt = R["backtest"]
    assert (len(bt["events"]), len(bt["renewals"])) == (15, 16)
    assert [bt["by_lead"][k]["composite_events"]["red"] for k in (1, 2, 3)] == [15, 12, 9]
    assert [bt["by_lead"][k]["composite_events"]["n_observed"] for k in (1, 2, 3)] == [15, 14, 13]
    assert [bt["by_lead"][k]["baseline_events"]["red"] for k in (1, 2, 3)] == [14, 10, 4]
    assert bt["by_lead"][1]["composite_renewed"]["red"] == 1
    assert bt["lead_composite"]["median_lead"] == 3
    assert bt["auc"]["composite"] == pytest.approx(0.955, abs=0.005)
    assert bt["auc"]["baseline"] == pytest.approx(0.896, abs=0.005)


def test_priority_headlines(R):
    rows = {r["solution_id"]: r for r in R["rollup"]}
    assert len(R["eligible"]) == 183
    assert rows["S01"]["revenue_eur"] == 2585525.0 and rows["S01"]["customers"] == 27
    assert max(rows.values(), key=lambda r: r["retention_score"])["solution_id"] == "S03"
    assert max(rows.values(), key=lambda r: r["expansion_score"])["solution_id"] == "S01"
    assert {r["solution_id"] for r in R["rollup"] if r["action"] == "Build now"} == {"S11", "S08", "S02", "S06", "S15"}
    assert rows["S09"]["action"] == "Backlog"


def test_revenue_not_additive_in_real_data(R):
    uniq = {r["customer_id"] for r in R["eligible"]}
    unique_arr = sum(R["customers"][c]["arr_current_eur"] for c in uniq)
    assert sum(r["revenue_eur"] for r in R["rollup"]) > 2 * unique_arr


def test_no_churned_customer_in_ranking(R):
    assert all(R["customers"][r["customer_id"]]["status"] != "churned" for r in R["eligible"])
