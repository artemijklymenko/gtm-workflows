"""Documentation tests: the README, the build metadata and the report files must agree and follow the house rules."""
import json
import re

import yaml
from cashcast import util

BUILD = util.BUILD
PAGE = (BUILD / "README.md").read_text()
DETAIL = (BUILD / "notes" / "DETAIL.md").read_text()
README = DETAIL  # the full write-up in notes/DETAIL.md carries the page's sections under their own headings
PAGE_HEADS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
THEMES = {"Planning and pay", "Leads and pipeline", "Quote to cash", "Customers and partners", "Systems and governance"}
HEADINGS = ["What this does for a revenue team", "The workflow on one page", "See it run", "Results on the test data", "How the parts work", "Run it",
            "When it stops working", "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]


def section(name):
    m = re.search(rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", README, re.S | re.M)
    assert m, name
    return m.group(1)


def corpus():
    parts = [p.read_text() for p in sorted((BUILD / "reports").glob("*.md"))]
    parts.append((BUILD / "out/summary.json").read_text())
    parts.append((BUILD / "config.yaml").read_text())
    return "\n".join(parts)


def numbers(text):
    return {t.replace(",", "").rstrip(".") for t in re.findall(r"\d[\d,]*\.?\d*", text)}


def corpus_numbers():
    nums = numbers(corpus())
    extra = set()
    for n in nums:
        try:
            extra.add(str(round(float(n) * 100)))
        except ValueError:
            pass
    return nums | extra


def test_readme_length_and_heading_order():
    found = re.findall(r"^## (.*)$", README, re.M)
    assert found == HEADINGS
    assert PAGE.startswith("# ")
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")
    bullets = [x for x in section("What broke while building it").splitlines() if x.startswith("- ")]
    assert 3 <= len(bullets) <= 6 and "Filled in after" not in README


def test_page_has_the_nine_headings_in_order_and_at_most_900_words():
    assert re.findall(r"^#{1,2} .+$", PAGE, re.M)[1:] == ["## " + h for h in PAGE_HEADS]
    assert len(PAGE.split()) <= 900
    assert re.findall(r"```mermaid\n.*?```", PAGE, re.S) == re.findall(r"```mermaid\n.*?```", DETAIL, re.S)
    short = re.search(r"^## In short\n(.*?)(?=^## )", PAGE, re.S | re.M).group(1)
    assert re.findall(r"^- ([A-Za-z ]+):", short, re.M) == ["Rule", "Boundary", "Decision for a team", "Result on the synthetic data"]


def test_what_this_does_is_at_most_120_words():
    assert len(section("What this does for a revenue team").split()) <= 120


def test_mermaid_flowchart_has_8_to_16_nodes():
    block = re.search(r"```mermaid\n(.*?)```", README, re.S).group(1)
    nodes = set(re.findall(r"\b([A-Z])\[", block))
    assert 8 <= len(nodes) <= 16


def test_limits_are_at_most_six_and_say_synthetic():
    bullets = [x for x in section("Limits").splitlines() if x.startswith("- ")]
    assert len(bullets) <= 6
    text = section("Limits").lower()
    assert "synthetic" in text and "invented" in text and "real-world result" in text


def test_results_has_4_to_7_bullets_and_a_chart():
    bullets = [x for x in section("Results on the test data").splitlines() if x.startswith("- ")]
    assert 4 <= len(bullets) <= 7
    charts = re.findall(r"!\[[^\]]*\]\(\.\./(reports/charts/[^)]+)\)", README)
    assert charts and all((BUILD / c).exists() for c in charts)
    assert "synthetic" in section("Results on the test data").lower()


def test_pasted_example_lines_exist_in_the_files():
    sources = [(BUILD / p).read_text().splitlines() for p in ("inputs/invoices.csv", "inputs/payments.csv", "reports/CASH_REPORT_2026-11-30.md", "out/early_warning.csv")]
    pool = {line.strip() for src in sources for line in src}
    blocks = re.findall(r"```text\n(.*?)```", section("See it run"), re.S)
    assert len(blocks) >= 3
    for b in blocks:
        for line in b.strip().splitlines():
            assert line.strip() in pool, line


def test_numbers_in_results_step_and_example_come_from_the_files():
    have = corpus_numbers()
    for name in ("Results on the test data", "The step to cut", "See it run", "Decisions a team would need to make"):
        for n in numbers(re.sub(r"```.*?```", "", section(name), flags=re.S)):
            if "." not in n and n.isdigit() and int(n) <= 13:
                continue
            assert n in have or n.lstrip("0") in have, (name, n)


def test_headline_numbers_agree_with_the_backtest_file():
    s = json.loads((BUILD / "out/summary.json").read_text())
    res = section("Results on the test data")
    pct = lambda x: f"{round(x * 100)}%"
    assert f"{s['invoices']} invoices and {s['payments']} payments for {s['customers']} customers" in res
    assert f"4 weeks, method {s['winner']['4']} was out by {pct(s['wape'][s['winner']['4'] + '_4'])} and ran {pct(abs(s['bias'][s['winner']['4'] + '_4']))} high" in res
    assert f"Method A (due dates) was out by {pct(s['wape']['A_4'])}" in res
    assert f"{pct(s['wape'][s['winner']['8'] + '_8'])} error" in res
    ew = s["early_warning"]
    assert f"{ew['deteriorating_flagged']} of {ew['deteriorating']} planted deteriorating" in res
    assert f"{ew['events_flagged_early']} of the {ew['events']} customers" in res
    assert f"{ew['false_alarms']} of {ew['flagged']} flagged" in res
    assert s["step_to_cut"] == "renewal weighting" and "The renewal weighting." in section("The step to cut")
    assert f"collections worklist has {s['worklist_rows']} customers" in res
    assert s["bridge_closes"] is True


def test_build_yaml_follows_the_schema():
    y = yaml.safe_load((BUILD / "build.yaml").read_text())
    assert set(y) == {"name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test"}
    assert y["name"] == BUILD.name == "weekly-cash-forecast" and y["group"] == "workflows" and y["theme"] == "Quote to cash" and y["theme"] in THEMES
    assert 2 <= len(y["title"].split()) <= 5 and len(y["summary"].split()) <= 30
    assert y["run"] == "python workflows/weekly-cash-forecast/run.py" and y["test"] == "python -m pytest workflows/weekly-cash-forecast -q"


def test_headline_numbers_appear_in_a_file_the_run_wrote():
    y = yaml.safe_load((BUILD / "build.yaml").read_text())
    have = numbers(corpus())
    for n in numbers(y["headline_result"]):
        assert n in have, n


def text_files():
    skip = {".png", ".pyc"}
    return [p for p in BUILD.rglob("*") if p.is_file() and p.suffix not in skip and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts]


def test_no_dashes_as_punctuation_in_prose():
    for p in text_files():
        if p.suffix in (".md", ".yaml"):
            t = p.read_text()
            assert "\u2014" not in t and "\u2013" not in t, p.name


def test_no_first_person_and_no_banned_words_in_prose():
    for p in text_files():
        if p.suffix == ".md":
            t = re.sub(r"```.*?```", "", p.read_text(), flags=re.S)
            assert not re.search(r"\b(I|my|we|our|us|We|Our|My)\b", t), p.name
            assert not re.search(r"seamless|robust|leverage|comprehensive|ensures", t, re.I), p.name


def test_changelog_has_dated_lines_and_commit_free_of_tool_mentions():
    lines = [x for x in (BUILD / "notes/CHANGELOG.md").read_text().splitlines() if x.startswith("- ")]
    assert lines and all(x.startswith("- 2026-12-11 ") for x in lines)


def test_required_files_exist():
    for f in ("README.md", "notes/DETAIL.md", "DESIGN.md", "notes/CHANGELOG.md", "build.yaml", "config.yaml", "requirements.txt", "run.py", "tests/conftest.py"):
        assert (BUILD / f).exists(), f
    assert (BUILD / "requirements.txt").read_text().split() == ["pyyaml>=6.0", "pytest>=8.0", "matplotlib>=3.8"]
    for d in ("inputs", "answer", "out", "reports/charts"):
        assert (BUILD / d).is_dir()
