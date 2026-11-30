import os
import re

import pytest

from segcov import charts, pipeline, report

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture(scope="module")
def res():
    return pipeline.run_all(os.path.join(HERE, "..", "config.yaml"), null_runs=20)


def test_headline_numbers_pinned(res):
    a = res["analysis"]
    assert len(a["closed"]) == 401
    assert sum(c["label"] == "strong" for c in a["cells"].values()) == 4
    assert sum(c["label"] == "thin" for c in a["cells"].values()) == 11
    assert res["proposed"] == res["current"]                      # default: no rep moves
    assert res["decision"]["rep_moves"] == 0
    assert res["result"]["changes"] == []                         # no relocation satisfies the constraints on its own
    assert [s for s, r in res["scorecard"].items() if r["status"] == "sunset_candidate"] == ["HC_MM"]
    assert res["capacity"]["hire_proposed"] == []
    assert res["impact"]["eur_diff"]["lo"] < 0 < res["impact"]["eur_diff"]["hi"]


def test_proposed_map_obeys_all_constraints(res):
    assert res["violations_proposed"] == []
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
    assert len(names) == 4
    assert all(os.path.getsize(os.path.join(str(tmp_path), n)) > 5000 for n in names)


def test_every_chart_link_in_reports_points_at_a_real_file(res):
    base = os.path.join(HERE, "..", "reports")
    for text in (report.memo_md(res), report.tables_md(res)):
        for link in re.findall(r"\]\((charts/[^)]+)\)", text):
            assert os.path.exists(os.path.join(base, link)), link
