import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def test_the_readme_has_its_sections_and_closing_line():
    text = (HERE / "README.md").read_text(encoding="utf-8")
    for h in ("## What breaks, and how it was found", "## What was cut", "## Open decisions (owner to confirm)"):
        assert h in text
    assert text.rstrip().split("\n\n")[-1] == "Built with an AI coding assistant. The change log lists every change in order."
    assert text.count("synthetic") >= 1 and text.index("synthetic") < 2500


def test_every_large_number_in_the_readme_appears_in_a_generated_file():
    """Numbers in the README must come from the reports, validation, change log or config, not from memory."""
    readme = re.sub(r"```.*?```", "", (HERE / "README.md").read_text(encoding="utf-8"), flags=re.S)
    sources = "\n".join(p.read_text(encoding="utf-8") for p in [HERE / "VALIDATION.md", HERE / "CHANGELOG.md", HERE / "config.yaml"] + list((HERE / "reports").glob("*.md")))
    missing = [n for n in set(re.findall(r"\b\d{1,3}(?:,\d{3})+\b|\b\d{3,}\b", readme)) if n not in sources]
    assert missing == []
