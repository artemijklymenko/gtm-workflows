import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def test_readme_quotes_only_numbers_the_code_produced(built):
    _, s, _ = built
    readme = ((HERE / "README.md").read_text(encoding="utf-8") + (HERE / "notes/DETAIL.md").read_text(encoding="utf-8") + (HERE / "notes/FINDINGS.md").read_text(encoding="utf-8")
              + (HERE / "notes/ENGINEERING.md").read_text(encoding="utf-8"))
    for key in ("closed-won deals in the window (all enter the pipeline)", "deals with an accepted quote", "deals with no accepted quote", "ready at close", "ready at close, percent of the window deals", "in the fix queue at close", "fix-queue rows",
                "deal amount against quote total: differs by more than 1 EUR", "deal amount against quote total: differs by more than 10 percent",
                "deal amount against quote annual recurring: differs by more than 1 EUR",
                "longest window in which a key must stay valid in finance (days from first attempt to last possible attempt)", "chaos runs", "chaos runs with invariants held", "retry waits between attempts, minutes, from config", "retry wait cap, minutes, from config",
                "chaos duplicate deliveries that made an extra invoice, finance ignores keys", "chaos duplicates reported by reconciliation, finance ignores keys", "shortest billed period, net EUR", "invoices in finance at the end of the default run", "of which dated in the future (scheduled)", "most invoices created in finance for one deal",
                "worked stub: days in the first invoice", "worked stub: net EUR of the first invoice",
                "gate: caught", "gate: missed", "gate: false alarms", "reconciliation: injected errors", "reconciliation: caught", "reconciliation: false alarms"):
        assert str(s[key]) in readme, key
    for key in ("ready: invoiced in the tick of the close (zero by construction), one seed", "ready: delayed by a fault, one seed", "ready: not issued by the end (finance rejection), one seed", "ready: deal runs delayed by a fault, pooled seeds",
                "ready: deal runs, pooled seeds", "waited: pipeline median days (one seed)", "waited: pipeline p90 days (one seed)", "all with a quote: assumed baseline median days",
                "all with a quote: assumed baseline p90 days",
                "outage: monitor first alert, hours after the outage started", "outage: reconciliation first finding, hours after the outage started",
                "outage: first affected invoice ready, hours after the outage started",
                "outage: monitor first alert, hours after first affected invoice ready", "outage: reconciliation first finding, hours after first affected invoice ready",
                "worker stopped: monitor first alert, hours after first affected invoice ready", "worker stopped: reconciliation first finding, hours after first affected invoice ready"):
        assert str(s[key]) in readme, key


PAGE_HEADINGS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]


def page_and_detail():
    """The page and the full write-up in notes/DETAIL.md."""
    return (HERE / "README.md").read_text(encoding="utf-8") + "\n" + (HERE / "notes/DETAIL.md").read_text(encoding="utf-8")


def test_page_has_at_most_900_words_and_the_headings_in_order():
    page = (HERE / "README.md").read_text(encoding="utf-8")
    assert re.findall(r"^## (.+)$", page, re.M) == PAGE_HEADINGS
    assert len(page.split()) <= 900, len(page.split())
    sec = lambda name: page.split(f"## {name}\n")[1].split("\n## ")[0]
    assert len(sec("What this does for a revenue team").split()) <= 90
    assert len([l for l in sec("What it found").splitlines() if l.startswith("- ")]) <= 6
    assert len([l for l in sec("Limits").splitlines() if l.startswith("- ")]) <= 6
    limits = sec("Limits").lower()
    assert "synthetic" in limits and "stand-in" in limits and "not tax advice" in limits and "injected by the same build that detects them" in limits
    assert "ENGINEERING.md" in sec("More") and "notes/DETAIL.md" in sec("More")
    assert "Built with an AI coding assistant" not in page


def test_detail_file_holds_what_was_cut():
    detail = (HERE / "notes/DETAIL.md").read_text(encoding="utf-8")
    assert detail.startswith("The full write-up behind the build's page: method, worked examples and every result.\n")
    heads = re.findall(r"^## (.+)$", detail, re.M)
    assert heads == ["What this does for a revenue team", "Limits", "What it found", "How the parts work", "What breaks, and how it was found", "What was cut",
                     "What a real hand-off has that this does not", "Decisions a team would need to make", "Run it"]
    assert "reports/RUNBOOK.md" in detail and "[glossary](../../../docs/GLOSSARY.md)" in detail
    assert (HERE / "reports/charts/detection_outage.png").exists() and "](../reports/charts/detection_outage.png)" in detail


def test_readme_has_the_required_parts():
    readme = page_and_detail()
    for h in ("## What breaks, and how it was found", "## What was cut", "## Decisions a team would need to make"):
        assert h in readme
    assert "honoring the keys" in readme.split("## What it found")[1].split("## How the parts work")[0]
    assert "same-day alert" not in readme and "cannot make a second invoice" not in readme
    assert "notes/FINDINGS.md" in readme and "(ENGINEERING.md" in readme


def test_no_first_person_in_the_documents():
    for name in ("README.md", "notes/DETAIL.md", "notes/ENGINEERING.md", "DESIGN.md", "notes/VALIDATION.md", "notes/CHANGELOG.md"):
        text = (HERE / name).read_text(encoding="utf-8")
        assert not re.search(r"\b(I|I'm|I've|my|me|we|our|us)\b", re.sub(r"`[^`]*`", "", text)), name


def test_readme_has_the_hand_off_section_and_the_ci_note():
    readme = page_and_detail()
    assert "## What a real hand-off has that this does not" in readme
    assert "has a job for this folder" in readme and "not in the repo's CI file yet" not in readme
    summary = (HERE / "reports" / "SUMMARY.md").read_text(encoding="utf-8")
    assert "not accuracy figures" in summary


def test_the_in_short_section_exists_and_is_at_most_ten_lines():
    import re as _re
    _readme = (HERE / "README.md").read_text(encoding="utf-8")
    m = _re.search(r"^## In short\n(.*?)(?=^## )", _readme, _re.S | _re.M)
    assert m, "the README needs an 'In short' section"
    lines = [l for l in m.group(1).splitlines() if l.strip()]
    assert 3 <= len(lines) <= 10 and all(l.startswith("- ") for l in lines)
    low = m.group(1).lower()
    assert "rule:" in low and "boundary:" in low and "decision" in low and "result on the synthetic data" in low
    assert _readme.index("## What this does for a revenue team") < _readme.index("## In short") < _readme.index("## The workflow on one page")
    assert [l.split(":")[0] for l in lines] == ["- Rule", "- Boundary", "- Decision for a team", "- Result on the synthetic data"]
