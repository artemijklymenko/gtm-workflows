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
