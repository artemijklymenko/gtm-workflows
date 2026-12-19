"""The README, build.yaml and DESIGN.md against the files the run wrote."""
import filecmp
import json
import re
from pathlib import Path

import yaml

BUILD = Path(__file__).resolve().parent.parent
PAGE = (BUILD / "README.md").read_text(encoding="utf-8")
DETAIL = (BUILD / "notes" / "DETAIL.md").read_text(encoding="utf-8")
README = PAGE + "\n" + DETAIL  # the page and the notes file that holds what used to be on it
SECTIONS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack",
            "Run it", "More"]
DETAIL_SECTIONS = ["What this does for a revenue team", "See it run", "Results on the test data", "How the parts work",
                   "Run it", "When it stops working", "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]


def section(name):
    m = re.search(rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", README, re.M | re.S)
    return m.group(1)


def corpus():
    parts = []
    for d in ("out", "reports"):
        for p in sorted((BUILD / d).glob("*")):
            if p.is_file() and p.suffix in (".md", ".csv", ".json"):
                parts.append(p.read_text(encoding="utf-8"))
    return "\n".join(parts)


def test_headings_are_in_the_required_order():
    heads = re.findall(r"^## (.+)$", PAGE, re.M)
    assert heads == SECTIONS
    assert PAGE.startswith("# ")
    assert re.findall(r"^## (.+)$", DETAIL, re.M) == DETAIL_SECTIONS
    assert DETAIL.startswith("Detail that used to be on the build's page. Nothing here is new.\n")


def test_page_is_at_most_900_words():
    assert len(PAGE.split()) <= 900


def test_in_short_has_the_four_bullets():
    sec = re.search(r"^## In short\n(.*?)(?=^## )", PAGE, re.M | re.S).group(1)
    assert [l.split(":")[0] for l in sec.splitlines() if l.startswith("- ")] == ["- Rule", "- Boundary", "- Decision for a team", "- Result on the synthetic data"]
    assert "21 account pairs" in sec and "48%" in sec and "31 merges" in sec


def test_what_this_does_is_at_most_90_words():
    assert len(re.search(r"^## What this does for a revenue team\n(.*?)(?=^## )", PAGE, re.M | re.S).group(1).split()) <= 90


def test_what_it_found_has_at_most_six_bullets():
    sec = re.search(r"^## What it found\n(.*?)(?=^## )", PAGE, re.M | re.S).group(1)
    assert len(re.findall(r"^- ", sec, re.M)) <= 6


def test_mermaid_has_8_to_16_nodes():
    m = re.search(r"```mermaid\n(.*?)```", PAGE, re.S).group(1)
    nodes = set(re.findall(r"\b([A-Z])\[", m))
    assert 8 <= len(nodes) <= 16


def test_results_has_4_to_7_bullets_and_a_chart():
    res = section("Results on the test data")
    assert 4 <= len(re.findall(r"^- ", res, re.M)) <= 7
    for img in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", res):
        assert (BUILD / "notes" / img).resolve().exists()  # images in the detail file are relative to notes/
    assert "synthetic" in res


def test_limits_has_at_most_six_bullets_and_the_required_statements():
    lim = section("Limits")
    assert len(re.findall(r"^- ", lim, re.M)) <= 6
    assert "synthetic" in lim and "invented" in lim and "real-world" in lim


def test_review_section_is_filled_in_with_three_to_six_bullets():
    sec = section("What broke while building it")
    assert "Filled in after" not in sec
    assert 3 <= len(re.findall(r"^- ", sec, re.M)) <= 6


def test_style_rules():
    for f in ("README.md", "notes/DETAIL.md", "DESIGN.md", "notes/CHANGELOG.md"):
        t = (BUILD / f).read_text(encoding="utf-8")
        assert "—" not in t and "–" not in t, f
        assert not re.search(r"\b(I|my|we|our|us|me)\b", re.sub(r"```.*?```", "", t, flags=re.S), re.I), f
        for w in ("seamless", "robust", "leverage", "comprehensive", "ensures", "synergy"):
            assert w not in t.lower(), (f, w)
    assert ";" not in re.sub(r"```.*?```|\|.*\|", "", README, flags=re.S)


def test_pasted_lines_exist_in_the_output_files():
    block = section("See it run")
    files = {"in": "\n".join((BUILD / "inputs" / f).read_text() for f in ("crm_accounts.csv", "crm_deals.csv")), "out": corpus()}
    lines = []
    for code in re.findall(r"```\n(.*?)```", block, re.S):
        lines += [ln for ln in code.splitlines() if ln.strip()]
    assert len(lines) >= 8
    digests = "\n".join(p.read_text() for p in sorted((BUILD / "out" / "digests" / "2026-10-17").glob("R17.md")))
    for ln in lines:
        ln = re.sub(r"^(dup_scores|digest R17):\s+", "", ln)
        ln = re.sub(r"^\d+\. ", "", ln) if "[high]" in ln else ln
        assert ln in files["in"] or ln in files["out"] or ln in digests, ln


def test_results_numbers_match_the_summary():
    s = json.loads((BUILD / "reports" / "summary.json").read_text())
    res = section("Results on the test data")
    expect = [f"{s['score']['A']['last']:.2f}", f"{s['score']['B']['last']:.2f}", f"{s['score']['C']['last']:.2f}",
              f"{s['score']['A']['first']:.2f}", f"{s['score']['B']['first']:.2f}",
              str(s["findings_total"]), str(s["findings_first_day"]), str(s["findings_opened_after_day1"]),
              str(s["closed_by"]["auto-fix"]), str(s["closed_by"]["owner"]), str(s["closed_by"]["merge"]), str(s["findings_open_last"]),
              str(s["account_dup"]["likely"]["flagged"]), str(s["account_dup"]["possible"]["flagged"]), str(s["account_dup"]["possible"]["tp"]),
              str(s["lookalike_name_only_flagged"]), str(s["lookalike_name_only_false"]), str(s["merges_applied"]),
              f"{round(100 * s['account_dup']['likely']['recall'])}%", f"{round(100 * s['account_dup']['possible']['recall'])}%"]
    for e in expect:
        assert e in res, e
    assert s["merges_blocked"] == 0 and "none failed" in res


def test_validation_claims_in_the_readme_match_validation_md():
    v = (BUILD / "reports" / "VALIDATION.md").read_text()
    assert "Field-rule problems planted: 516. Found: 516. Missed: 0." in v and "All 516 planted field problems were found" in README
    rows = {r.split("|")[1].strip(): [c.strip() for c in r.split("|")[2:-1]] for r in v.splitlines() if r.startswith("| all five") or r.startswith("| without city")}
    full, nocity = rows["all five signals"], rows["without city"]
    cut = section("The step to cut")
    assert f"{nocity[2]} true and {nocity[3]} false" in cut and f"{full[2]} true and {full[3]} false" in cut
    assert "Two likely pairs fall to possible" in cut and int(full[0]) - int(nocity[0]) == 2


def test_open_findings_without_owner_action_matches_the_report():
    dq = (BUILD / "reports" / "DATA_QUALITY.md").read_text()
    m = re.search(r"\| no owner action in the inputs \| (\d+) \|", dq)
    assert f"{m.group(1)} open findings on day 45 have no scripted owner action" in README


def test_build_yaml_matches_the_schema_and_its_numbers_appear_in_the_files():
    y = yaml.safe_load((BUILD / "build.yaml").read_text())
    assert set(y) == {"name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test"}
    assert y["name"] == "crm-data-quality-monitor" and y["group"] == "workflows" and y["theme"] == "Systems and governance"
    assert 2 <= len(y["title"].split()) <= 5 and len(y["summary"].split()) <= 30
    text = corpus()
    for n in re.findall(r"\d+(?:\.\d+)?", y["headline_result"]):
        assert n in text, n
    for name in ("run", "test"):
        assert "workflows/crm-data-quality-monitor" in y[name]


def test_design_page_has_the_required_parts():
    d = (BUILD / "DESIGN.md").read_text()
    for h in ("The problem in five lines", "The workflow on one page", "Inputs and outputs", "The rules and their defaults",
              "What \"working\" means", "When inputs are bad", "Left out, and why"):
        assert h.lower() in d.lower(), h
    assert "```mermaid" in d and len(re.findall(r"^\d+\. ", d.split("## 7.")[1].split("## 8.")[0], re.M)) >= 15


def test_rules_in_the_readme_count_matches_the_catalogue():
    n = len(yaml.safe_load((BUILD / "rules.yaml").read_text())["rules"])
    assert f"{n} rules" in README and f"{n} rules" in (BUILD / "build.yaml").read_text()


def test_committed_files_equal_a_fresh_run(built):
    """Determinism: a fresh run in a temporary folder reproduces every committed text file byte for byte."""
    D = built["dirs"]
    checked = 0
    for d in ("inputs", "answer", "out", "reports"):
        for p in sorted((BUILD / d).rglob("*")):
            if p.is_file() and p.suffix != ".png" and p.name != "mappings.yaml":
                other = D[d] / p.relative_to(BUILD / d)
                assert other.exists(), p
                assert filecmp.cmp(p, other, shallow=False), p
                checked += 1
    assert checked > 100


def test_contact_and_name_signal_claims_match_the_files():
    s = json.loads((BUILD / "reports" / "summary.json").read_text())
    res, cut = section("Results on the test data"), section("The step to cut")
    c = s["contact_dup"]
    assert f"{c['likely']['tp']} of 42 at the likely line, {c['possible']['tp']} of 42 at the possible line" in res
    v = (BUILD / "reports" / "VALIDATION.md").read_text()
    assert "| two_emails | 21 | 0 | 7 | 14 |" in v and "14 of 21 same-person-two-emails" in res
    row = next(r for r in v.splitlines() if r.startswith("| without name"))
    cells = [x.strip() for x in row.split("|")[2:-1]]
    assert f"({cells[2]} true, {cells[3]} false)" in cut
