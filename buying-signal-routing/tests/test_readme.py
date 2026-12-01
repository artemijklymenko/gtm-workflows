import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def test_the_readme_has_its_sections_and_closing_line():
    text = (HERE / "README.md").read_text(encoding="utf-8")
    for h in ("## What breaks, and how it was found", "## What was cut", "## Open decisions (owner to confirm)"):
        assert h in text
    assert text.rstrip().split("\n\n")[-1] == "Built with an AI coding assistant. The change log lists every change in order."
    assert text.count("synthetic") >= 1 and text.index("synthetic") < 2500


NUMBER = re.compile(r"(?<![\w.,])\d+(?:,\d{3})*(?:\.\d+)?")

# Numbers that describe the history of the build or the environment (38, 58, 100 and 150 are run times on a shared machine). They are in CHANGELOG.md, which is not a generated file.
HISTORY = {"163", "400", "625", "73", "38", "58", "100", "150", "3.12"}
DESIGN_HISTORY = {"600", "73"}   # a design-time size estimate, and a count from an amendment


def numbers(text):
    """Whole numbers as written: 1,256 and 42.8 and 0.0005 count, a digit run inside a longer number does not. One-digit integers are skipped."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return {n for n in NUMBER.findall(text) if len(n.replace(",", "")) >= 2 or "." in n}


def generated_numbers():
    files = [HERE / "VALIDATION.md", HERE / "config.yaml"] + list((HERE / "reports").glob("*.md"))
    return set().union(*(numbers(p.read_text(encoding="utf-8")) for p in files))


def test_every_number_in_the_readme_appears_as_a_whole_number_in_a_generated_file():
    """Numbers in the README must come from the reports, the validation page or the config, as the same number
    (a digit run inside a longer number does not count, and neither does the change log)."""
    missing = sorted(numbers((HERE / "README.md").read_text(encoding="utf-8")) - generated_numbers() - HISTORY)
    assert missing == []


def test_every_number_in_the_design_page_appears_as_a_whole_number_in_a_generated_file():
    missing = sorted(numbers((HERE / "DESIGN.md").read_text(encoding="utf-8")) - generated_numbers() - DESIGN_HISTORY)
    assert missing == []


def test_the_number_check_is_not_a_substring_check():
    assert numbers("about 1,256 alerts, 42.8% and 0.0005") == {"1,256", "42.8", "0.0005"}
    assert "427" not in numbers("a count of 1427 and 4271")
