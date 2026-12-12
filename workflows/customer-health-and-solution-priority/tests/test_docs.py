"""The README keeps the page pattern: what it does, limits above the diagram, findings."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_readme_keeps_the_page_pattern_and_the_limits_on_the_first_screen():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    first30 = "\n".join(text.split("\n")[:30])
    low = first30.lower()
    assert "limits in short" not in text.lower()
    assert "## Limits" in first30 and "synthetic" in low and "not connected to a crm" in low and "small samples" in low
    assert "cannot be proven from the git history" in first30
    order = ["## What this does for a revenue team", "## Limits", "## The workflow on one page", "```mermaid", "## What it found"]
    positions = [text.index(h) for h in order]
    assert positions == sorted(positions)
    limits = text.split("## Limits\n")[1].split("\n## ")[0]
    bullets = [l for l in limits.split("\n") if l.startswith("- ")]
    assert 3 <= len(bullets) <= 5 and bullets[-1] == "- Terms are explained in the [glossary](../../docs/GLOSSARY.md)."
    opener = text.split("## What this does for a revenue team")[1].split("\n## ")[0]
    assert not re.search(r"\d", opener.replace("B2B", ""))
    found = text.split("## What it found\n")[1].split("\n## ")[0]
    assert len([l for l in found.split("\n") if l.startswith("- ")]) <= 6


def test_the_simpler_score_comparison_is_stated_at_each_horizon():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "15 against 15 of 15" in text and "14 against 12 of 14" in text and "6 against 9 of 13" in text
    assert "almost as well" not in text and "nearly as good" not in text
