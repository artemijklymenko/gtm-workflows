import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def test_the_readme_has_its_sections_and_closing_line():
    text = (HERE / "README.md").read_text(encoding="utf-8")
    for h in ("## What breaks, and how it was found", "## What was cut", "## Open decisions (owner to confirm)"):
        assert h in text
    assert text.rstrip().split("\n\n")[-1] == "Built with an AI coding assistant. The change log lists every change in order."
    assert text.count("synthetic") >= 1 and text.index("synthetic") < 2500
