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
    assert len(R["at_risk"]) == 16
    assert len(R["too_new"]) == 25
    assert {r["customer_id"]: r["silent_decline"] for r in R["at_risk"]}["C0007"] is True
    statuses = [r["status"] for r in R["at_risk"]]
    assert [statuses.count(x) for x in ("open", "renewed, red again", "already downgraded")] == [10, 2, 4]
    assert statuses[:10] == ["open"] * 10
    flagged = sorted(cid for cid, r in R["now"].items() if r["silent_decline"])
    assert flagged == ["C0003", "C0007", "C0045", "C0052"]
    assert [cid for cid in flagged if R["now"][cid]["band"] != "red"] == ["C0052"]   # the only one the band had not caught
    assert R["large_threshold"] == pytest.approx(40128.0)
    assert R["stale"] == []


def test_backtest_headlines(R):
    bt = R["backtest"]
    ev = lambda k, m: bt["by_lead"][k][m]["events"]
    assert (len(bt["events"]), len(bt["renewals"])) == (15, 16)
    assert [ev(k, "composite")["red"] for k in (1, 2, 3)] == [15, 12, 9]
    assert [ev(k, "composite")["n_observed"] for k in (1, 2, 3)] == [15, 14, 13]
    assert [ev(k, "usage")["red"] for k in (1, 2, 3)] == [14, 10, 3]
    assert [ev(k, "usage_trend")["red"] for k in (1, 2, 3)] == [15, 14, 6]
    assert bt["by_lead"][1]["composite"]["renewed"]["red"] == 1
    assert bt["methods"]["composite"]["lead"]["median_lead"] == 3
    assert bt["auc"]["composite"][0] == pytest.approx(0.955, abs=0.005)
    assert bt["auc"]["usage"][0] == pytest.approx(0.896, abs=0.005)
    assert bt["auc"]["usage_trend"][0] == pytest.approx(0.939, abs=0.005)
    assert bt["auc"]["diff"][1] < 0 < bt["auc"]["diff"][2]   # interval includes zero: no proven AUC edge


def test_priority_headlines(R):
    rows = {r["solution_id"]: r for r in R["rollup"]}
    assert len(R["eligible"]) == 170
    assert rows["S01"]["revenue_eur"] == 2570859.0 and rows["S01"]["customers"] == 26 and rows["S01"]["have_it_customers"] == 2
    assert max(rows.values(), key=lambda r: r["retention_score"])["solution_id"] == "S11"
    assert max(rows.values(), key=lambda r: r["expansion_score"])["solution_id"] == "S01"
    assert {r["solution_id"] for r in R["rollup"] if r["action"] == "Build now"} == {"S11", "S08", "S02"}
    assert {r["solution_id"] for r in R["rollup"] if r["action"] == "Next"} == {"S06"}
    summ = R["sensitivity"][1]
    assert summ["n"] == 12 and summ["counts"]["S08"] == 12 and summ["counts"]["S06"] == 3
    assert rows["S09"]["action"] == "Backlog"
    assert {r["solution_id"] for r in R["rollup"] if r["action"] == "Sell what is already built"} == {"S03", "S04"}
    assert {r["solution_id"] for r in R["rollup"] if r["action"] == "Validate with the account owner"} == {"S12", "S13", "S14"}
    assert not [r for r in R["rollup"] if r["action"] == "Decline"]
    assert {r["solution_id"] for r in R["rollup"] if r["action"] == "Verify release status"} == {"S01", "S05", "S07", "S10"}


def test_revenue_not_additive_in_real_data(R):
    uniq = {r["customer_id"] for r in R["eligible"]}
    unique_arr = sum(R["customers"][c]["arr_current_eur"] for c in uniq)
    assert sum(r["revenue_eur"] for r in R["rollup"]) > 2 * unique_arr


def test_no_churned_customer_in_ranking(R):
    assert all(R["customers"][r["customer_id"]]["status"] != "churned" for r in R["eligible"])


def test_reports_keep_the_sections_the_review_asked_for(R):
    from health_priority import reports
    h = reports.health_report(R)
    for text in ("Why this is easier than real life", "What a CSM team would face", "Open alerts", "Too new to score",
                 "Band cut points", "Usage share plus trend", "Second opinion for large accounts", "false alarms cannot be measured"):
        assert text.lower() in h.lower(), text
    sol = reports.solution_report(R)
    for text in ("Sensitivity: what changes the build now list", "Already have it", "Retention evidence from customers that already left",
                 "do not add up across rows", "Validate with the account owner", "ordinal 1 to 5 scale"):
        assert text.lower() in sol.lower(), text
    assert "leavers turn red months before" not in h.lower() and "never from churn outcomes" not in h.lower()


def test_left_out_breakdown_sums_to_all_requests(R):
    from collections import Counter

    from health_priority import reports
    ex = R["excluded"]
    assert sum(ex.values()) + len(R["eligible"]) == len(R["requests"]) == 220
    stages = Counter(r["stage"] for r in R["requests"])
    assert ex["stage Declined"] == stages["Declined"] and ex["stage Sold"] == stages["Sold"]   # same counts as the stage chart
    rows = reports.leftout_rows(R)
    assert sum(r[2] for r in rows[:4]) + len(R["eligible"]) == rows[-1][2]


def test_validation_file_is_generated_from_the_run_and_matches_the_reports(R):
    from health_priority import loader, validation
    text = validation.validation_md(R)
    assert (loader.PROJECT_DIR / "notes/VALIDATION.md").read_text(encoding="utf-8") == text   # committed file is not stale
    bt = R["backtest"]["by_lead"]
    assert f"false alarm rate of {bt[1]['composite']['renewed']['red_rate']:.0%}" in text
    assert 'is "Decline"' not in text and "marked Decline" not in text   # no solution is labelled Decline
    flagged_now = sorted(cid for cid, r in R["now"].items() if r["silent_decline"])
    assert ", ".join(flagged_now) in text
    assert "Changes made after the answer key was read" in text


def test_watch_list_in_real_data(R):
    assert [r["customer_id"] for r in R["watch"]] == ["C0074", "C0063", "C0067", "C0065", "C0068"]
    assert not {r["customer_id"] for r in R["watch"]} & {r["customer_id"] for r in R["at_risk"]}
    from health_priority import reports
    assert "Watch list" in reports.health_report(R)
