"""The written pages and the files the run wrote must agree. Style rules from the repo conventions are checked here too."""
import csv
import re
from decimal import Decimal

import yaml
from commcalc.common import BUILD

PAGE = (BUILD / "README.md").read_text(encoding="utf-8")
DETAIL = (BUILD / "notes" / "DETAIL.md").read_text(encoding="utf-8")
README = PAGE + "\n" + DETAIL  # the page and the notes file that holds what used to be on it
HEADINGS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack",
            "Run it", "More"]
DETAIL_HEADINGS = ["What this does for a revenue team", "See it run", "Results on the test data", "How the parts work", "Run it",
                   "When it stops working", "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]


def summary():
    return {r["metric"]: r["value"] for r in csv.DictReader(open(BUILD / "reports" / "summary.csv"))}


def section(name):
    m = re.search(rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", README, flags=re.S | re.M)
    return m.group(1)


def fmt(v, places=2):
    return f"{Decimal(v):,.{places}f}"


def all_text_files():
    out = []
    for p in BUILD.rglob("*"):
        if p.is_file() and p.suffix in (".md", ".csv", ".yaml", ".py", ".json", ".txt") and "__pycache__" not in p.parts:
            out.append(p)
    return out


def test_readme_has_the_headings_in_order_and_the_right_length():
    found = re.findall(r"^## (.*)$", PAGE, flags=re.M)
    assert found == HEADINGS
    assert PAGE.startswith("# ")
    assert len(PAGE.split()) <= 900, len(PAGE.split())
    assert re.findall(r"^## (.*)$", DETAIL, flags=re.M) == DETAIL_HEADINGS
    assert DETAIL.startswith("Detail that used to be on the build's page. Nothing here is new.\n")
    assert "separate review" in section("What broke while building it")


def test_in_short_has_four_bullets():
    sec = re.search(r"^## In short\n(.*?)(?=^## )", PAGE, flags=re.S | re.M).group(1)
    assert [l.split(":")[0] for l in sec.splitlines() if l.startswith("- ")] == ["- Rule", "- Boundary", "- Decision for a team", "- Result on the synthetic data"]
    assert "8.95%" in sec and "576" in sec


def test_page_numbers_come_from_the_files():
    s = summary()
    found = re.search(r"^## What it found\n(.*?)(?=^## )", PAGE, flags=re.S | re.M).group(1)
    assert len([l for l in found.splitlines() if l.startswith("- ")]) <= 6
    for e in (fmt(s["commission_total_eur"]), s["cost_pct_of_bookings"], s["team_attainment_pct"], fmt(s["clawback_eur"]),
              fmt(s["dispute_eur"]), fmt(s["accrual_at_as_of_eur"]), fmt(s["held_for_review_eur"]), fmt(s["adjustment_net_eur"])):
        assert e.lstrip("-") in found, e


def test_what_it_does_is_short():
    words = re.findall(r"\b\w+\b", re.search(r"^## What this does for a revenue team\n(.*?)(?=^## )", PAGE, flags=re.S | re.M).group(1))
    assert len(words) <= 90


def test_workflow_diagram_has_8_to_16_nodes():
    block = re.search(r"```mermaid\n(.*?)```", PAGE, flags=re.S).group(1)
    nodes = set(re.findall(r"^\s*(\w+)\[", block, flags=re.M)) | set(re.findall(r"-->\s*(?:\|[^|]*\|\s*)?(\w+)\[", block))
    assert 8 <= len(nodes) <= 16, nodes


def test_worked_example_lines_are_real_lines_from_the_output_files():
    block_text = section("See it run")
    blocks = re.findall(r"```\n(.*?)```", block_text, flags=re.S)
    assert len(blocks) >= 3
    corpus = ""
    for p in list((BUILD / "out").rglob("*.md")) + list((BUILD / "out").rglob("*.csv")) + list((BUILD / "out").rglob("*.json")):
        corpus += p.read_text(encoding="utf-8") + "\n"
    lines = [l.strip() for b in blocks for l in b.splitlines() if l.strip()]
    assert len(lines) >= 5
    for l in lines:
        assert l in corpus, l


def test_results_numbers_come_from_the_files_the_run_wrote():
    s = summary()
    res = section("Results on the test data")
    expected = [s["paid_deals"], s["pre_window_deals_used_for_attainment"], s["earn_lines"], s["statements"], fmt(s["commission_total_eur"]),
                s["cost_pct_of_bookings"], fmt(s["bookings_eur"], 0), s["team_attainment_pct"], s["lines"], s["adjustment_lines"], fmt(s["adjustment_net_eur"]),
                s["clawback_lines"], fmt(s["clawback_eur"]), fmt(s["dispute_eur"]), fmt(s["accrual_at_as_of_eur"]), fmt(s["held_for_review_eur"]),
                s["quarantined_rows"], s["warnings"], s["lowest_cost_pct"].rstrip("0")[:3], s["highest_cost_pct"][:3]]
    for e in expected:
        assert str(e) in res, e
    assert s["reconciliation_months_agreeing"] == s["months"] == "12"
    assert "all 12 months" in res
    assert s["closed_months"] == "11" and "Eleven of the twelve" in res
    assert "-2,023.26" in res and s["clawback_eur"] == "-2023.26"


def test_every_large_number_in_the_results_appears_in_a_written_file():
    res = section("Results on the test data")
    corpus = ""
    for p in list((BUILD / "reports").glob("*")) + list((BUILD / "out").glob("*.csv")) + [BUILD / "notes/VALIDATION.md"]:
        if p.suffix in (".csv", ".md"):
            corpus += p.read_text(encoding="utf-8")
    for tok in re.findall(r"-?\d[\d,]*\.\d+|\d{1,3}(?:,\d{3})+", res):
        plain = tok.replace(",", "")
        assert plain in corpus or plain.lstrip("-") in corpus, tok


def test_validation_numbers_match_the_readme():
    text = (BUILD / "notes/VALIDATION.md").read_text()
    m = re.search(r"Lines that agree to the cent: (\d+)", text)
    assert f"all {m.group(1)} compared lines" in PAGE
    assert "Lines that differ: 0." in text


def test_step_to_cut_matches_the_component_table():
    rows = list(csv.DictReader(open(BUILD / "reports" / "component_value.csv")))
    low = rows[0]
    sec = section("The step to cut")
    assert low["component"] == "clawback" and "clawback" in sec.lower()
    assert "No step is recommended for cutting" in sec and "deterrent" in sec and "not a reason to cut the clawback" in sec
    assert fmt(low["euros_moved"]) in sec and fmt(low["euros_per_parameter"]) in sec
    assert f"{low['rules']} plan parameters" in sec
    vals = [Decimal(r["euros_per_parameter"]) for r in rows]
    assert vals == sorted(vals)
    claw = [r for r in csv.DictReader(open(BUILD / "out" / "statement_lines.csv")) if r["kind"] == "clawback"]
    assert len(claw) == 6 and "6 lines" in sec


def test_charts_exist_and_are_embedded():
    for name in ("attainment_and_payout", "cost_curve", "payout_by_component"):
        assert (BUILD / "reports" / "charts" / f"{name}.png").stat().st_size > 5000
    for name in ("attainment_and_payout", "cost_curve"):
        assert f"reports/charts/{name}.png" in README  # page and notes together
    assert "charts/payout_by_component.png" in (BUILD / "reports" / "PLAN_COST.md").read_text()


def test_build_yaml_follows_the_schema_and_its_numbers_are_in_a_written_file():
    b = yaml.safe_load((BUILD / "build.yaml").read_text())
    assert set(b) == {"name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test"}
    assert b["name"] == "commission-calculator" and b["group"] == "workflows" and b["theme"] == "Planning and pay"
    assert 2 <= len(b["title"].split()) <= 5 and len(b["summary"].split()) <= 30 and b["title"][0].isupper()
    assert b["run"] == "python workflows/commission-calculator/run.py" and b["test"] == "python -m pytest workflows/commission-calculator -q"
    corpus = (BUILD / "reports" / "summary.csv").read_text() + (BUILD / "notes/VALIDATION.md").read_text()
    for tok in re.findall(r"\d[\d,]*\.?\d*", b["headline_result"]):
        assert tok.replace(",", "") in corpus, tok


def test_changelog_lines_are_dated():
    lines = [l for l in (BUILD / "notes/CHANGELOG.md").read_text().splitlines() if l.startswith("- ")]
    assert lines and all(re.match(r"- 2026-12-(11|14): ", l) for l in lines)


def test_writing_rules_hold_in_every_written_file():
    forbidden_dash = re.compile("[\u2013\u2014]")
    first_person = re.compile(r"\b(I|my|me|we|our|ours|us|I'm|I've)\b", re.I)
    banned = re.compile(r"\b(seamless|robust|leverage|comprehensive|ensures|ensure)\b", re.I)
    for p in all_text_files():
        if p.name == "test_docs.py":
            continue
        t = p.read_text(encoding="utf-8")
        assert not forbidden_dash.search(t), p
        if p.suffix == ".md":
            prose = re.sub(r"```.*?```", "", t, flags=re.S)
            assert not first_person.search(prose), (p, first_person.search(prose).group(0))
            assert not banned.search(prose), (p, banned.search(prose).group(0))


def test_generated_text_has_no_first_person():
    """Statements, the line file, dispute reasons and resolution notes are text a rep reads."""
    first_person = re.compile(r"\b(I|my|me|we|our|ours|us|I'm|I've)\b")
    for p in all_text_files():
        if p.suffix in (".csv", ".md") and ("statements" in p.parts or p.parent.name in ("out", "inputs", "ledger", "reports")):
            assert not first_person.search(p.read_text(encoding="utf-8")), (p, first_person.search(p.read_text(encoding="utf-8")).group(0))


def test_readme_runbook_rows_each_have_a_test_behind_them():
    sec = section("When it stops working")
    rows = [l for l in sec.splitlines() if l.startswith("| ") and not l.startswith("| Feed") and not l.startswith("|---")]
    assert len(rows) == 7
    chaos = (BUILD / "tests" / "test_chaos.py").read_text() + (BUILD / "tests" / "test_ledger.py").read_text() + (BUILD / "tests" / "test_finance.py").read_text()
    for needle in ("missing_shared_file", "optional_files", "malformed_deal_rows", "malformed_change_rows", "edited_stops_the_run", "reports_the_closed_one", "reconciliation_catches"):
        assert needle in chaos, needle


def test_limits_on_the_page_are_short_and_honest():
    lim = re.search(r"^## Limits\n(.*?)(?=^## )", PAGE, flags=re.S | re.M).group(1)
    assert len([l for l in lim.splitlines() if l.startswith("- ")]) <= 6
    assert "synthetic" in lim and "invented" in lim and "real-world" in lim
