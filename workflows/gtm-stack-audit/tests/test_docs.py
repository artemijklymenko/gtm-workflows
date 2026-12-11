import csv
import re

import yaml

from stackaudit.config import HERE

README = (HERE / "README.md").read_text(encoding="utf-8")
MD_FILES = [HERE / "README.md", HERE / "DESIGN.md", HERE / "CHANGELOG.md", *sorted((HERE / "reports").glob("*.md"))]
SUMMARY = {r["key"]: r for r in csv.DictReader(open(HERE / "out" / "summary.csv", encoding="utf-8"))}
ALLOWED = "".join(p.read_text(encoding="utf-8") for p in sorted((HERE / "reports").glob("*.md"))) + "".join(
    p.read_text(encoding="utf-8") for p in sorted((HERE / "out").glob("*.csv")))
BLOCKLIST = ["salesforce", "hubspot", "gong", "outreach.io", "apollo", "zoominfo", "docusign", "calendly", "slack", "zoom ", "clearbit", "looker", "tableau", "pipedrive", "intercom",
             "marketo", "pardot", "mailchimp", "stripe", "xero", "netsuite", "snowflake", "bigquery", "linkedin", "gmail", "excel", "powerpoint", "openai", "chatgpt", "copilot"]


def test_readme_follows_the_pattern_and_the_length():
    lines = README.split("\n")
    assert 120 <= len(lines) <= 160
    heads = [l for l in lines if l.startswith("## ")]
    assert heads == ["## What this does for a revenue team", "## The workflow on one page", "## See it run", "## Results on the test data", "## How the parts work", "## Run it",
                     "## When it stops working", "## The step to cut", "## Limits", "## Decisions a team would need to make", "## What broke while building it"]
    assert lines[0].startswith("# ")
    assert README.rstrip().endswith("Filled in after the independent review.")


def test_what_this_does_is_at_most_120_words():
    body = README.split("## What this does for a revenue team")[1].split("##")[0]
    assert len(body.split()) <= 120


def test_limits_has_at_most_six_bullets_and_says_synthetic():
    limits = README.split("## Limits")[1].split("## ")[0]
    assert len([l for l in limits.split("\n") if l.startswith("- ")]) <= 6
    assert "synthetic" in limits and "invented" in limits and "real-world" in limits


def test_mermaid_flowchart_has_8_to_16_nodes():
    block = README.split("```mermaid")[1].split("```")[0]
    nodes = set(re.findall(r"^\s*([A-Z]+)(?:\[|\s*-->|\s*-\.)", block, flags=re.M)) | set(re.findall(r"-->\s*(?:\|[^|]*\|\s*)?([A-Z]+)\[", block))
    assert 8 <= len(nodes) <= 16, nodes


def test_chart_files_exist_and_are_embedded():
    for n in re.findall(r"!\[[^\]]*\]\((reports/charts/[^)]+)\)", README):
        assert (HERE / n).exists(), n
    assert len(re.findall(r"!\[[^\]]*\]\(reports/charts/", README)) >= 1


def test_worked_example_lines_are_pasted_from_the_files():
    block = README.split("## See it run")[1].split("```")[1]
    corpus = {p: p.read_text(encoding="utf-8") for p in list((HERE / "inputs").glob("*.csv")) + list((HERE / "out").glob("*.csv")) + list((HERE / "reports").glob("*.md"))}
    lines = [l for l in block.split("\n") if l.strip()]
    assert len(lines) >= 4
    for l in lines:
        assert any(l in text.split("\n") for text in corpus.values()), l[:80]


def test_every_money_percent_and_thousands_number_in_the_readme_is_in_a_written_file():
    text = re.sub(r"```.*?```", "", README, flags=re.S)
    tokens = set(re.findall(r"€\d{1,3}(?:,\d{3})*", text)) | set(re.findall(r"\b\d{1,3}(?:,\d{3})+\b", text)) | set(re.findall(r"\d+(?:\.\d+)?%", text))
    assert len(tokens) >= 12
    for tok in tokens:
        assert tok in ALLOWED, tok


def test_headline_counts_in_the_readme_match_the_summary_file():
    for key in ("total_annual_spend_eur", "saving_all_low_eur", "saving_all_high_eur", "saving_all_in_year_low_eur", "saving_all_in_year_high_eur", "saving_quick_low_eur",
                "saving_quick_high_eur", "saving_medium_low_eur", "saving_large_high_eur", "saving_share_of_spend_low_pct", "saving_share_of_spend_high_pct"):
        assert SUMMARY[key]["display"] in README, key
    for key, phrase in (("seats_assigned", "Of {} assigned seats"), ("seats_leaver", "{} belong to leavers"), ("seats_unassigned", "{} more are bought"),
                        ("plan_items", "The plan has {} items"), ("pairs_flagged_plain", "flags {} and would"), ("tools_retired_plain", "retire {} tools"),
                        ("pairs_flagged_weighted", "{} of 231 tool pairs")):
        assert phrase.format(SUMMARY[key]["value"]) in README, key
    unused = int(SUMMARY["seats_unused_never"]["value"]) + int(SUMMARY["seats_unused_lapsed"]["value"])
    assert f"{unused} are unused" in README


def test_rubric_scores_in_the_readme_match_the_scores_file():
    pts = [SUMMARY[f"rubric_RQ{n}"]["value"] for n in (1, 2, 3)]
    assert f"gave {pts[0]}, {pts[1]} and {pts[2]} points out of 14" in README


def test_dates_named_in_the_readme_are_in_the_calendar():
    cal = {r["tool_name"]: r for r in csv.DictReader(open(HERE / "out" / "renewal_calendar.csv", encoding="utf-8"))}
    assert cal["Intent data"]["status"] == "missed" and cal["Intent data"]["renewal_date"] in README and cal["Intent data"]["saving_starts"] in README
    assert cal["Conversation recording"]["status"] == "act now" and cal["Conversation recording"]["notice_deadline"] in README


def test_build_yaml_follows_the_schema():
    d = yaml.safe_load((HERE / "build.yaml").read_text(encoding="utf-8"))
    assert list(d) == ["name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test"]
    assert d["name"] == "gtm-stack-audit" and d["group"] == "workflows" and d["theme"] == "Systems and governance"
    assert 2 <= len(d["title"].split()) <= 5
    assert len(d["summary"].split()) <= 30
    assert d["run"] == "python workflows/gtm-stack-audit/run.py" and d["test"] == "python -m pytest workflows/gtm-stack-audit -q"


def test_numbers_in_the_headline_result_appear_in_a_file_the_run_wrote():
    d = yaml.safe_load((HERE / "build.yaml").read_text(encoding="utf-8"))
    nums = re.findall(r"[\d,]+(?:\.\d+)?%?", d["headline_result"])
    assert len([n for n in nums if len(n) > 2]) >= 5
    for n in nums:
        n = n.strip(",")
        if n:
            assert n in ALLOWED, n


def test_no_dashes_as_punctuation_or_first_person_in_the_documents():
    for p in MD_FILES:
        text = re.sub(r"`[^`]*`", "", re.sub(r"```.*?```", "", p.read_text(encoding="utf-8"), flags=re.S))
        assert "—" not in text and "–" not in text, p.name
        assert not re.search(r"\b(I|I'm|I've|my|me|we|our|us)\b", text), (p.name, re.search(r"\b(I|I'm|I've|my|me|we|our|us)\b", text).group())
        for w in ("seamless", "robust", "leverage", "comprehensive", "ensures", "ai assistant"):
            assert w not in text.lower(), (p.name, w)


def test_no_real_product_names_anywhere_in_the_build():
    for p in list(HERE.rglob("*")):
        if p.is_dir() or p.suffix not in (".md", ".csv", ".yaml", ".py", ".txt") or "tests" in p.parts or "__pycache__" in p.parts or ".pytest_cache" in p.parts:
            continue
        text = p.read_text(encoding="utf-8").lower()
        for w in BLOCKLIST:
            assert w not in text, (p.relative_to(HERE), w)


def test_changelog_has_one_dated_line_per_entry():
    lines = [l for l in (HERE / "CHANGELOG.md").read_text(encoding="utf-8").split("\n")[1:] if l.strip()]
    assert lines and all(re.match(r"- 2026-12-11 \S", l) for l in lines)


def test_design_page_has_the_required_parts():
    d = (HERE / "DESIGN.md").read_text(encoding="utf-8")
    for h in ("business problem", "workflow", "Inputs and outputs", "Rules and defaults", "What working means", "missing, late, duplicated or malformed", "Left out"):
        assert h.lower() in d.lower(), h
    assert "```mermaid" in d
    assert len(re.findall(r"^\d+\. ", d.split("## 5.")[1].split("## 6.")[0], flags=re.M)) >= 15
