import csv
import itertools
import math
import re

import pytest

from webinarflow import outcomes
from webinarflow.analysis import build_all
from webinarflow.common import BUILD_DIR, read_csv
from webinarflow.generate import load_generator_config

ANSWER = BUILD_DIR / "answer"


def brute_auc(scores, labels):
    pos = [s for s, l in zip(scores, labels) if l]
    neg = [s for s, l in zip(scores, labels) if not l]
    tot = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p, n in itertools.product(pos, neg))
    return tot / (len(pos) * len(neg))


def test_auc_matches_a_brute_force_version_including_ties():
    scores = [1, 2, 2, 3, 3, 3, 0, 5, 5, 1]
    labels = [0, 1, 0, 1, 0, 0, 0, 1, 1, 0]
    assert outcomes.auc(scores, labels) == pytest.approx(brute_auc(scores, labels))
    assert outcomes.auc([1, 1, 1, 1], [0, 1, 0, 1]) == 0.5
    assert outcomes.auc([1, 2, 3, 4], [0, 0, 1, 1]) == 1.0
    assert math.isnan(outcomes.auc([1, 2], [0, 0]))


def test_wilson_interval_known_values():
    lo, hi = outcomes.wilson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.2775, abs=0.001)
    lo, hi = outcomes.wilson(50, 100)
    assert (lo, hi) == pytest.approx((0.404, 0.596), abs=0.002)
    assert outcomes.wilson(0, 0) == (0.0, 0.0)


@pytest.fixture(scope="module")
def sim(result, cfg):
    return outcomes.simulate(result, ANSWER, load_generator_config(), cfg)


def test_the_simulation_covers_every_registrant_and_is_deterministic(sim, result, cfg):
    assert len(sim) == sum(len(b["recs"]) for b in result["webinars"].values())
    again = outcomes.simulate(result, ANSWER, load_generator_config(), cfg)
    assert again == sim


def test_probability_is_capped_and_uplift_applies_only_to_engaged_attendees_with_a_human_follow_up(sim):
    for r in sim:
        assert float(r["p_meeting"]) <= 0.95
        engaged = r["attended"] and r["band"] in ("high", "medium")
        if not (engaged and r["follow_up_kind"]):
            assert float(r["uplift"]) == 1.0
        else:
            assert 1.0 < float(r["uplift"]) <= 1.5
    assert any(float(r["uplift"]) > 1.0 for r in sim)


def test_a_faster_follow_up_never_gets_a_smaller_uplift(sim):
    rel = [(float(r["working_hours_to_visible"]), float(r["uplift"])) for r in sim if r["follow_up_kind"] and float(r["uplift"]) > 1.0 and r["relevant"]]
    rel.sort()
    assert all(a[1] >= b[1] - 1e-9 for a, b in zip(rel, rel[1:]))


def test_people_with_no_planted_chance_never_book(sim):
    for r in sim:
        if r["truth_category"] in ("outside_profile", "competitor", "student_or_job_seeker"):
            assert r["simulated_meeting"] == 0


def test_analysis_cells_add_up_and_small_cells_are_flagged(sim, cfg):
    A = outcomes.analyse(sim, cfg)
    assert sum(r["n"] for r in A["by_band"]) == len(sim) == sum(r["n"] for r in A["by_category"])
    assert sum(r["meetings"] for r in A["by_band"]) == A["base"]["meetings"] == sum(r["simulated_meeting"] for r in sim)
    for r in A["by_band"] + A["by_category"]:
        assert r["too_small"] == (r["n"] < cfg["outcomes"]["min_cell"])
        assert r["lo"] <= r["rate"] <= r["hi"] or r["n"] == 0


def test_the_bootstrap_is_reproducible(sim, cfg):
    a = outcomes.bootstrap_diff(sim, cfg, "score", "attended")
    b = outcomes.bootstrap_diff(sim, cfg, "score", "attended")
    assert a == b and a[1] < a[2]


# ---- the reports agree with the files
def kf():
    return {r["key"]: r["value"] for r in read_csv(BUILD_DIR / "reports" / "key_figures.csv")}


def test_key_figures_match_the_files():
    k = kf()
    regs = read_csv(BUILD_DIR / "out" / "registrants.csv")
    assert int(k["registrants_after_cleanup"]) == len(regs)
    assert int(k["attended"]) == sum(1 for r in regs if r["attended"] == "yes")
    sim = read_csv(BUILD_DIR / "reports" / "outcomes_simulated.csv")
    assert int(k["simulated_meetings"]) == sum(int(r["simulated_meeting"]) for r in sim)
    timing = read_csv(BUILD_DIR / "out" / "timing.csv")
    grp = [r for r in timing if r["target_group"] == "yes"]
    assert int(k["target_tasks"]) == len(grp) and int(k["target_tasks_within"]) == sum(1 for r in grp if r["within_target"] == "yes")
    assert int(k["rejected_rows"]) == len(read_csv(BUILD_DIR / "out" / "rejects.csv"))
    assert int(k["internal_dropped"]) == len(read_csv(BUILD_DIR / "out" / "internal_dropped.csv"))
    assert int(k["queued_for_review"]) == sum(1 for r in regs if r["match_status"] == "queue")


def test_each_event_report_agrees_with_the_registrant_file():
    regs = read_csv(BUILD_DIR / "out" / "registrants.csv")
    for w in read_csv(BUILD_DIR / "inputs" / "webinars.csv"):
        wid = w["webinar_id"]
        text = (BUILD_DIR / "reports" / f"EVENT_REPORT_{wid}.md").read_text(encoding="utf-8")
        mine = [r for r in regs if r["webinar_id"] == wid]
        assert f"That leaves {len(mine)} people." in text
        att = sum(1 for r in mine if r["attended"] == "yes")
        assert f"- {att} of the {len(mine)} attended" in text
        rows = [l for l in text.split("\n") if l.startswith("| ") and "Registered" not in l and "Deal" not in l and "Topic" not in l and "---" not in l][:8]
        assert sum(int(l.split("|")[2]) for l in rows) == len(mine)
        assert "## Pipeline touched" in text and "## What attendees asked" in text and "## Timing against the target" in text


def test_pipeline_touched_amounts_come_from_the_deal_history():
    tasks = read_csv(BUILD_DIR / "out" / "crm_tasks.csv")
    text = (BUILD_DIR / "reports" / "EVENT_REPORT_logistics-overtime.md").read_text(encoding="utf-8")
    m = re.search(r"Open deals with at least one attending contact: (\d+), worth EUR ([\d,]+)", text)
    deals = {}
    for t in tasks:
        if t["webinar_id"] == "logistics-overtime" and t["kind"] == "ae_task" and t["status"] == "open":
            amt = float(re.search(r"EUR ([\d,]+)\.", t["body"]).group(1).replace(",", ""))
            deals[t["deal_id"]] = amt
    assert int(m.group(1)) >= len(deals) - 3
    assert int(m.group(1)) <= len(deals) + 5
    assert int(m.group(2).replace(",", "")) > 0


def test_outcomes_report_states_the_score_versus_attended_answer_and_small_cells():
    text = (BUILD_DIR / "reports" / "OUTCOMES.md").read_text(encoding="utf-8")
    assert "Does the engagement score rank meetings better than attended yes or no?" in text
    assert re.search(r"(no clear difference from attended|ranks better than attended|ranks worse than attended)", text)
    assert "too small" in text and "## Where the numbers are too small" in text
    assert "Nothing here is a real-world result" in text


def test_validation_report_numbers_match_a_fresh_comparison(result, cfg):
    R = build_all(result, ANSWER, cfg, with_counterfactual=False)
    V = R["validation"]
    text = (BUILD_DIR / "reports" / "VALIDATION.md").read_text(encoding="utf-8")
    m = V["match"]
    assert f"Attached correctly: {m['matched_right']} of {m['matched']}" in text
    assert f"Rejected with the planted reason: {V['defects_rejected_right_reason']}" in text
    assert V["defects_missed"] == 0 and V["good_rows_rejected"] == 0
    assert m["matched_right"] / m["matched"] > 0.9


def test_reports_use_no_first_person_and_no_dashes_as_punctuation():
    for p in sorted((BUILD_DIR / "reports").glob("*.md")):
        text = p.read_text(encoding="utf-8")
        text_wo_quotes = re.sub(r'"[^"\n]*"', "", text)
        assert not re.search(r"\b(I|we|our|us|my)\b", text_wo_quotes), p.name
        assert "—" not in text and "–" not in text, p.name


def test_a_second_complete_run_reproduces_every_text_file(tmp_path):
    import run
    run.main(quiet=True, root=tmp_path)
    for folder in ("inputs", "answer", "out", "reports"):
        for p in sorted((BUILD_DIR / folder).rglob("*")):
            if p.is_file() and p.suffix != ".png":
                q = tmp_path / p.relative_to(BUILD_DIR)
                assert q.exists(), q
                assert q.read_bytes() == p.read_bytes(), p
        assert sorted(x.name for x in (tmp_path / folder).rglob("*") if x.is_file() and x.suffix != ".png") == sorted(x.name for x in (BUILD_DIR / folder).rglob("*") if x.is_file() and x.suffix != ".png")


def test_outcomes_page_discloses_the_raised_meeting_chances_and_that_the_rates_are_planted():
    text = (BUILD_DIR / "reports" / "OUTCOMES.md").read_text(encoding="utf-8")
    assert "## How the meeting rates were set" in text
    assert "raised after the first run produced 31 meetings from 875 people" in text
    assert "not independent of what this page shows" in text
    assert "Nothing on this page is a finding" in text
    cfg_text = (BUILD_DIR / "generator_config.yaml").read_text(encoding="utf-8")
    assert "were not used to set them" not in cfg_text
    assert "were not used" not in (BUILD_DIR / "DESIGN.md").read_text(encoding="utf-8").split("## Amendments")[1]


def test_timing_page_gives_clock_hours_and_the_tasks_queued_in_the_last_hour(result, cfg):
    from webinarflow.analysis import timing_summary
    rows = pipeline_timing_rows(result)
    T = timing_summary(rows, float(cfg["clock"]["target_working_hours"]), "16:30")
    grp = [r for r in rows if r["target_group"] == "yes"]
    assert T["clock_within"] == sum(1 for r in grp if float(r["clock_hours"]) <= 4)
    assert T["clock_within"] < T["within"]            # the clock stops overnight, so the working-hours count is the kinder one
    assert T["last_hour_within"] == sum(1 for r in grp if r["within_target"] == "yes" and r["queued_at"][11:16] >= "16:30") > 0
    text = (BUILD_DIR / "reports" / "TIMING.md").read_text(encoding="utf-8")
    assert f"{T['clock_within']} of {T['n']} tasks" in text and f"{T['last_hour_within']} of the {T['within']} tasks that met the target" in text
    k = kf()
    assert int(k["target_tasks_within_clock_hours"]) == T["clock_within"] and int(k["target_tasks_within_but_queued_in_last_hour"]) == T["last_hour_within"]


def pipeline_timing_rows(result):
    from webinarflow.pipeline import timing_rows
    return timing_rows(result["ctx"], result["store"], result["webinars"])


def test_validation_page_says_the_classification_figure_restates_the_generator_and_counts_the_unknown_people():
    text = (BUILD_DIR / "reports" / "VALIDATION.md").read_text(encoding="utf-8")
    assert "use the same definitions" in text and "not a measure of accuracy on real registrants" in text
    regs = read_csv(BUILD_DIR / "out" / "registrants.csv")
    unk = [r for r in regs if r["category"] == "unknown"]
    att = [r for r in unk if r["attended"] == "yes"]
    assert f"{len(unk)} of {len(regs)} people stayed unknown" in text
    assert f"{len(att)} of them attended" in text
    assert "no owner, no task and no clock" in text
