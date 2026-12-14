import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def test_the_readme_has_its_sections_and_the_limits_on_the_first_screen():
    text = (HERE / "README.md").read_text(encoding="utf-8")
    for h in ("## What breaks, and how it was found", "## What was cut", "## Decisions a team would need to make"):
        assert h in text
    assert "Built with an AI coding assistant" not in text   # said once, in the top-level README
    lines = text.split("\n")
    first30 = "\n".join(lines[:30])
    low = first30.lower()
    assert "limits in short" not in text.lower()
    assert "## Limits" in first30 and "synthetic" in low and "no real rep saw an alert" in low and "nothing is connected" in low
    assert "cannot be proven from the git history" in first30 and "3 to 40 days" in first30
    limits = text.split("## Limits\n")[1].split("\n## ")[0]
    bullets = [l for l in limits.split("\n") if l.startswith("- ")]
    assert 3 <= len(bullets) <= 5 and bullets[-1] == "- Terms are explained in the [glossary](../../docs/GLOSSARY.md)."
    assert text.index("## What this does for a revenue team") < text.index("## Limits") < text.index("## The workflow on one page") < text.index("```mermaid") < text.index("## What it found") < text.index("## What breaks, and how it was found")
    opener = text.split("## What this does for a revenue team")[1].split("\n## ")[0]
    assert not re.search(r"\d", opener.replace("`../../company/`", "").replace("B2B", ""))
    found = text.split("## What it found\n")[1].split("\n## ")[0]
    assert len([l for l in found.split("\n") if l.startswith("- ")]) <= 6
    assert "## The one step to cut" in text and (HERE / "notes/FINDINGS.md").exists() and "notes/FINDINGS.md" in text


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
    missing = sorted(numbers((HERE / "README.md").read_text(encoding="utf-8")) - generated_numbers() - HISTORY)
    assert missing == []


def test_every_number_in_the_design_page_appears_as_a_whole_number_in_a_generated_file():
    missing = sorted(numbers((HERE / "DESIGN.md").read_text(encoding="utf-8")) - generated_numbers() - DESIGN_HISTORY)
    assert missing == []


def test_the_number_check_is_not_a_substring_check():
    assert numbers("about 1,256 alerts, 42.8% and 0.0005") == {"1,256", "42.8", "0.0005"}
    assert "427" not in numbers("a count of 1427 and 4271")
