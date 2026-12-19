"""Consistency between the documents and the numbers: generated sentences, named windows, no dangling references."""
import re
from pathlib import Path

import pytest

import run
from forecastlib.config import REPO_ROOT
from forecastlib.pullin import bias_sentence, bias_split, bias_title, cancel_sentence, mean_parts
from forecastlib.reports import M3_LABEL

HERE = Path(run.__file__).parent
DOCS = ("README.md", "notes/DETAIL.md", "notes/FINDINGS.md", "DESIGN.md", "notes/VALIDATION.md", "notes/CHANGELOG.md")


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    out = tmp_path_factory.mktemp("consistency")
    return run.main(out_dir=out, quiet=True), Path(out)


# hand-made parts, as fractions of final bookings (negative means too low)
M3 = {"weighting": 0.005, "ignored": 0.0, "pull_in": -0.179, "new": -0.001, "total": -0.175}
M2 = {"weighting": 0.020, "ignored": -0.072, "pull_in": -0.179, "new": -0.001, "total": -0.232}
RAW = {"weighting": 0.250, "ignored": -0.152, "pull_in": -0.179, "new": -0.001, "total": -0.082}


def test_bias_sentence_when_other_parts_offset_pull_ins():
    text = bias_sentence(M3, "method 3")
    assert "pull-ins account for 17.9 points of low bias" in text
    assert "the other parts offset 0.4 of it" in text
    assert "weighting of counted deals +0.5" in text and "created and closed in the quarter -0.1" in text
    assert "categories not counted" not in text                       # zero for the method that counts Pipeline deals
    assert "total bias of 17.5 points low" in text


def test_bias_sentence_when_other_parts_add_to_pull_ins():
    text = bias_sentence(M2, "method 2")
    assert "17.9 points of low bias" in text and "the other parts add 5.3 more" in text
    assert "categories not counted -7.2" in text and "weighting of counted deals +2.0" in text
    assert "total bias of 23.2 points low" in text


def test_cancel_sentence_names_the_three_parts():
    text = cancel_sentence(RAW, "Raw Commit")
    assert "(-8.2%)" in text and "not because it is unbiased" in text
    assert "over-weighting of the counted deals +25.0" in text and "categories not counted -15.2" in text and "pull-ins -17.9" in text


def test_bias_title_fits_one_line():
    assert bias_title(M3, "Method 3") == "Method 3: pull-ins cost 17.9 points; other parts offset 0.4; total 17.5 points low"
    assert len(bias_title(M3, "Method 3")) <= 100


def test_displayed_parts_add_up_on_the_real_run(result):
    comps = result[0]["backtest"]["components"]
    for m in ("raw_commit", "team_cb", "team_all", "team_all_pullin"):
        s = bias_split(mean_parts(comps, m))
        assert s["pull_in"] + s["others"] == pytest.approx(s["total"], abs=0.11), m


def test_the_generated_bias_sentences_are_in_the_readme_and_the_backtest(result):
    R, out = result
    comps = R["backtest"]["components"]
    readme = (HERE / "README.md").read_text(encoding="utf-8") + (HERE / "notes/DETAIL.md").read_text(encoding="utf-8") + (HERE / "notes/FINDINGS.md").read_text(encoding="utf-8")   # the statistics moved to notes/FINDINGS.md and notes/DETAIL.md
    backtest = (out / "BACKTEST.md").read_text(encoding="utf-8")
    m3 = bias_sentence(mean_parts(comps, "team_all"), M3_LABEL)
    m2 = bias_sentence(mean_parts(comps, "team_cb"), "method 2 (does not count Pipeline deals)")
    raw = cancel_sentence(mean_parts(comps, "raw_commit"), "Raw Commit")
    assert m3 in readme and m3 in backtest
    assert m2 in backtest
    assert raw in readme and raw in backtest
    for text in (readme, backtest):
        assert not re.search(r"\d points of the \d", text) and "% points" not in text      # the old, misleading phrasing


def test_range_and_headline_rule_wording(result):
    readme = (HERE / "README.md").read_text(encoding="utf-8") + (HERE / "notes/DETAIL.md").read_text(encoding="utf-8")   # the wording moved to notes/DETAIL.md
    assert "38% to 59%" in readme and "38 to 51" not in readme
    assert "picked method 3" not in readme and "method 2 in the numbering above" in readme
    assert "38 to 51" not in (result[1] / "BACKTEST.md").read_text(encoding="utf-8")


def test_worked_pack_matches_what_its_table_shows(result):
    R, out = result
    text = (out / "REVIEW_PACK.md").read_text(encoding="utf-8")
    rv, wh = R["review_worked"], R["hindsight"]["worked"]
    assert rv["inspect"] and not any(d["reasons"] for d in rv["inspect"])        # on this date every flagged deal is flagged by the owner's record only
    assert f"None of the {len(rv['inspect'])} deals above carries a deal-level flag" in text
    assert "### Deal-level flags on this date" in text and "has not been changed" in text
    ex = wh["deal_level"]
    assert ex and all(d["deal_id"] in text and d["outcome"] in text for d in ex["rows"])
    assert str(ex["date"]) in text and ex["date"] != rv["as_of"]


def test_current_call_note_counts_deal_level_flags(result):
    R, out = result
    top = R["review"]["inspect"][:R["cfg"]["review"]["deals_to_inspect"]]
    n = sum(1 for d in top if d["reasons"])
    text = (out / "CURRENT_QUARTER_CALL.md").read_text(encoding="utf-8")
    if 0 < n < len(top):
        assert f"{n} of the {len(top)} deals above" in text


def test_failure_example_explains_both_shares_and_the_list_cap(result):
    R, out = result
    text = (out / "EXAMPLE_FAILURE.md").read_text(encoding="utf-8")
    wh = R["hindsight"]["failure"]
    d = wh["decs"]["team_all"]
    pull, err = wh["late_wins"]["pull_in"], abs(d["error"])
    assert f"pull-ins EUR {pull:,.0f} / total error EUR {err:,.0f} = {pull / err * 100:.0f}%" in text
    assert "average gap" in text and "not the error on any one Monday" in text
    cap = R["cfg"]["review"]["pull_in_list"]
    if len(wh["pulled"]) > cap:
        assert f"Top {cap} of {len(wh['pulled'])} deals are listed" in text


def test_universe_table_is_in_the_backtest_and_matches_the_run(result):
    R, out = result
    ew = R["warning"]
    text = (out / "BACKTEST.md").read_text(encoding="utf-8")
    assert "### Which number is which" in text
    led = [u for u in ew["units"] if max(u["seen"]) >= ew["lead"]]
    assert f"| {len(ew['units'])} |" in text and f"| {len(led)} |" in text
    assert f"{ew['failed']} / {ew['table'][('all', 'any', 'missed')]['targets']}" in text


def test_pull_in_windows_are_named(result):
    out = result[1]
    backtest = (out / "BACKTEST.md").read_text(encoding="utf-8")
    assert "In the window of this report (2026-Q1, 2026-Q2, 2026-Q3" in backtest
    assert "`REP_RECORDS.md` uses a wider window (2025-Q4" in backtest
    assert "In the window 2025-Q4, 2026-Q1, 2026-Q2, 2026-Q3 (2025-Q4 is December only)" in (out / "REP_RECORDS.md").read_text(encoding="utf-8")


def test_no_dangling_report_names_and_no_named_person():
    """Every .md file named in backticks must exist; no decision wording names a person."""
    names = {p.name for p in HERE.rglob("*.md")} | {"deals.csv"}
    names |= {p.name for p in (REPO_ROOT / "data").rglob("*.md")}
    for doc in [HERE / n for n in DOCS if n != "notes/CHANGELOG.md"] + sorted((HERE / "reports").glob("*.md")) + sorted((HERE / "forecastlib").glob("*.py")) + [HERE / "validate.py"]:
        text = doc.read_text(encoding="utf-8")
        for ref in re.findall(r"`([\w./-]+\.md)`", text):
            assert Path(ref).name in names, f"{doc.name} refers to {ref}"
        assert "for " + "Artem" not in text, doc.name


def test_mermaid_labels_are_quoted_in_every_document():
    for name in ("README.md", "DESIGN.md"):
        text = (HERE / name).read_text(encoding="utf-8")
        blocks = re.findall(r"```mermaid(.*?)```", text, re.S)
        assert blocks, name
        for block in blocks:
            labels = re.findall(r"\[([^\]]*)\]", block)
            assert labels and all(lab.startswith('"') and lab.endswith('"') for lab in labels), name
            assert not re.search(r"\|[^|\n]+\|", block) or all(re.search(r'\|"[^|\n]+"\|', m) for m in re.findall(r"\|[^|\n]+\|", block))


def test_the_in_short_section_exists_and_is_at_most_ten_lines():
    import re as _re
    _readme = (HERE / "README.md").read_text(encoding="utf-8")
    m = _re.search(r"^## In short\n(.*?)(?=^## )", _readme, _re.S | _re.M)
    assert m, "the README needs an 'In short' section"
    lines = [l for l in m.group(1).splitlines() if l.strip()]
    assert 3 <= len(lines) <= 10 and all(l.startswith("- ") for l in lines)
    low = m.group(1).lower()
    assert "rule:" in low and "boundary:" in low and "decision" in low and "result on the synthetic data" in low
    assert _readme.index("## What this does for a revenue team") < _readme.index("## In short") < _readme.index("## The workflow on one page")
