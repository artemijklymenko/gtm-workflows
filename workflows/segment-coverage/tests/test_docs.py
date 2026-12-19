"""The written documents obey a few mechanical rules, so they cannot drift back."""
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
with open(os.path.join(ROOT, "README.md")) as _f:
    PAGE = _f.read()
with open(os.path.join(ROOT, "notes", "DETAIL.md")) as _f:
    DETAIL = _f.read()
PAGE_HEADS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]


def test_page_has_the_nine_headings_in_order_and_at_most_900_words():
    assert re.findall(r"^#{1,2} .+$", PAGE, flags=re.M)[1:] == ["## " + h for h in PAGE_HEADS]
    assert len(PAGE.split()) <= 900
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")
    assert mermaid_blocks(PAGE) == mermaid_blocks(DETAIL)
    short = PAGE.split("## In short")[1].split("## The workflow")[0]
    assert re.findall(r"^- ([A-Za-z ]+):", short, flags=re.M) == ["Rule", "Boundary", "Decision for a team", "Result on the synthetic data"]
    limits = PAGE.split("## Limits\n")[1].split("\n## ")[0].lower()
    assert "synthetic" in limits and "planning model" in limits and "cannot be proven from the git history" in limits and "written after the answer key was read" in limits


def mermaid_blocks(text):
    return re.findall(r"```mermaid\n(.*?)```", text, flags=re.S)


def test_every_mermaid_label_with_punctuation_is_quoted():
    found = 0
    for name in ("README.md", "notes/DETAIL.md", "DESIGN.md"):
        with open(os.path.join(ROOT, name)) as f:
            for block in mermaid_blocks(f.read()):
                for label in re.findall(r"\[(.*?)\]\s*(?:-->|$)", block, flags=re.M) + re.findall(r"\|(.*?)\|", block):
                    found += 1
                    if re.search(r"[:,;/()]", label):
                        assert label.startswith('"') and label.endswith('"'), (name, label)
    assert found > 10


def test_the_two_workflow_diagrams_agree():
    with open(os.path.join(ROOT, "README.md")) as f:
        a = mermaid_blocks(f.read())[0]
    with open(os.path.join(ROOT, "DESIGN.md")) as f:
        b = mermaid_blocks(f.read())[0]
    assert a.strip() == b.strip()


def test_no_document_leaves_a_decision_to_a_named_person():
    for path in glob.glob(os.path.join(ROOT, "*.md")) + [os.path.join(ROOT, "notes", "DETAIL.md")] + glob.glob(os.path.join(ROOT, "reports", "*.md")):
        with open(path) as f:
            text = f.read()
        assert "for Artem" not in text, path
        assert "—" not in text and "–" not in text, path


def test_design_body_does_not_describe_removed_machinery():
    with open(os.path.join(ROOT, "DESIGN.md")) as f:
        text = f.read()
    body = text.split("## Amendments")[0]
    for gone in ("Wilson", "cycle ratio", "inferred", "hire is suggested"):
        assert gone not in body.replace("The cycle ratio, average-deal-size shrinkage and Wilson interval: no decision used them.", ""), gone
    assert "463" in body and "401" in body


def test_the_readme_puts_the_limits_on_the_first_screen_and_keeps_its_order():
    text = DETAIL
    lines = text.split("\n")
    first30 = "\n".join(lines[:30])
    low = first30.lower()
    assert "limits in short" not in text.lower()
    assert "## Limits" in first30 and "synthetic" in low and "planning model" in low
    assert "cannot be proven from the git history" in first30 and "written after the answer key was read" in first30
    assert "Built with an AI coding assistant" not in text   # said once, in the top-level README
    order = ["## What this does for a revenue team", "## Limits", "## The workflow on one page", "```mermaid", "## What it found", "## What breaks, and how it was found"]
    positions = [text.index(h) for h in order]
    assert positions == sorted(positions)
    limits = text.split("## Limits\n")[1].split("\n## ")[0]
    bullets = [l for l in limits.split("\n") if l.startswith("- ")]
    assert 3 <= len(bullets) <= 5 and bullets[-1] == "- Terms are explained in the [glossary](../../../docs/GLOSSARY.md)."
    assert "notes/VALIDATION.md" in limits
    opener = text.split("## What this does for a revenue team")[1].split("\n## ")[0]
    assert not re.search(r"\d", opener)
    found = text.split("## What it found\n")[1].split("\n## ")[0]
    assert len([l for l in found.split("\n") if l.startswith("- ")]) <= 6
