import json
import re
from pathlib import Path

import yaml

BUILD = Path(__file__).resolve().parent.parent
README = (BUILD / "README.md").read_text()
DETAIL = (BUILD / "notes/DETAIL.md").read_text()
PAGE_SECTIONS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
RESULTS = json.loads((BUILD / "reports" / "results.json").read_text())

SECTIONS = [
    "What this does for a revenue team", "The workflow on one page", "See it run",
    "Results on the test data", "Where the model is used, and where it is not",
    "How the parts work", "Run it", "When it stops working", "The step to cut", "Limits",
    "Decisions a team would need to make", "What broke while building it",
]


def section(text, name):
    m = re.search(rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert m, name
    return m.group(1)


def written_text():
    parts = []
    for folder in ("reports", "out"):
        for f in sorted((BUILD / folder).rglob("*")):
            if f.suffix in (".md", ".csv", ".json", ".jsonl"):
                parts.append(f.read_text())
    parts.append((BUILD / "notes/VALIDATION.md").read_text())
    return "\n".join(parts)


def mermaid_blocks(text):
    return re.findall(r"^```mermaid\n(.*?)^```", text, re.S | re.M)


def test_page_has_at_most_900_words_and_the_nine_headings_in_order():
    assert len(README.split()) <= 900
    assert re.findall(r"^## (.+)$", README, re.M) == PAGE_SECTIONS
    assert README.startswith("# ")
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")


def test_in_short_has_four_bullets_and_says_the_scores_are_a_rules_baseline():
    body = section(README, "In short")
    bullets = re.findall(r"^- (\w[\w ]*?):", body, re.M)
    assert bullets == ["Rule", "Boundary", "Decision for a team", "Result on the synthetic data"]
    assert "No live model run" in body and "rules baseline" in body


def test_detail_section_order():
    heads = re.findall(r"^## (.+)$", DETAIL, re.M)
    assert heads == SECTIONS


def test_first_paragraph_and_title_name_no_tools():
    assert "agentkit" not in README.splitlines()[0].lower()


def test_what_this_does_is_short():
    assert len(section(README, SECTIONS[0]).split()) <= 90


def test_workflow_chart_node_count():
    chart = mermaid_blocks(section(README, SECTIONS[1]))[0]
    assert chart == mermaid_blocks(section(DETAIL, SECTIONS[1]))[0]
    nodes = set(re.findall(r"\b([A-Z])(?=[\[\{ ])", chart))
    assert 8 <= len(nodes) <= 16, len(nodes)


def test_results_section_bullets_and_charts():
    body = section(DETAIL, SECTIONS[3])
    assert 4 <= len(re.findall(r"^- ", body, re.M)) <= 7
    assert "synthetic" in body
    for path in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", DETAIL):
        assert (BUILD / "notes" / path).is_file(), path
    assert 1 <= len(re.findall(r"^- ", section(README, "What it found"), re.M)) <= 6


def test_limits_has_at_most_six_bullets_and_required_points():
    body = section(README, "Limits")
    assert len(re.findall(r"^- ", body, re.M)) <= 6
    for needle in ("synthetic", "real-world", "No live model run", "not model scores", "live/live_config.yaml"):
        assert needle in body
    assert len(re.findall(r"^- ", section(DETAIL, "Limits"), re.M)) <= 6


def test_broke_section_lists_what_the_review_found():
    body = section(DETAIL, SECTIONS[-1]).strip()
    bullets = [x for x in body.splitlines() if x.startswith("- ")]
    assert 3 <= len(bullets) <= 6 and "separate review" in body and "Filled in after" not in body


def test_pasted_example_lines_exist_in_files():
    body = section(DETAIL, "See it run")
    corpus = written_text() + "\n" + (BUILD / "inputs" / "contacts.csv").read_text()
    blocks, cur, kind = [], None, None
    for line in body.splitlines():
        if line.startswith("```"):
            if cur is None:
                cur, kind = [], line[3:]
            else:
                if kind == "":
                    blocks.append("\n".join(cur))
                cur = None
        elif cur is not None:
            cur.append(line)
    assert len(blocks) == 3
    for block in blocks:
        for line in block.splitlines():
            if line.strip():
                assert line in corpus, line
    chart_lines = mermaid_blocks(body)[0].splitlines()
    chart = (BUILD / "out" / "maps" / "A0300.md").read_text()
    for line in chart_lines:
        if line.strip() and not line.startswith("flowchart"):
            assert line in chart, line


def test_example_chart_has_no_dangling_references():
    chart = mermaid_blocks(section(DETAIL, "See it run"))[0]
    defined = set(re.findall(r"^\s*(K\d+)\[", chart, re.M))
    used = set(re.findall(r"\bK\d+\b", chart))
    assert used <= defined


def test_numbers_match_results_json():
    cov, ev, plans, val, cut = (RESULTS[k] for k in ("coverage", "evals", "plans", "validation", "cut"))
    body = section(DETAIL, SECTIONS[3])
    page = section(README, "What it found")
    for needle in (f"{cov['full']} of {cov['accounts']} accounts", f"{ev['role_accuracy'] * 100:.1f}%", f"{val['lines']['given']['accuracy'] * 100:.1f}%",
                   f"{val['lines']['inferred']['accuracy'] * 100:.1f}%", f"{plans['accounts_with_three']} accounts get a three-step plan and {plans['accounts_with_fewer']} get fewer",
                   f"{plans['via_assistant']} plan steps go through an assistant", f"missing at {cov['roles'][0]['missing']} of {cov['accounts']}"):
        assert needle in body
    assert f"{cov['full']} of {cov['accounts']} accounts" in page and f"{ev['role_accuracy'] * 100:.1f}%" in page
    assert f"{val['lines']['given']['accuracy'] * 100:.1f}%" in page and f"{val['lines']['inferred']['accuracy'] * 100:.1f}%" in page
    assert f"{plans['accounts_with_three']} accounts get a three-step plan and {plans['accounts_with_fewer']} get fewer" in page
    assert f"changed {cut['signals']['plans_changed']} of {cut['accounts']} entry plans" in page and f"changed {cut['inference']['plans_changed']} of {cut['accounts']} plans" in page
    assert f"{RESULTS['run']['drafts']['drafted']} openers were drafted and {RESULTS['run']['proposals']['pending']} are still pending" in page
    assert f"{cov['full']} of {cov['accounts']} accounts" in body
    assert f"missing at {cov['roles'][0]['missing']} of {cov['accounts']}" in body
    assert f"{plans['accounts_with_three']} accounts get a three-step plan and {plans['accounts_with_fewer']} get fewer" in body
    assert f"{plans['via_assistant']} plan steps go through an assistant" in body
    assert f"{ev['role_accuracy'] * 100:.1f}%" in body
    assert f"{ev['draft_passed']} of {ev['draft_cases']}" in body
    assert f"{val['lines']['given']['accuracy'] * 100:.1f}%" in body
    assert f"{val['lines']['inferred']['accuracy'] * 100:.1f}%" in body
    drafts = RESULTS["run"]["drafts"]["drafted"]
    assert f"{drafts} openers were drafted" in body
    assert f"{RESULTS['run']['proposals']['pending']} are still pending" in body
    cut_body = section(DETAIL, "The step to cut")
    assert f"changed {cut['signals']['plans_changed']} of {cut['accounts']} entry plans" in cut_body
    assert f"added {cut['signals']['signal_touches']} touches" in cut_body
    assert f"into {cut['signals']['step1_drafts_changed']} first openers" in cut_body
    assert f"changed {cut['inference']['plans_changed']} of {cut['accounts']} plans" in cut_body


def test_build_yaml_schema_and_headline_numbers():
    b = yaml.safe_load((BUILD / "build.yaml").read_text())
    for key in ("name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test", "ai_step"):
        assert key in b
    assert b["group"] == "agents" and b["theme"] == "Leads and pipeline" and b["ai_step"] is True
    assert b["name"] == BUILD.name
    assert len(b["summary"].split()) <= 30
    assert "PLACEHOLDER" not in b["headline_result"]
    corpus = written_text()
    for num in re.findall(r"\d+(?:\.\d+)?", b["headline_result"]):
        assert num in corpus, num


def test_prose_rules_in_docs():
    files = [BUILD / "README.md", BUILD / "notes/DETAIL.md", BUILD / "DESIGN.md", BUILD / "notes/CHANGELOG.md", BUILD / "notes/VALIDATION.md"]
    files += sorted((BUILD / "reports").glob("*.md")) + sorted((BUILD / "prompts").glob("*"))
    filler = ("seamless", "robust", "leverage", "comprehensive", "ensures", "streamline", "cutting-edge", "passionate")
    for f in files:
        text = f.read_text()
        prose = re.sub(r"```.*?```", "", text, flags=re.S)
        assert "—" not in text and "–" not in text, f.name
        assert not re.search(r"\b(I|my|we|our|us|I'm|we're)\b", prose), (f.name, re.findall(r"\b(?:I|my|we|our|us)\b", prose)[:3])
        low = prose.lower()
        for w in filler:
            assert w not in low, (f.name, w)
