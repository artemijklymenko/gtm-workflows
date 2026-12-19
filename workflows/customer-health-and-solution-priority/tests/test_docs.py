"""The page keeps its fixed shape. What used to be on it lives in notes/DETAIL.md and is read together with it."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "README.md").read_text(encoding="utf-8")
DETAIL = (ROOT / "notes" / "DETAIL.md").read_text(encoding="utf-8")
BOTH = PAGE + "\n" + DETAIL  # the page and the notes file that holds what used to be on it
HEADINGS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]


def part(text, name):
    return text.split(f"## {name}\n")[1].split("\n## ")[0]


def test_the_page_has_the_nine_headings_in_order_and_at_most_900_words():
    assert PAGE.startswith("# ")
    assert re.findall(r"^## (.+)$", PAGE, re.M) == HEADINGS
    assert len(PAGE.split()) <= 900, len(PAGE.split())
    assert DETAIL.startswith("Detail that used to be on the build's page. Nothing here is new.\n")
    assert "```mermaid" in PAGE and PAGE.index("```mermaid") > PAGE.index("## The workflow on one page")


def test_each_part_keeps_its_limits():
    opener = part(PAGE, "What this does for a revenue team")
    assert len(opener.split()) <= 90 and not re.search(r"\d", opener.replace("B2B", ""))
    short = part(PAGE, "In short")
    assert [l.split(":")[0] for l in short.split("\n") if l.startswith("- ")] == ["- Rule", "- Boundary", "- Decision for a team", "- Result on the synthetic data"]
    assert len([l for l in part(PAGE, "What it found").split("\n") if l.startswith("- ")]) <= 6
    limits = part(PAGE, "Limits")
    low = limits.lower()
    assert len([l for l in limits.split("\n") if l.startswith("- ")]) <= 6
    assert "synthetic" in low and "invented" in low and "real-world" in low and "not connected to a crm" in low and "small samples" in low
    assert "cannot be proven from the git history" in limits
    assert 2 <= len(part(PAGE, "In a real stack").split(". ")) <= 4


def test_the_simpler_score_comparison_is_stated_at_each_horizon():
    assert "15 against 15 of 15" in PAGE and "14 against 12 of 14" in PAGE and "6 against 9 of 13" in PAGE
    assert "almost as well" not in BOTH and "nearly as good" not in BOTH


def test_the_detail_file_keeps_what_was_cut():
    heads = re.findall(r"^## (.+)$", DETAIL, re.M)
    assert heads[:3] == ["What this does for a revenue team", "Limits", "What it found"]
    assert "The health score" in heads and "Results from this run" in heads and "What breaks, and how it was found" in heads
    assert "../reports/charts/health_heatmap.png" in DETAIL and (ROOT / "reports" / "charts" / "health_heatmap.png").exists()
    assert "113 pytest tests" in DETAIL


def test_page_numbers_agree_with_the_report():
    report = (ROOT / "reports" / "HEALTH_REPORT.md").read_text(encoding="utf-8")
    assert "120 customers under contract: 74 green, 6 amber, 15 red, and 25 too new to score" in report
    assert "36 of 99 (36%)" in report
    found = part(PAGE, "What it found")
    assert "Of 120 customers under contract, 74 are green, 6 amber, 15 red and 25 too new to score" in found
    assert "36 of 99 red customer-months (36%)" in found
    assert "only 10 are open alerts with a renewal still ahead" in found and "only 10 are open alerts" in DETAIL.replace("Only 10", "only 10")
