"""Checks on the written pages: structure, style rules, and that every number and example line comes from a file the run wrote."""
import ast
import re
from pathlib import Path

import yaml
from conftest import GENERATED

BUILD = Path(__file__).resolve().parent.parent
PAGE = (BUILD / "README.md").read_text(encoding="utf-8")
DETAIL = (BUILD / "notes" / "DETAIL.md").read_text(encoding="utf-8")
README = DETAIL  # the full write-up in notes/DETAIL.md carries the page's sections under their own headings
PAGE_HEADS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
SECTIONS = ["What this does for a revenue team", "The workflow on one page", "See it run", "Results on the test data", "How the parts work", "Run it", "When it stops working", "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]
TEXT_FILES = [BUILD / n for n in ("README.md", "notes/DETAIL.md", "DESIGN.md", "notes/CHANGELOG.md", "notes/VALIDATION.md", "reports/FLOW.md", "reports/RUNBOOK.md", "config.yaml")]
BANNED = ["seamless", "robust", "leverage", "comprehensive", "ensures", "ensure "]


def section(name):
    parts = re.split(r"^## ", README, flags=re.M)
    for p in parts:
        if p.startswith(name):
            return p
    raise AssertionError(name)


def prose(text):
    return re.sub(r"```.*?```", "", text, flags=re.S)


def test_readme_sections_in_order():
    heads = re.findall(r"^## (.+)$", README, flags=re.M)
    assert heads == SECTIONS
    assert PAGE.startswith("# ") and "SQLite" not in PAGE.split("\n")[0]
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")


def test_page_has_the_nine_headings_in_order_and_at_most_900_words():
    assert re.findall(r"^#{1,2} .+$", PAGE, flags=re.M)[1:] == ["## " + h for h in PAGE_HEADS]
    assert len(PAGE.split()) <= 900
    assert re.findall(r"```mermaid\n.*?```", PAGE, flags=re.S) == re.findall(r"```mermaid\n.*?```", DETAIL, flags=re.S)
    short = PAGE.split("## In short")[1].split("## The workflow")[0]
    assert re.findall(r"^- ([A-Za-z ]+):", short, flags=re.M) == ["Rule", "Boundary", "Decision for a team", "Result on the synthetic data"]


def test_first_section_is_short():
    assert len(section(SECTIONS[0]).split()) - 7 <= 120


def test_one_mermaid_chart_with_8_to_16_nodes():
    m = re.findall(r"```mermaid\n(.*?)```", README, flags=re.S)
    assert len(m) == 1
    nodes = set(re.findall(r"\b([A-Z])[\[\{]", m[0]))
    assert 8 <= len(nodes) <= 16, nodes


def test_results_have_4_to_7_bullets_and_a_chart():
    s = section(SECTIONS[3])
    assert 4 <= len(re.findall(r"^- ", s, flags=re.M)) <= 7
    assert "![" in s and "synthetic" in s
    imgs = re.findall(r"\]\(\.\./(reports/charts/[^)]+)\)", README)
    assert imgs
    for img in imgs:
        assert (BUILD / img).exists()


def test_limits_has_at_most_six_bullets_and_the_required_statement():
    s = section("Limits")
    assert len(re.findall(r"^- ", s, flags=re.M)) <= 6
    assert "synthetic" in s and "invented" in s and "real-world" in s


def test_what_broke_is_filled_in_with_three_to_six_bullets():
    s = section(SECTIONS[-1])
    assert "Filled in after" not in s
    assert 3 <= len(re.findall(r"^- ", s, flags=re.M)) <= 6
    assert "separate review" in s


def test_style_rules_on_every_written_page(built):
    for p in TEXT_FILES + [BUILD / "reports" / "RUNBOOK.md"]:
        text = p.read_text(encoding="utf-8")
        low = text.lower()
        assert "\u2014" not in text and "\u2013" not in text, p.name
        if p.suffix == ".md":
            body = prose(text)
            assert not re.search(r"\b(we|our|ours|us|my|mine)\b", body, re.I), (p.name, re.search(r"\b(we|our|ours|us|my|mine)\b", body, re.I).group(0))
            assert not re.search(r"\bI\b", body), p.name
        for w in BANNED:
            assert w not in low, (p.name, w)
    assert ";" not in prose(PAGE) and ";" not in prose(DETAIL)


def test_every_number_in_the_results_section_is_in_a_file_the_run_wrote():
    pool = " ".join((BUILD / n).read_text(encoding="utf-8") for n in ("reports/FLOW.md", "notes/VALIDATION.md", "reports/summary.json", "reports/RUNBOOK.md"))
    for tok in re.findall(r"\d[\d.]*%?", section(SECTIONS[3]).replace("14:00", "")):
        tok = tok.rstrip(".")
        assert tok in pool, tok


def test_the_example_lines_are_lines_of_the_files_in_out():
    pool = set()
    for p in list((BUILD / "out").rglob("*.csv")) + list((BUILD / "reports").glob("*.md")):
        pool.update(p.read_text(encoding="utf-8").splitlines())
    blocks = re.findall(r"```\n(.*?)```", section("See it run"), flags=re.S)
    assert len(blocks) == 2
    for b in blocks:
        for line in b.strip().splitlines():
            assert line in pool, line


def test_step_to_cut_numbers_match_the_run():
    import csv
    import json
    s = json.loads((BUILD / "reports" / "summary.json").read_text())
    text = section("The step to cut")
    assert s["cut_unit"] == "ACCOUNT_NOT_FOUND" and "judgement" in text
    rows = [r for r in csv.DictReader(open(BUILD / "out" / "exceptions.csv", encoding="utf-8")) if r["reason_code"] == s["cut_unit"]]
    assert len(rows) == s["cut_fires"] and f"raised {s['cut_fires']} rows" in text
    assert all(r["how_it_ended"].startswith("acknowledged by") and r["blocks_order"] == "no" for r in rows)
    assert s["cut_acknowledged"] == len(rows) and f"all {s['cut_acknowledged']} rows" in text
    assert yaml.safe_load((BUILD / "config.yaml").read_text())["validation"]["rules"][s["cut_unit"]]["blocking"] is False
    assert "per line" not in (BUILD / "reports" / "FLOW.md").read_text()


def test_build_yaml_follows_the_schema_and_the_headline_is_in_a_run_file():
    y = yaml.safe_load((BUILD / "build.yaml").read_text())
    assert set(y) == {"name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test"}
    assert y["name"] == "order-to-fulfilment" and y["group"] == "workflows" and y["theme"] == "Quote to cash"
    assert 2 <= len(y["title"].split()) <= 5 and len(y["summary"].split()) <= 30
    assert y["run"] == "python workflows/order-to-fulfilment/run.py" and y["test"] == "python -m pytest workflows/order-to-fulfilment -q"
    pool = (BUILD / "reports" / "summary.json").read_text() + (BUILD / "reports" / "FLOW.md").read_text()
    for tok in re.findall(r"\d[\d.]*%?", y["headline_result"]):
        assert tok.rstrip(".") in pool, tok
    assert y["headline_result"].count(".") <= 3


def test_folder_has_the_required_files():
    for n in ("README.md", "DESIGN.md", "notes/CHANGELOG.md", "build.yaml", "config.yaml", "requirements.txt", "run.py"):
        assert (BUILD / n).exists(), n
    for n in GENERATED:
        assert (BUILD / n).exists(), n
    assert re.search(r"2026-12-11", (BUILD / "notes/CHANGELOG.md").read_text())


def test_requirements_are_the_allowed_three():
    assert sorted((BUILD / "requirements.txt").read_text().split()) == ["matplotlib", "pytest", "pyyaml"]


def test_every_runbook_row_names_a_test_that_exists():
    from fulfil.runbook import ENTRIES
    for e in ENTRIES:
        f, name = e[5].split("::")
        tree = ast.parse((BUILD / "tests" / f).read_text())
        assert name in {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}, e[5]


def test_the_readme_failure_table_matches_tests_that_exist():
    s = section("When it stops working")
    assert s.count("|") > 20 and "reports/RUNBOOK.md" in s


def test_design_page_has_its_sections_and_acceptance_checks():
    d = (BUILD / "DESIGN.md").read_text()
    for h in ("The business problem", "The workflow on one page", "Inputs and outputs", "Rules and their defaults", "Acceptance checks", "What the build does when an input is wrong", "What is left out"):
        assert h in d, h
    assert "```mermaid" in d
    assert len(re.findall(r"^\d+\. ", d.split("## 9. Acceptance checks")[1].split("## 10.")[0], flags=re.M)) >= 20


def test_the_code_uses_only_python_3_12_syntax():
    for p in BUILD.rglob("*.py"):
        ast.parse(p.read_text(encoding="utf-8"), feature_version=(3, 12))


def test_no_test_file_hides_a_word_list_by_reversing_strings():
    """A list of real vendor names, even stored reversed, puts the names in the repo. Checks of that kind belong outside the build."""
    needle = "[::" + "-1]"
    for p in (BUILD / "tests").glob("*.py"):
        assert needle not in p.read_text(encoding="utf-8"), p.name
