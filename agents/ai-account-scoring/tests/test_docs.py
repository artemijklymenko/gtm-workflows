"""Documentation rules: what the first screen says, plain style, quoted diagram labels."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / n for n in ("README.md", "DESIGN.md", "notes/VALIDATION.md", "notes/CHANGELOG.md", "prompts/README.md", "reports/RUBRIC_REPORT.md")]
SPECIAL = re.compile(r"[:,;/()]")


def text(p):
    return p.read_text(encoding="utf-8")


def test_readme_limits_block_states_the_two_headline_facts_in_the_first_30_lines():
    lines = text(ROOT / "README.md").splitlines()
    first = "\n".join(lines[:30]).lower()
    assert "\n## limits\n" in "\n" + first + "\n"
    block = first.split("## limits", 1)[1].split("\n## ", 1)[0]
    assert "not validated" in block and "shadow mode" in block
    assert "no live model has been run" in block
    assert first.index("## limits") < first.index("```mermaid") or "```mermaid" not in first
    assert "Built with an AI coding assistant" not in "\n".join(lines)


def test_readme_follows_the_page_pattern():
    r = text(ROOT / "README.md")
    assert "Limits in short" not in r
    order = ["## What this does for a revenue team", "## Limits", "## The workflow on one page", "## What it found", "## Status"]
    positions = [r.index(h) for h in order]
    assert positions == sorted(positions)
    assert r.index("## Limits") < r.index("```mermaid")
    assert "[glossary](../../docs/GLOSSARY.md)" in r.split("```mermaid")[0]
    opener = r.split("## Limits")[0]
    assert "In the design" in opener and "shadow mode" in opener and "shown to nobody" in opener
    assert "offline template" in opener and "stands in" in opener and "no live model has run" in opener
    assert "written in advance" not in r


def test_readme_has_the_three_status_lists_and_is_about_150_lines():
    r = text(ROOT / "README.md")
    for heading in ("\nBuilt:\n", "\nBuilt but unproven:\n", "\nNot built (Planned):\n"):
        assert heading in r
    assert 120 <= len(r.splitlines()) <= 165


def test_no_em_dashes_no_emoji_no_first_person_no_one_sites():
    for p in DOCS:
        t = text(p)
        assert "—" not in t, p.name
        assert not re.search("[\U0001F300-\U0001FAFF☀-➿]", t), p.name
        assert "1 sites" not in t, p.name
    for n in ("README.md", "DESIGN.md", "notes/CHANGELOG.md", "notes/VALIDATION.md"):
        body = re.sub(r"```.*?```|`[^`]*`|\"[^\"]*\"", "", text(ROOT / n), flags=re.S)
        pat = r"\bI\b|(?i:\b(?:my|me|we|our|ours)\b)"
        assert not re.search(pat, body), (n, [m.group(0) for m in re.finditer(r".{0,25}(?:\bI\b|(?i:\b(?:my|me|we|our|ours)\b)).{0,25}", body)][:3])


def mermaid_blocks(t):
    return re.findall(r"```mermaid\n(.*?)```", t, flags=re.S)


def test_mermaid_labels_with_special_characters_are_quoted():
    seen = 0
    for n in ("README.md", "DESIGN.md"):
        for block in mermaid_blocks(text(ROOT / n)):
            seen += 1
            labels = re.findall(r"[\[{]([^\]}\n]*)[\]}]", block) + re.findall(r"--\s+([^>\n]*?)\s+-->", block)
            for lab in labels:
                if SPECIAL.search(lab):
                    assert lab.startswith('"') and lab.endswith('"'), (n, lab)
    assert seen == 2


def test_items_not_built_are_marked_planned_in_readme_and_design():
    r, d = text(ROOT / "README.md"), text(ROOT / "DESIGN.md")
    for needle in ("feeding back", "CLI command", "duplicate-account", "facts as of", "own account"):
        assert needle.lower() in r.lower(), needle
    assert "Planned" in d and d.count("Planned") >= 8
    block = mermaid_blocks(d)[0]
    assert "Planned" in block
