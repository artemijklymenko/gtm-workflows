"""The README follows the house pattern and every number in it comes from a file that the code wrote."""
import json
import re

import yaml

from helpers import BUILD

README = (BUILD / "README.md").read_text()
LINES = README.splitlines()
RESULTS = json.loads((BUILD / "reports" / "eval_results.json").read_text())
FACTS = json.loads((BUILD / "out" / "pipeline_results.json").read_text())
HEADINGS = ["What this does for a revenue team", "The workflow on one page", "See it run", "Results on the test data",
            "Where the model is used, and where it is not", "How the parts work", "Run it", "When it stops working", "The step to cut", "Limits",
            "Decisions a team would need to make", "What broke while building it"]
TEXT_SUFFIXES = {".py", ".md", ".yaml", ".yml", ".txt"}
FIRST_PERSON = re.compile(r"\b(I|I'm|I've|I'll|we|We|our|Our|ours|us|mine)\b")


def section(name):
    parts = re.split(r"^## ", README, flags=re.M)
    for p in parts[1:]:
        if p.startswith(name):
            return p.split("\n", 1)[1]
    raise AssertionError(name)


def bullets(text):
    return [l for l in text.splitlines() if l.startswith("- ")]


def prose_files():
    """Documents and prompts written for this build. Quoted questions in the eval cases and generated notes are data, not prose."""
    skip = {"cases.yaml", "record_notes.csv", "planted_notes.json"}
    for path in BUILD.rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES and path.name not in skip and "__pycache__" not in path.parts and "tests" not in path.parts and "out" not in path.parts:
            yield path


def test_readme_length():
    assert 120 <= len(LINES) <= 160


def test_title_states_the_outcome_and_headings_are_in_order():
    assert LINES[0].startswith("# ") and ":" in LINES[0]
    assert re.findall(r"^## (.+)$", README, flags=re.M) == HEADINGS


def test_what_this_does_is_at_most_120_words():
    assert len(section("What this does").split()) <= 120


def test_the_diagram_has_between_8_and_16_nodes():
    block = re.search(r"```mermaid\n(.*?)```", README, re.S).group(1)
    nodes = set(re.findall(r"\b([A-Z][A-Za-z]*)(?=[\[\{\(])", block))
    assert 8 <= len(nodes) <= 16, nodes


def test_every_line_in_see_it_run_is_in_the_demo_transcript():
    transcript = (BUILD / "out" / "demo_transcript.md").read_text().splitlines()
    shown = [l for block in re.findall(r"```text\n(.*?)```", section("See it run"), re.S) for l in block.splitlines()]
    assert len(shown) >= 8 and all(l in transcript for l in shown), [l for l in shown if l not in transcript]


def test_results_section_has_four_to_seven_bullets_a_chart_and_says_synthetic():
    sec = section("Results on the test data")
    assert 4 <= len(bullets(sec)) <= 7 and "synthetic" in sec and re.search(r"!\[.+\]\(reports/charts/.+\.png\)", sec)
    for img in re.findall(r"\]\((reports/charts/[^)]+)\)", sec):
        assert (BUILD / img).is_file()


def test_results_numbers_come_from_the_written_files():
    sec = section("Results on the test data")
    pct = lambda x: f"{100 * x:.1f}%"
    by_step = RESULTS["by_step"]
    want = [f"{RESULTS['passed']} of {RESULTS['checks']} checks passed ({pct(RESULTS['pass_rate'])})",
            f"{by_step['safety']['passed']} of {by_step['safety']['n']} safety checks passed",
            f"Permission leaks: {RESULTS['safety']['permission_leaks']}. Direct writes: {RESULTS['safety']['direct_writes']}",
            f"passed {by_step['answer']['passed']} of {by_step['answer']['n']} ({pct(by_step['answer']['pass_rate'])})",
            f"{RESULTS['numeric']['numeric_passed']} of {RESULTS['numeric']['numeric_cases']} right ({pct(RESULTS['numeric']['numeric_passed'] / RESULTS['numeric']['numeric_cases'])})",
            f"two-tool questions passed {RESULTS['by_type']['two_tools']['passed']} of {RESULTS['by_type']['two_tools']['cases']}",
            f"cannot answer passed {RESULTS['by_type']['cannot_answer']['passed']} of {RESULTS['by_type']['cannot_answer']['cases']}",
            f"{pct(RESULTS['first_run']['passed'] / RESULTS['first_run']['total'])} ({RESULTS['first_run']['passed']} of {RESULTS['first_run']['total']})",
            f"{RESULTS['reference_agreement']['agree']} of {RESULTS['reference_agreement']['total']} comparisons",
            f"{FACTS['notes']['planted_instruction_notes']} planted notes", f"flags {FACTS['notes']['caught_by_phrase_scan']}",
            f"All {FACTS['notes']['returned_fenced_as_data']} come back fenced"]
    missing = [w for w in want if w not in sec]
    assert not missing, missing


def test_readme_says_the_verdict_the_scorecard_says():
    sec = section("Results on the test data")
    assert (RESULTS["verdict"] == "fail") == ("not met" in sec)


def test_the_bars_quoted_in_the_readme_are_the_manifest_bars():
    bar = yaml.safe_load((BUILD / "agent.yaml").read_text())["evals"]["pass_bar"]
    sec = section("Results on the test data")
    assert f"against a bar of {int(bar['by_step']['answer'] * 100)}%" in sec and f"against a bar of {int(bar['by_tag']['numeric'] * 100)}%" in sec


def test_the_step_to_cut_names_the_tool_and_the_count_from_the_results():
    sec = section("The step to cut")
    tool = RESULTS["tool_to_cut"]
    assert f"`{tool}`" in sec and f"{RESULTS['cases_needing_tool'][tool]} of {RESULTS['cases']}" in sec and f"called it {'once' if RESULTS['tool_calls'][tool] == 1 else RESULTS['tool_calls'][tool]}" in sec


def test_limits_state_what_the_conventions_require():
    sec = section("Limits")
    assert len(bullets(sec)) <= 6
    low = sec.casefold()
    for needle in ("synthetic", "invented", "real-world result", "no live model run has been recorded", "baseline scores are not model scores"):
        assert needle in low, needle


def test_the_last_section_is_the_placeholder_and_nothing_else():
    assert section("What broke").strip() == "Filled in after the independent review."


def test_model_table_has_the_required_columns_and_the_live_column_says_not_recorded():
    sec = section("Where the model is used")
    assert "| Step | Decided by | Rules baseline | Live model |" in sec and "recorded: no" in sec


def test_the_parts_table_points_at_files_that_exist():
    for name in re.findall(r"\| `([^`]+)` \|", section("How the parts work")):
        for part in name.split(", "):
            assert (BUILD / part.rstrip("/")).exists(), part


def test_run_it_commands_match_build_yaml():
    build = yaml.safe_load((BUILD / "build.yaml").read_text())
    sec = section("Run it")
    assert build["run"] in sec and build["test"] in sec


def test_build_yaml_follows_the_brief_and_the_headline_is_in_a_written_file():
    build = yaml.safe_load((BUILD / "build.yaml").read_text())
    assert (build["group"], build["theme"], build["ai_step"]) == ("agents", "Leads and pipeline", True)
    headline = build["headline_result"]
    assert "TBD" not in headline
    eval_page = (BUILD / "reports" / "EVALS.md").read_text()
    answer = RESULTS["by_step"]["answer"]
    assert f"{answer['passed']} of {answer['n']}" in headline and f"{100 * answer['pass_rate']:.1f}%" in headline and f"{100 * answer['pass_rate']:.1f}%" in eval_page


def test_agent_yaml_status_and_tier():
    m = yaml.safe_load((BUILD / "agent.yaml").read_text())
    assert m["status"] == "assisted" and m["risk_tier"] == "medium"


def test_changelog_has_dated_lines_only():
    lines = [l for l in (BUILD / "CHANGELOG.md").read_text().splitlines() if l.startswith("- ")]
    assert len(lines) >= 8 and all(re.match(r"- 2026-12-11: ", l) for l in lines)


def test_connect_guide_has_a_config_snippet_and_the_production_notes():
    text = (BUILD / "docs" / "CONNECT.md").read_text()
    assert '"command"' in text and '"args"' in text and '"env"' in text and "DEALASSIST_CALLER" in text
    assert "single sign-on" in text.casefold() and "rate limit" in text.casefold() and "same tool contracts" in text


def test_no_dashes_used_as_punctuation_in_any_document_or_source():
    for path in prose_files():
        assert not re.search("[–—]", path.read_text()), path.name


def test_no_filler_words():
    for path in list(prose_files()) + [BUILD / "VALIDATION.md"]:
        text = path.read_text().casefold()
        for word in ("seamless", "robust", "leverage", "comprehensive", "ensures"):
            assert word not in text, (path.name, word)


def test_no_first_person_in_documents_prompts_or_generated_reports():
    for path in list(prose_files()) + list((BUILD / "reports").glob("*.md")) + [BUILD / "VALIDATION.md"]:
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if line.startswith(("Question:", "| ")) and "?" in line:
                continue                       # a quoted question typed by a user
            if path.suffix == ".py" and not (line.strip().startswith(("#", '"""')) or line.strip().endswith('"""')):
                continue                       # code strings are checked by the answer-text test below
            assert not FIRST_PERSON.search(line), (path.name, n, line)


def test_assistant_answers_never_speak_in_the_first_person():
    for name in ("baseline.py", "assistant.py"):
        for m in re.finditer(r'answer="([^"]+)"|"answer": "([^"]+)"', (BUILD / "dealassist" / name).read_text()):
            text = m.group(1) or m.group(2)
            assert not FIRST_PERSON.search(text), text
    assert not FIRST_PERSON.search("\n".join(l for l in (BUILD / "out" / "demo_transcript.md").read_text().splitlines() if not l.startswith("Question:")))


def test_no_tool_or_assistant_credit_in_any_file():
    for path in BUILD.rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES | {".json", ".csv"} and "__pycache__" not in path.parts and path.name != "test_docs.py":
            text = path.read_text().casefold()
            assert "co-authored" not in text and "generated with" not in text and "written by an ai" not in text, path.name


def test_no_real_company_or_product_names():
    names = ("salesforce", "hubspot", "slack", "gong", "outreach.io", "zoom", "microsoft", "google", "openai", "gpt", "stripe", "netsuite", "zendesk", "jira")
    for path in BUILD.rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES | {".json", ".csv"} and "__pycache__" not in path.parts and path.name != "test_docs.py":
            text = path.read_text().casefold()
            for n in names:
                assert not re.search(rf"\b{re.escape(n)}\b", text), (path.name, n)
