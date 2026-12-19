import json
import re

import yaml
from conftest import HERE

README = (HERE / "README.md").read_text()
DETAIL = (HERE / "notes/DETAIL.md").read_text()
BOTH = README + "\n" + DETAIL   # the short page and the full write-up
PAGE_HEADINGS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
FIRST_PERSON = re.compile(r"\b(I|I'm|I've|my|me|we|we're|our|ours|us)\b", re.I)
HEADINGS = ["What this does for a revenue team", "The workflow on one page", "See it run", "Results on the test data",
            "Where the model is used, and where it is not", "How the parts work", "Run it", "When it stops working",
            "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]


def section(name, text=None):
    m = re.search(rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", DETAIL if text == "detail" else README, re.S | re.M)
    assert m, name
    return m.group(1)


def test_page_has_at_most_900_words_and_the_nine_headings_in_order():
    assert len(README.split()) <= 900
    assert re.findall(r"^## (.+)$", README, re.M) == PAGE_HEADINGS
    assert README.startswith("# ")
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")


def test_in_short_has_four_bullets_and_says_the_scores_are_a_rules_baseline():
    s = section("In short")
    assert re.findall(r"^- ([^:]+):", s, re.M) == ["Rule", "Boundary", "Decision for a team", "Result on the synthetic data"]
    assert "No live model run" in s and "rules baseline" in s


def test_detail_headings_in_order():
    found = re.findall(r"^## (.+)$", DETAIL, re.M)
    assert found == HEADINGS


def test_intro_is_short():
    assert len(section(HEADINGS[0]).split()) <= 90


def test_mermaid_has_8_to_16_nodes():
    block = re.search(r"```mermaid\n(.*?)```", README, re.S).group(1)
    assert block == re.search(r"```mermaid\n(.*?)```", DETAIL, re.S).group(1)
    nodes = set(re.findall(r"\b([A-Z])(?:\[|\{)", block))
    assert 8 <= len(nodes) <= 16


def test_pasted_lines_exist_in_the_generated_files():
    block = re.search(r"```text\n(.*?)```", section("See it run", "detail"), re.S).group(1)
    page = (HERE / "out" / "reviews" / "D00633.md").read_text()
    lines = [x for x in block.splitlines() if x.strip()]
    assert len(lines) >= 6
    for line in lines:
        assert line in page.splitlines(), line


def test_chart_is_embedded_and_exists():
    imgs = re.findall(r"!\[[^\]]*\]\(\.\./(reports/charts/[^)]+\.png)\)", section("Results on the test data", "detail"))
    assert imgs
    for i in imgs:
        assert (HERE / i).is_file()


def test_results_bullets_count_and_synthetic_note():
    s = section("Results on the test data", "detail")
    bullets = [x for x in s.splitlines() if x.startswith("- ")]
    assert 4 <= len(bullets) <= 7
    assert "synthetic" in s
    assert len([x for x in section("What it found").splitlines() if x.startswith("- ")]) <= 6


def test_results_numbers_match_the_generated_files():
    summ = json.loads((HERE / "out" / "run_summary.json").read_text())
    val = json.loads((HERE / "reports" / "validation_summary.json").read_text())
    ev = json.loads((HERE / "reports" / "eval_summary.json").read_text())
    s = section("Results on the test data", "detail")
    page = section("What it found")
    assert f"{summ['contracts_reviewed']} returned contracts" in page and f"gave {summ['changes']} changes" in page and f"{summ['cosmetic_edits_set_aside']} cosmetic edits" in page
    assert f"{val['routine_handled_without_an_approver']} of {val['routine_planted']}" in page and f"the other {val['routine_escalated']}" in page
    assert f"{ev['passed']} of {ev['cases']}" in section("In short") and f"({ev['pass_rate'] * 100:.1f}%)" in section("In short")
    assert f"{summ['contracts_reviewed']} returned contracts" in s
    assert f"gave {summ['changes']} changes" in s
    assert f"{summ['cosmetic_edits_set_aside']} cosmetic edits" in s
    o = summ["by_outcome"]
    assert (f"{o['fallback']} fallback, {o['needs_approval']} needs approval, {o['never_accepted']} never accepted, "
            f"{o['cannot_tell']} cannot tell, {o['standard']} standard") in s
    assert f"needed an approver: {val['needing_an_approver']}" in s
    assert f"sent {val['needing_an_approver_reached_one']} of them" in s
    assert f"{val['needing_an_approver'] - val['needing_an_approver_reached_one']} passed as routine" in s
    assert f"{val['routine_handled_without_an_approver']} of {val['routine_planted']}" in s
    assert f"The other {val['routine_escalated']}" in s
    assert f"{ev['cases']} eval cases" in s
    assert f"passed {ev['passed']} ({ev['pass_rate'] * 100:.1f}%)" in s


def test_step_to_cut_numbers_match():
    summ = json.loads((HERE / "out" / "run_summary.json").read_text())
    s = section("The step to cut", "detail")
    assert f"{summ['changes_with_a_numeric_rule']} of {summ['changes']} changes" in section("What it found")
    assert f"{summ['changes_with_a_numeric_rule']} of {summ['changes']} changes" in s
    assert f"all {summ['changes_settled_by_numeric_rule_alone']}" in s


def test_limits_section():
    s = section("Limits")
    assert len([x for x in s.splitlines() if x.startswith("- ")]) <= 6
    for phrase in ("synthetic", "invented", "No live model run has been recorded", "Baseline scores are not model scores", "real-world"):
        assert phrase in s
    assert README.count("Not legal advice") == 1 and DETAIL.count("Not legal advice") == 1


def test_model_table_covers_the_steps():
    s = section("Where the model is used, and where it is not", "detail")
    assert "classify_change" in s and "Rules" in s and "Model" in s


def test_live_run_stated_as_wired_and_not_run():
    assert "wired and has not been run" in section("Run it", "detail") and "wired and has not been run" in section("Limits")


def test_what_broke_section_is_filled_in_after_the_review():
    s = section("What broke while building it", "detail")
    bullets = [x for x in s.splitlines() if x.startswith("- ")]
    assert 3 <= len(bullets) <= 6 and "separate review" in s and "Filled in after" not in s


def test_style_rules():
    assert "—" not in BOTH and "–" not in BOTH
    for word in ("seamless", "robust", "leverage", "comprehensive", "ensures"):
        assert word not in BOTH.lower()
    assert not FIRST_PERSON.search(re.sub(r"```.*?```", "", BOTH, flags=re.S))


def test_decisions_list_is_numbered():
    s = section("Decisions a team would need to make", "detail")
    assert len(re.findall(r"^\d+\. ", s, re.M)) >= 4


def test_build_yaml_schema_and_headline_number():
    b = yaml.safe_load((HERE / "build.yaml").read_text())
    for k in ("name", "title", "group", "theme", "ai_step", "question", "summary", "headline_result", "teams", "systems", "run", "test"):
        assert k in b, k
    assert b["group"] == "agents" and b["theme"] == "Quote to cash" and b["ai_step"] is True
    assert len(b["summary"].split()) <= 30
    nums = re.findall(r"\d+", b["headline_result"])
    assert nums
    text = "".join((HERE / "reports" / n).read_text() for n in ("VALIDATION.md", "EVALS.md", "REDLINE_PATTERNS.md"))
    text += (HERE / "out" / "run_summary.json").read_text()
    for n in nums:
        assert re.search(rf"\b{n}\b", text), n


def test_headline_matches_validation_summary():
    b = yaml.safe_load((HERE / "build.yaml").read_text())
    val = json.loads((HERE / "reports" / "validation_summary.json").read_text())
    h = b["headline_result"]
    assert f"{val['needing_an_approver_reached_one']} of the {val['needing_an_approver']}" in h


def test_changelog_has_dated_lines():
    lines = [x for x in (HERE / "notes/CHANGELOG.md").read_text().splitlines() if x.startswith("- ")]
    assert len(lines) >= 5 and all(re.match(r"- 2026-12-1[12]: ", x) for x in lines)


def test_no_first_person_in_docs_prompts_and_review_pages():
    files = [HERE / "DESIGN.md", HERE / "prompts" / "README.md", *(HERE / "prompts").glob("*.txt"), *(HERE / "out" / "reviews").glob("*.md"),
             HERE / "reports" / "EVALS.md", HERE / "reports" / "VALIDATION.md", HERE / "reports" / "REDLINE_PATTERNS.md",
             HERE / "inputs" / "template" / "standard_agreement.md"]
    for f in files:
        text = re.sub(r"```.*?```", "", f.read_text(), flags=re.S)
        m = FIRST_PERSON.search(text)
        assert not m, (f.name, text[max(0, m.start() - 30):m.end() + 30])


def test_contracts_use_defined_terms_not_first_person():
    for f in (HERE / "inputs" / "contracts").glob("*.md"):
        text = f.read_text()
        assert not re.search(r"\b(we|our|us)\b", text, re.I), f.name
