import os
import re

import pytest

from segcov import cells as cells_mod
from segcov import charts, pipeline, report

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
    assert [s for s, r in res["scorecard"].items() if r["status"] == "sunset_candidate"] == []      # no segment clears the calibrated bar
    assert [s for s, r in res["scorecard"].items() if r["status"] == "lead"] == ["HC_MM"]            # the closest one is a lead, not acted on
    assert res["cfg"]["sunset"]["win_rate_probability"] == 0.95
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


def test_memo_with_an_optional_line_has_no_double_full_stop(res):
    from segcov import assign
    opt = loose_optional(res)
    assert opt, "the fixture must produce an optional line"
    blocked = assign.blocked_sentence(["break a constraint", "overload the segment"], res["cfg"])      # a sentence that already ends in a full stop
    variants = [opt, [dict(o, blocked=blocked) for o in opt], [dict(o, blocked=None, relocation=None, candidates=[]) for o in opt]]
    for v in variants:
        memo = report.memo_md(dict(res, decision=dict(res["decision"], optional=v)))
        assert "## Expected effect of the optional line" in memo
        for bad in ("..", ". .", "  "):
            assert bad not in memo.replace("...", ""), (bad, [l for l in memo.split("\n") if bad in l][:2])
    assert report.sentences("One.", "Two", "", None, "Three..") == "One. Two. Three."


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


def test_coverage_chart_shows_no_moves_and_no_segment_leaving_when_none_clears_the_bar(res, tmp_path):
    out = charts.coverage_chart(res, str(tmp_path / "c.png"))
    assert out["leaving_segments"] == [s for s, r in res["scorecard"].items() if r["status"] == "sunset_candidate"] == []
    assert out["lead_segments"] == ["HC_MM"]
    assert res["decision"]["rep_moves"] == 0
    assert out["slots"] == {"dropped": 0, "added": 0, "unchanged": 20}
    assert "0 dropped, 0 added, 20 unchanged" in out["note"]
    # the chart's footnote states what is true: each of the three AEs covers three segments, so each keeps two after leaving
    assert "needs another segment" not in out["note"] and "each of the 3 AEs who cover it covers 3 segments" in out["note"]


def test_slots_are_computed_not_copied_from_dropped(res):
    dec = res["decision"]
    assert dec["slots"] == {"dropped": 0, "added": 0, "unchanged": 20}
    hc = next(a for a in dec["segment_actions"] if a["segment_id"] == "HC_MM")
    assert (hc["what_if"]["dropped"], hc["what_if"]["added"]) == (1, 0)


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


PROB_AS_100_OR_0 = re.compile(r"(?<![\d.])(?:100|0)%")


def drop_source_mix_table(text):
    """The source-mix table prints shares of deals (0% to 100%), which are not probabilities."""
    out, skip = [], False
    for line in text.split("\n"):
        if line.startswith("### Source mix and deal size"):
            skip = True
        elif skip and line.startswith("## "):
            skip = False
        if not skip:
            out.append(line)
    return "\n".join(out)


def test_no_generated_report_prints_a_probability_as_100_or_0_percent(res):
    texts = {"memo": report.memo_md(res), "tables": drop_source_mix_table(report.tables_md(res)), "shrinkage": report.shrinkage_note_md(res)}
    for name in ("notes/VALIDATION.md", "README.md", "notes/DETAIL.md", "DESIGN.md"):
        with open(os.path.join(HERE, "..", name)) as f:
            texts[name] = f.read()
    for name, text in texts.items():
        hits = [m.group(0) + " in: " + text[max(0, m.start() - 50):m.end() + 20].replace("\n", " ") for m in PROB_AS_100_OR_0.finditer(text)]
        assert not hits, (name, hits[:3])


def test_log_lines_and_reasons_use_the_display_rule_too():
    from segcov import assign
    cell = {"rep_id": "R1", "segment_id": "S", "closed": 30, "p_below": 0.0004, "p_above": 0.9996}
    res_ = {"moves": [], "unresolved": []}
    cfg = res_cfg()
    out = assign.no_change_cells({"cells": {("R1", "S"): cell}}, {"R1": {"S"}}, res_, cfg)
    assert out[0]["reason"] == "evidence not conclusive (P worse <1%, P better >99%)"
    cell2 = dict(cell, p_below=0.9996, p_above=0.0004)
    log = assign.propose_map({"cells": {("R1", "S"): cell2}}, {"R1": {"S"}}, {"R1": "M"}, set(), cfg)["log"]
    assert ">99%" in log[0] and "100%" not in " ".join(log)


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


def test_memo_labels_the_judgment_call_and_does_not_say_a_segment_finding_exists(res):
    memo = report.memo_md(res)
    assert "supports a finding about a segment" not in memo
    # the wording matches the README (corrected 2026-12-06): one cell is on a watch list, the bar was calibrated and not set in advance
    assert "no individual" not in memo and "set in advance" not in memo
    assert ("One year of data points to one segment. One rep-by-segment cell is on a watch list and cannot be told apart from chance. "
            "Even the segment evidence stops just short of the bar. The rule that sets the bar was written after the answer key was read, "
            "so the bar was not fixed in advance of the key (see notes/VALIDATION.md in the build folder).") in memo
    assert "JUDGMENT CALL, not a model finding" in memo and "The model does not make this call." in memo
    assert memo.index("JUDGMENT CALL") < memo.index("## Watch list")
    rec = memo.split("## Recommendation")[1].split("## Watch list")[0]
    assert len([l for l in rec.split("\n") if l[:3] in ("1. ", "2. ", "3. ", "4. ", "5. ")]) == 5
