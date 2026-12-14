"""The README keeps the shared page pattern and the main limits stay near the top."""
from pathlib import Path

README = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")


def test_readme_follows_the_page_pattern():
    order = ["## What this does for a revenue team", "## Limits", "## The workflow on one page", "## What it found", "## Status"]
    positions = [README.index(h) for h in order]
    assert positions == sorted(positions)
    assert README.index("## Limits") < README.index("```mermaid")
    assert "Limits in short" not in README
    assert "[glossary](../../docs/GLOSSARY.md)" in README.split("```mermaid")[0]


def test_readme_limits_are_in_the_first_30_lines_and_the_opener_does_not_overclaim():
    lines = README.splitlines()
    first30 = "\n".join(lines[:30])
    assert "## Limits" in first30
    assert "not built" in first30 and "by decision" in first30 and "credit lines could not be tested" in first30
    opener = README.split("## Limits")[0]
    assert "Once the approval workflow is built" not in opener and "would all work from" in opener
