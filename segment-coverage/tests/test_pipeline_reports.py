import os
import re

import pytest

from segcov import cells as cells_mod, charts, pipeline, report

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture(scope="module")
def res():
    return pipeline.run_all(os.path.join(HERE, "..", "config.yaml"), null_runs=20, sens_runs=5)


def test_headline_numbers_pinned(res):
    a = res["analysis"]
    assert len(a["closed"]) == 401
    assert sum(c["label"] == "strong" for c in a["cells"].values()) == 4
    assert sum(c["label"] == "thin" for c in a["cells"].values()) == 11
    assert res["decision"]["rep_moves"] == 0
    assert res["result"]["changes"] == []                         # no relocation satisfies the constraints on its own
    assert [s for s, r in res["scorecard"].items() if r["status"] == "sunset_candidate"] == ["HC_MM"]
    assert "hire_proposed" not in res["capacity"]
    watch = [(w["cell"]["rep_id"], w["cell"]["segment_id"], w["call"]) for w in res["decision"]["watch"]]
    assert watch == [("R07", "RET_MM", "above")]                  # at the rule-chosen bar (95 percent) one cell is flagged
    assert res["decision"]["optional"] == [] and res["impact"] is None   # no removal-side flag, so no optional line
    assert res["cfg"]["evidence"]["bar_probability"] == 0.95


def test_current_map_obeys_all_constraints(res):
    assert res["violations_current"] == []


def test_no_thin_cell_is_part_of_any_move(res):
    ev = res["cfg"]["evidence"]
    for m in res["result"]["moves"]:
        assert m["drop"]["closed"] >= ev["min_deals_for_move"]
        if m["add_cell"]:
            assert m["add_cell"]["closed"] >= ev["min_deals_for_move"]
    for w in res["decision"]["watch"]:
        assert w["cell"]["closed"] >= ev["min_deals_for_move"]


def test_memo_starts_with_recommendation_and_has_no_em_dash(res, tmp_path):
    memo = report.memo_md(res)
    tables = report.tables_md(res)
    assert memo.split("\n")[4] == "## Recommendation"
    for text in (memo, tables):
        assert "—" not in text and "–" not in text
    assert len(memo.split("\n")) < 120


def test_charts_are_written(res, tmp_path):
    names = charts.make_all(res, str(tmp_path))
    assert len(names) == (4 if res["decision"]["optional"] else 3)
    assert ("expected_impact_range.png" in names) == bool(res["decision"]["optional"])
    assert all(os.path.getsize(os.path.join(str(tmp_path), n)) > 5000 for n in names)


def test_every_chart_link_in_reports_points_at_a_real_file(res):
    base = os.path.join(HERE, "..", "reports")
    for text in (report.memo_md(res), report.tables_md(res)):
        for link in re.findall(r"\]\((charts/[^)]+)\)", text):
            assert os.path.exists(os.path.join(base, link)), link


def test_memo_makes_no_hiring_call_and_says_what_it_would_need(res):
    memo = report.memo_md(res)
    assert "No hire" not in memo and "hire is suggested" not in memo
    assert "Hiring: what this model cannot say" in memo
    assert "bookings plan" in memo and "calibrated on each AE's own open-deal load" in memo


def loose_optional(res):
    """An optional line built at a looser bar (90 percent), to test the wording and the chart that the committed bar leaves empty."""
    from segcov import decision
    loose = cells_mod.with_overrides(res["cfg"], evidence={"bar_probability": 0.90})
    a = res["analysis"]
    return decision.optional_line(a, res["current"], res["result"], loose) or []


def test_impact_sentence_explains_why_point_and_median_differ(res):
    o = loose_optional(res)[0]
    text = report.impact_explanation(res, o)
    assert "point value" in text and "median" in text and ("lower" in text or "higher" in text)
    assert "open deals will also close" in report.NOT_INCLUDED


def test_capacity_view_has_no_hiring_fields(res):
    assert set(res["capacity"]) == {"per_ae", "typical", "demand", "weeks", "current"}


def test_heatmap_outlines_exactly_the_watch_list(res, tmp_path):
    out = charts.heatmap(res, str(tmp_path / "h.png"))
    watch = {(w["cell"]["rep_id"], w["cell"]["segment_id"]) for w in res["decision"]["watch"]}
    assert set(out["outlined"]) == watch and watch


def test_coverage_chart_shows_no_moves_and_only_the_sunset_segment_leaving(res, tmp_path):
    out = charts.coverage_chart(res, str(tmp_path / "c.png"))
    sunset = [s for s, r in res["scorecard"].items() if r["status"] == "sunset_candidate"]
    assert out["leaving_segments"] == sunset
    assert res["decision"]["rep_moves"] == 0
    assert out["slots"] == {"dropped": 1, "added": 1, "unchanged": out["slots"]["unchanged"]}


def test_scorecard_values_sit_right_of_the_bars_and_weakest_segment_is_first_in_plot_order(res, tmp_path):
    out = charts.scorecard_chart(res, str(tmp_path / "s.png"))
    assert out["label_x_axes_fraction"] > 1.0
    assert out["order"][0] == "HC_MM" and len(out["order"]) == len(res["scorecard"])


def test_impact_chart_has_one_row_per_optional_line(res, tmp_path):
    res2 = dict(res, decision=dict(res["decision"], optional=loose_optional(res)))
    assert len(res2["decision"]["optional"]) >= 1
    assert charts.impact_chart(res2, str(tmp_path / "i.png"))["rows"] == len(res2["decision"]["optional"])


def test_probabilities_are_never_shown_as_100_or_0_percent():
    assert report.ppct(1.0) == ">99%" and report.ppct(0.9996) == ">99%" and report.ppct(0.0) == "<1%" and report.ppct(0.004) == "<1%"
    assert report.ppct(0.955) in ("95%", "96%") and report.ppct(0.5) == "50%"
    assert report.share_text(0, 400) == "none of 400" and report.in_shuffles(1.0, 400) == "all 400 shuffles"


def test_generated_reports_have_no_100_or_0_percent_probability(res):
    text = report.memo_md(res)
    assert "| 100% |" not in text and "(100% to" not in text and "to 100%)" not in text
    assert "100% likely" not in text and " 0% likely" not in text


def test_chance_sentence_says_when_the_list_is_not_distinguishable_from_chance(res):
    base = {"null_total_mean": 0.2, "observed_total": 1}
    r1 = dict(res, null=dict(res["null"], **base, null_total_ge_observed=0.21))
    r2 = dict(res, null=dict(res["null"], **base, null_total_ge_observed=0.01))
    r3 = dict(res, null=dict(res["null"], null_total_mean=0.2, observed_total=0, null_total_ge_observed=1.0))
    assert "not distinguishable from chance" in report.chance_sentence(r1)
    assert "more than chance alone would give" in report.chance_sentence(r2)
    assert "Nothing is flagged" in report.chance_sentence(r3)
    assert report.chance_sentence(r1).startswith("Shuffling owners at random flags 0.2 cells per run on average with this rule; the real data shows 1.")


def test_the_memo_states_the_chance_rate_next_to_the_watch_list(res):
    memo = report.memo_md(res)
    assert memo.index("## Watch list") < memo.index("Shuffling owners at random flags") < memo.index("## Optional line")


def test_a_blocked_removal_is_explained_in_full_sentences():
    from segcov import assign
    s = assign.blocked_sentence(["break a constraint", "overload the segment"], res_cfg())
    assert s.startswith("Removing this AE alone") and "staffing rule" in s and "A manager would have to accept" in s
    assert "break a constraint" not in s and "overload the segment" not in s


def res_cfg():
    from segcov import load
    return load.load_config(os.path.join(HERE, "..", "config.yaml"))
