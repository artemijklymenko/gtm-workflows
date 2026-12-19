"""The README is a short page. What used to be on it is in notes/DETAIL.md. Tests that look for a phrase read both."""
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def page(root=HERE):
    return (Path(root) / "README.md").read_text(encoding="utf-8")


def detail(root=HERE):
    return (Path(root) / "notes" / "DETAIL.md").read_text(encoding="utf-8")


def both(root=HERE):
    return page(root) + "\n" + detail(root)
