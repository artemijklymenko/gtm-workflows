"""Checks that the written pages agree with the files the run wrote, and the house rules on wording."""
import ast
import csv
import io
import json
import re
import tokenize

import yaml
from conftest import FIRST_PERSON
from knowassist.config import BUILD

from agentkit.manifest import load_manifest

README = (BUILD / "README.md").read_text()
DETAIL = (BUILD / "notes/DETAIL.md").read_text()
BOTH = README + "\n" + DETAIL   # the short page and the full write-up


def section(name, text=None):
    return (DETAIL if text == "detail" else README).split(f"## {name}\n", 1)[1].split("\n## ")[0]

HEAD = json.loads((BUILD / "reports" / "headline.json").read_text())
BANNED_WORDS = tuple(w[::-1] for w in ("sselmaes", "tsubor", "egarevel", "evisneherpmoc", "serusne"))
DASHES = (chr(0x2014), chr(0x2013))
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".csv", ".json", ".jsonl", ".txt"}
SDK = "anthropic"
MODEL_NAME_FILES = {"live/live_config.yaml", "requirements-live.txt"}
PAGE_SECTIONS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
SECTIONS = ["What this does for a revenue team", "The workflow on one page", "See it run", "Results on the test data",
            "Where the model is used, and where it is not", "How the parts work", "Run it", "When it stops working",
            "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]


def text_files():
    for p in sorted(BUILD.rglob("*")):
        if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts:
            yield p, p.read_text(encoding="utf-8")


def rel(p):
    return str(p.relative_to(BUILD))


def test_page_has_at_most_900_words_and_the_nine_headings_in_order():
    assert len(README.split()) <= 900
    assert re.findall(r"^## (.+)$", README, re.M) == PAGE_SECTIONS
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")
    short = section("In short")
    assert re.findall(r"^- ([^:]+):", short, re.M) == ["Rule", "Boundary", "Decision for a team", "Result on the synthetic data"]
    assert "No live model run" in short and "rules baseline" in short


def test_readme_shape_and_section_order():
    assert re.findall(r"^## (.+)$", DETAIL, re.M) == SECTIONS
    broke = section("What broke while building it", "detail")
    assert 3 <= len(re.findall(r"^- ", broke, re.M)) <= 6 and "Filled in after" not in broke and "separate review" in broke
    assert len(section("What this does for a revenue team").split()) <= 90
    limits = section("Limits")
    assert len(re.findall(r"^- ", limits, re.M)) <= 6 and "synthetic" in limits and "invented" in limits and "real-world" in limits
    assert "no live model run has been recorded" in limits.lower() and "baseline scores are not model scores" in limits.lower()
    assert README.split("```mermaid")[1].split("```")[0] == DETAIL.split("```mermaid")[1].split("```")[0]
    nodes = set(re.findall(r"\b([A-Z])[\[\{]", README.split("```mermaid")[1].split("```")[0]))
    assert 8 <= len(nodes) <= 16


def test_readme_says_the_live_run_is_wired_and_not_run_and_embeds_the_charts():
    assert "wired in `live/` and has not been run" in BOTH and "wired in `live/` and has not been run" in section("Limits")
    for chart in re.findall(r"!\[[^\]]+\]\(\.\./(reports/charts/[^)]+)\)", DETAIL):
        assert (BUILD / chart).is_file()
    assert len(re.findall(r"!\[[^\]]+\]\(\.\./reports/charts/", DETAIL)) == 3


def test_readme_numbers_match_the_files_the_run_wrote():
    a, n = HEAD["answer_passed"], HEAD["note_passed"]
    results = section("Results on the test data", "detail")
    expect = [f"{a} of {HEAD['answer_n']} answer cases", f"{n} of {HEAD['note_n']} note cases", f"{a + n} of {HEAD['answer_n'] + HEAD['note_n']} in all",
              f"{HEAD['answerable']} of {HEAD['answerable']} answerable", f"{round(100 * HEAD['retrieval_hit_at_1'])} percent at rank 1",
              f"Sentences citing a passage outside the case's labelled support: {HEAD['unsupported_sentences']}",
              f"answered {HEAD['questions']['answered']} and declined {HEAD['questions']['not_in_documents']}",
              f"{HEAD['questions']['gap_questions']} of them filed as {HEAD['gap_groups']} documentation gaps"]
    for e in expect:
        assert e in results, e
    tag = HEAD["by_tag"]
    for text, key in (("simple lookups (", "simple"), ("several passages ", "multi"), ("apparent conflicts ", "conflict"), ("must decline ", "decline")):
        assert f"{text}{tag[key][0]} of {tag[key][1]}" in results or f"{text}{tag[key][0]} of {tag[key][1]})" in results, key
    ab = {r[0]: r[1] for r in HEAD["ablation"]}
    assert f"pass {ab['no handling at all (old text is also extracted)']} of 12, with it {ab['full handling']} of 12" in results
    cut = section("The step to cut", "detail")
    assert f"{HEAD['corruption_total']} corrupted" in cut and HEAD["unique_catches"]["citation_format"] == 0 and "caught 0 faults" in cut
    assert f"from {ab['no handling at all (old text is also extracted)']} of 12 to {ab['full handling']} of 12" in cut


def test_every_pasted_line_in_see_it_run_is_found_in_a_written_file():
    corpus = "\n".join(t for p, t in text_files() if rel(p).split("/")[0] in ("out", "reports", "inputs"))
    body = section("See it run", "detail")
    blocks = re.findall(r"```text\n(.*?)```", body, re.S)
    assert len(blocks) == 4
    lines = [ln.strip() for b in blocks for ln in b.splitlines() if ln.strip()]
    assert len(lines) >= 10
    for ln in lines:
        assert ln in corpus or ln.rstrip(",") in corpus, ln
    csv_line = next(ln for ln in lines if ln.startswith("Q0004,"))
    assert csv_line.rstrip(",") in (BUILD / "out" / "answers.csv").read_text()


def test_the_worked_example_rows_say_what_the_readme_says():
    rows = {r["q_id"]: r for r in csv.DictReader(open(BUILD / "out" / "answers.csv", encoding="utf-8"))}
    assert rows["Q0004"]["status"] == "not_in_documents" and rows["Q0004"]["gap_kind"] == "gap"
    assert rows["Q0135"]["status"] == "answered" and rows["Q0135"]["dropped"] == "0" and "guide-api-v1#rate-limit" not in rows["Q0135"]["cited"]
    assert "guide-api-v1#rate-limit" in rows["Q0135"]["retrieved"]


def test_the_headline_result_numbers_appear_in_a_file_the_run_wrote():
    meta = yaml.safe_load((BUILD / "build.yaml").read_text())
    written = "\n".join(t for p, t in text_files() if rel(p).split("/")[0] in ("out", "reports"))
    for num in re.findall(r"\d+", meta["headline_result"]):
        assert re.search(rf"(?<!\d){num}(?!\d)", written), num
    assert f"{HEAD['answer_passed'] + HEAD['note_passed']} of {HEAD['answer_n'] + HEAD['note_n']}" in meta["headline_result"]


def test_build_yaml_follows_the_schema_and_the_manifest_loads():
    meta = yaml.safe_load((BUILD / "build.yaml").read_text())
    keys = ["name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test"]
    assert set(meta) == set(keys) | {"ai_step"}
    assert meta["name"] == "knowledge-assistant" and meta["group"] == "agents" and meta["theme"] == "Customers and partners" and meta["ai_step"] is True
    assert 2 <= len(meta["title"].split()) <= 5 and len(meta["summary"].split()) <= 30
    assert meta["run"] == "python agents/knowledge-assistant/run.py" and meta["test"] == "python -m pytest agents/knowledge-assistant -q"
    manifest = load_manifest(BUILD / "agent.yaml")
    assert manifest["status"] == "shadow" and {s["step"] for s in manifest["model_steps"]} == {"answer", "write_note"}
    for step in ("answer", "write_note"):
        assert (BUILD / "prompts" / f"{step}.txt").read_text().strip()


def test_no_first_person_dashes_or_banned_words_in_any_written_file():
    for p, text in text_files():
        body = re.sub(r"```.*?```", "", text, flags=re.S) if p.suffix == ".md" and p.name in ("README.md", "DETAIL.md") else text
        if p.suffix == ".py":
            body = " ".join(t for t in (n.value for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Constant)) if isinstance(t, str)) + " " + " ".join(t.string for t in tokenize.generate_tokens(io.StringIO(text).readline) if t.type == tokenize.COMMENT)
        assert not any(d in text for d in DASHES), rel(p)
        assert not FIRST_PERSON.findall(re.sub(r"\bUS\b", "", body)), (rel(p), FIRST_PERSON.findall(body)[:3])
        assert not [w for w in BANNED_WORDS if w in body.lower()], rel(p)


def test_the_provider_sdk_is_imported_only_on_the_live_path():
    for p, text in text_files():
        if rel(p) in MODEL_NAME_FILES:
            continue
        assert f"import {SDK}" not in text and f"from {SDK}" not in text, rel(p)


def test_the_changelog_has_dated_lines_and_the_design_page_has_its_sections():
    lines = [ln for ln in (BUILD / "notes/CHANGELOG.md").read_text().splitlines() if ln.startswith("- ")]
    assert len(lines) >= 8 and all(ln.startswith("- 2026-12-11") for ln in lines)
    design = (BUILD / "DESIGN.md").read_text()
    for needle in ("```mermaid", "acceptance", "Pass bar"):
        assert needle.lower() in design.lower()


def test_what_it_found_numbers_match_the_headline_file():
    found = section("What it found")
    assert 1 <= len(re.findall(r"^- ", found, re.M)) <= 6
    a, n = HEAD["answer_passed"], HEAD["note_passed"]
    for e in (f"passed {HEAD['answer_strict_passed']} of {HEAD['answer_n']} answer cases", f"{a} of {HEAD['answer_n']} answer cases and {n} of {HEAD['note_n']} note cases, {a + n} of {HEAD['answer_n'] + HEAD['note_n']} in all",
              f"{HEAD['answerable']} of {HEAD['answerable']} answerable", f"{HEAD['unsupported_sentences']} against a bar of zero",
              f"answered {HEAD['questions']['answered']} and declined {HEAD['questions']['not_in_documents']}", f"{HEAD['questions']['gap_questions']} of them filed as {HEAD['gap_groups']} documentation gaps",
              f"on {HEAD['corruption_total']} corrupted"):
        assert e in found, e
    assert found.index(f"{HEAD['answer_strict_passed']} of") < found.index(f"{a} of {HEAD['answer_n']} answer cases and")
