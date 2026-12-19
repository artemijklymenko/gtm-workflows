"""The README keeps the shared page pattern and the main limits stay near the top."""
import re
from pathlib import Path

BUILD = Path(__file__).resolve().parent.parent
PAGE = (BUILD / "README.md").read_text(encoding="utf-8")
# The full write-up in notes/DETAIL.md carries the page's sections under their own headings.
README = (BUILD / "notes" / "DETAIL.md").read_text(encoding="utf-8")
PAGE_HEADS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]


def test_page_has_the_nine_headings_in_order_and_at_most_900_words():
    assert re.findall(r"^#{1,2} .+$", PAGE, flags=re.M)[1:] == ["## " + h for h in PAGE_HEADS]
    assert len(PAGE.split()) <= 900
    assert README.startswith("The full write-up behind the build's page: method, worked examples and every result.")
    assert re.findall(r"```mermaid\n.*?```", PAGE, flags=re.S) == re.findall(r"```mermaid\n.*?```", README, flags=re.S)
    short = PAGE.split("## In short")[1].split("## The workflow")[0]
    assert re.findall(r"^- ([A-Za-z ]+):", short, flags=re.M) == ["Rule", "Boundary", "Decision for a team", "Result on the synthetic data"]


def test_the_page_keeps_its_honest_claims():
    assert "44 of 44" in PAGE
    assert "not built, by decision" in PAGE.split("## The workflow")[1].split("## What it found")[0]
    limits = PAGE.split("## Limits")[1].split("## In a real stack")[0]
    assert "not built, by decision" in limits and "credit lines could not be tested" in limits
    assert "fictional" in limits and "a design only" in PAGE


def test_readme_follows_the_page_pattern():
    order = ["## What this does for a revenue team", "## Limits", "## The workflow on one page", "## What it found", "## Status"]
    positions = [README.index(h) for h in order]
    assert positions == sorted(positions)
    assert README.index("## Limits") < README.index("```mermaid")
    assert "Limits in short" not in README
    assert "[glossary](../../../docs/GLOSSARY.md)" in README.split("```mermaid")[0]


def test_readme_limits_are_in_the_first_30_lines_and_the_opener_does_not_overclaim():
    lines = README.splitlines()
    first30 = "\n".join(lines[:30])
    assert "## Limits" in first30
    assert "not built" in first30 and "by decision" in first30 and "credit lines could not be tested" in first30
    opener = README.split("## Limits")[0]
    assert "Once the approval workflow is built" not in opener and "would all work from" in opener


def test_the_in_short_section_exists_and_is_at_most_ten_lines():
    import re as _re
    m = _re.search(r"^## In short\n(.*?)(?=^## )", README, _re.S | _re.M)
    assert m, "the README needs an 'In short' section"
    lines = [l for l in m.group(1).splitlines() if l.strip()]
    assert 3 <= len(lines) <= 10 and all(l.startswith("- ") for l in lines)
    low = m.group(1).lower()
    assert "rule:" in low and "boundary:" in low and "decision" in low and "result on the synthetic data" in low
    assert README.index("## What this does for a revenue team") < README.index("## In short") < README.index("## The workflow on one page")
