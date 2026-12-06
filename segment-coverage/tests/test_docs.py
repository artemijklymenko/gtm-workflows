"""The written documents obey a few mechanical rules, so they cannot drift back."""
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")


def mermaid_blocks(text):
    return re.findall(r"```mermaid\n(.*?)```", text, flags=re.S)


def test_every_mermaid_label_with_punctuation_is_quoted():
    found = 0
    for name in ("README.md", "DESIGN.md"):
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
    for path in glob.glob(os.path.join(ROOT, "*.md")) + glob.glob(os.path.join(ROOT, "reports", "*.md")):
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
    with open(os.path.join(ROOT, "README.md")) as f:
        text = f.read()
    first30 = "\n".join(text.split("\n")[:30]).lower()
    assert "limits in short" in first30 and "synthetic" in first30 and "planning model" in first30
    assert "Built with an AI coding assistant" not in text   # said once, in the top-level README
    order = ["## What this does for a revenue team", "```mermaid", "## Limits", "## What it found", "## What breaks, and how it was found"]
    positions = [text.index(h) for h in order]
    assert positions == sorted(positions)
    assert "VALIDATION.md" in text.split("## Limits")[1].split("## What it found")[0]
