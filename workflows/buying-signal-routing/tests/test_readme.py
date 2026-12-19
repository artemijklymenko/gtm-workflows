import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


PAGE_HEADINGS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
DETAIL_HEADINGS = ["What this does for a revenue team", "Limits", "What it found", "Stages and reason codes", "How the evidence is built",
                   "Validation against the answer file", "What breaks, and how it was found", "The one step to cut, as a recommendation",
                   "Two single-rule experiments (in-sample, not applied)", "What was cut", "What a real signal programme has that this does not",
                   "Decisions a team would need to make", "How it is tested", "Run it"]


def section(text, name):
    return text.split(f"## {name}\n")[1].split("\n## ")[0]


def test_the_page_has_the_eight_headings_in_order_and_at_most_900_words():
    text = (HERE / "README.md").read_text(encoding="utf-8")
    assert text.startswith("# ")
    assert re.findall(r"^## (.+)$", text, re.M) == PAGE_HEADINGS
    assert len(text.split()) <= 900, len(text.split())
    assert "Built with an AI coding assistant" not in text   # said once, in the top-level README
    assert text.index("## The workflow on one page") < text.index("```mermaid") < text.index("## What it found")


def test_each_part_of_the_page_keeps_its_limits():
    text = (HERE / "README.md").read_text(encoding="utf-8")
    opener = section(text, "What this does for a revenue team")
    assert len(opener.split()) <= 90 and not re.search(r"\d", opener.replace("B2B", ""))
    short = section(text, "In short")
    assert [l.split(":")[0] for l in short.split("\n") if l.startswith("- ")] == ["- Rule", "- Boundary", "- Decision for a team", "- Result on the synthetic data"]
    assert len([l for l in section(text, "What it found").split("\n") if l.startswith("- ")]) <= 6
    limits = section(text, "Limits")
    low = limits.lower()
    assert len([l for l in limits.split("\n") if l.startswith("- ")]) <= 6
    assert "synthetic" in low and "no real rep saw an alert" in low and "nothing is connected" in low
    assert "cannot be proven from the git history" in limits and "3 to 40 days" in limits
    assert 2 <= len(section(text, "In a real stack").split(". ")) <= 4


def test_the_detail_file_holds_what_was_cut():
    detail = (HERE / "notes/DETAIL.md").read_text(encoding="utf-8")
    assert detail.startswith("The full write-up behind the build's page: method, worked examples and every result.\n")
    assert re.findall(r"^## (.+)$", detail, re.M) == DETAIL_HEADINGS
    assert "[glossary](../../../docs/GLOSSARY.md)" in detail and "](../reports/charts/volume_by_stage.png)" in detail
    assert "## The one step to cut" in detail and (HERE / "notes/FINDINGS.md").exists() and "(FINDINGS.md)" in detail


NUMBER = re.compile(r"(?<![\w.,])\d+(?:,\d{3})*(?:\.\d+)?")

# Numbers that describe the history of the build or the environment (38, 58, 100 and 205 are run times on a shared machine). They are in notes/CHANGELOG.md, which is not a generated file.
HISTORY = {"163", "400", "625", "73", "38", "58", "100", "205", "3.12"}
DESIGN_HISTORY = {"600", "73"}   # a design-time size estimate, and a count from an amendment


def numbers(text):
    """Whole numbers as written: 1,256 and 42.8 and 0.0005 count, a digit run inside a longer number does not. One-digit integers are skipped."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return {n for n in NUMBER.findall(text) if len(n.replace(",", "")) >= 2 or "." in n}


def generated_numbers():
    files = [HERE / "notes/VALIDATION.md", HERE / "config.yaml"] + list((HERE / "reports").glob("*.md"))
    return set().union(*(numbers(p.read_text(encoding="utf-8")) for p in files))


def test_every_number_in_the_readme_appears_as_a_whole_number_in_a_generated_file():
    """Numbers in the README must come from the reports, the validation page or the config, as the same number
    (a digit run inside a longer number does not count, and neither does the change log)."""
    missing = sorted(numbers((HERE / "README.md").read_text(encoding="utf-8") + (HERE / "notes/DETAIL.md").read_text(encoding="utf-8")) - generated_numbers() - HISTORY)
    assert missing == []


def test_every_number_in_the_design_page_appears_as_a_whole_number_in_a_generated_file():
    missing = sorted(numbers((HERE / "DESIGN.md").read_text(encoding="utf-8")) - generated_numbers() - DESIGN_HISTORY)
    assert missing == []


def test_the_number_check_is_not_a_substring_check():
    assert numbers("about 1,256 alerts, 42.8% and 0.0005") == {"1,256", "42.8", "0.0005"}
    assert "427" not in numbers("a count of 1427 and 4271")
