"""Repository hygiene for this build: README shape and numbers, style rules, names, size, Python version."""
import ast
import io
import json
import re
import tokenize

import yaml
from conftest import HERE

README = (HERE / "README.md").read_text()
DETAIL = (HERE / "notes/DETAIL.md").read_text()
BOTH = README + "\n" + DETAIL   # the short page and the full write-up
PAGE_HEADS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".txt", ".csv", ".json", ".jsonl"}
WORDS = ["seam" + "less", "ro" + "bust", "lever" + "age", "compre" + "hensive", "en" + "sures"]
FIRST = re.compile(r"\b(" + "|".join(["I", "m" + "y", "w" + "e", "o" + "ur", "u" + "s", "m" + "e"]) + r")\b", re.IGNORECASE)


def files():
    for p in sorted(HERE.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix in TEXT_SUFFIXES | {""} and p.suffix != ".png":
            yield p, p.relative_to(HERE).as_posix()


def test_page_has_at_most_900_words_and_the_nine_headings_in_order():
    assert len(README.split()) <= 900
    assert README.startswith("# ")
    assert re.findall(r"^## (.+)$", re.sub(r"```.*?```", "", README, flags=re.S), re.M) == PAGE_HEADS
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")
    short = re.search(r"## In short\n(.*?)\n## ", README, re.S).group(1)
    assert re.findall(r"^- ([^:]+):", short, re.M) == ["Rule", "Boundary", "Decision for a team", "Result on the synthetic data"]
    assert "No live model run" in short and "rules baseline" in short


def test_detail_section_order():
    heads = re.findall(r"^## (.+)$", re.sub(r"```.*?```", "", DETAIL, flags=re.S), re.M)
    assert heads == ["What this does for a revenue team", "The workflow on one page", "See it run", "Results on the test data", "Where the model is used, and where it is not", "Run it",
                     "When it stops working", "The step to cut", "Limits", "Decisions a team would need to make",
                     "What broke while building it"]
    tail = DETAIL.split("## What broke while building it")[1]
    assert "Filled in after" not in tail and 3 <= len(re.findall(r"^- ", tail, re.M)) <= 6


def test_what_this_does_is_short_and_the_limits_are_at_most_six():
    body = re.search(r"## What this does for a revenue team\n(.*?)## In short", README, re.S).group(1)
    assert len(body.split()) <= 90
    limits = re.search(r"## Limits\n(.*?)\n## ", README, re.S).group(1)
    assert len(re.findall(r"^- ", limits, re.M)) <= 6


def test_the_flowchart_has_8_to_16_nodes():
    chart = re.search(r"```mermaid\n(.*?)```", README, re.S).group(1)
    assert chart == re.search(r"```mermaid\n(.*?)```", DETAIL, re.S).group(1)
    nodes = set(re.findall(r"\b([A-Z])(?:\[|\{)", chart))
    assert 8 <= len(nodes) <= 16


def test_readme_numbers_match_the_summary():
    s = json.loads((HERE / "reports" / "summary.json").read_text())
    d, e, a = s["diff"], s["eval"], s["allow_list"]
    for text in (f"{d['later_skipped_pct']}%", f"{d['later_skipped']:,} of {d['later_passages']:,}", f"{d['model_calls']} calls",
                 f"{d['audited']:,} audited", f"{round(e['passed'])} of {e['total']} eval cases",
                 f"kept {a['kept_out']} items", f"{a['later_months']} in later months", f"{a['reviewer_decisions']} reviewer decisions",
                 f"{s['onboarding_ready']} ready"):
        assert text in BOTH, text
    assert f"{e['pass_rate'] * 100:.1f}%" in BOTH
    pr, hard = e["per_rule"], {c["name"]: c for c in e["checks"]}
    assert f"C02 recall {pr['C02']['recall']:.3f}" in BOTH and f"C06 recall {pr['C06']['recall']:.3f}" in BOTH
    assert f"recall on high-severity violations was {hard['tag:high_severity_violation']['actual']:.3f}" in BOTH.lower().replace("Recall on", "recall on")
    cs = s["cue_screen_on_evals"]
    assert f"{cs['missed']} of {cs['violations']} violation passages" in BOTH
    found = re.search(r"## What it found\n(.*?)\n## ", README, re.S).group(1)
    assert 1 <= len(re.findall(r"^- ", found, re.M)) <= 6
    for text in (f"{d['later_skipped_pct']}%", f"{d['later_skipped']:,} of {d['later_passages']:,}", f"{d['model_calls']} calls", f"{round(e['passed'])} of {e['total']} eval cases",
                 f"{e['pass_rate'] * 100:.1f}%", f"C02 recall {pr['C02']['recall']:.3f}", f"{cs['missed']} of {cs['violations']} violation passages", f"kept {a['kept_out']} items",
                 f"{a['reviewer_decisions']} reviewer decisions", f"{s['onboarding_ready']} ready"):
        assert text in found, text
    c8 = s["rule_findings"]["C08"]
    assert f"{c8} of {sum(s['rule_findings'].values())} distinct findings" in BOTH


def test_pasted_example_lines_exist_in_the_run_files():
    for block in re.findall(r"```\n(F-[^\n]+(?:\nF-[^\n]+)*)\n```", DETAIL):
        for line in block.splitlines():
            head = line.split(",...")[0]
            month = head.split(",")[1]
            assert head in (HERE / "out" / "findings" / f"{month}.csv").read_text(), head
    notice = (HERE / "out" / "notices" / "2026-07" / "P-044.md").read_text()
    for line in re.search(r"## 1\. No guaranteed.*?```", DETAIL, re.S).group(0).splitlines()[1:-1]:
        if line.strip():
            assert line in notice, line


def test_build_yaml_headline_numbers_appear_in_the_run_files():
    b = yaml.safe_load((HERE / "build.yaml").read_text())
    assert b["group"] == "agents" and b["theme"] == "Customers and partners" and b["ai_step"] is True
    for key in ("name", "title", "question", "summary", "headline_result", "teams", "systems", "run", "test"):
        assert b[key]
    run_text = (HERE / "reports" / "TREND.md").read_text() + (HERE / "reports" / "EVALS.md").read_text()
    for n in re.findall(r"\d+(?:\.\d+)?", b["headline_result"]):
        assert n in run_text, n


def test_no_dashes_banned_words_or_first_person_in_any_file():
    bad = []
    for p, rel in files():
        text = p.read_text(encoding="utf-8", errors="ignore")
        if chr(0x2014) in text or chr(0x2013) in text:
            bad.append(f"{rel}: dash")
        low = text.lower()
        bad += [f"{rel}: {w}" for w in WORDS if w in low]
        if p.suffix == ".py":     # variable names such as i are code, so only comments and string literals are prose
            toks = tokenize.generate_tokens(io.StringIO(text).readline)
            text = "\n".join(t.string for t in toks if t.type in (tokenize.STRING, tokenize.COMMENT)) if not rel.startswith("tests/") else ""
        m = FIRST.search(text)
        if m:
            bad.append(f"{rel}: first person {m.group(0)!r} near {text[max(0, m.start() - 30):m.end() + 30]!r}")
    assert not bad, bad[:10]


def test_requirements_files():
    base = (HERE / "requirements.txt").read_text().split()
    assert {"pyyaml", "pytest", "matplotlib"} <= {x.split(">")[0].split("=")[0] for x in base}
    assert "-r requirements.txt" in (HERE / "requirements-live.txt").read_text().splitlines()


def test_changelog_lines_are_dated_and_python_parses_as_312():
    lines = [x for x in (HERE / "notes/CHANGELOG.md").read_text().splitlines() if x.startswith("- ")]
    assert len(lines) >= 5 and all(x.startswith("- 2026-12-11: ") for x in lines)
    for p, rel in files():
        if p.suffix == ".py":
            ast.parse(p.read_text(), feature_version=(3, 12))


def test_build_folder_is_under_6_mb():
    total = sum(p.stat().st_size for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    assert total < 6 * 1024 * 1024
