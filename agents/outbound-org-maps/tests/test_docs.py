import json
import re
from pathlib import Path

import yaml

BUILD = Path(__file__).resolve().parent.parent
README = (BUILD / "README.md").read_text()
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
    parts.append((BUILD / "VALIDATION.md").read_text())
    return "\n".join(parts)


def mermaid_blocks(text):
    return re.findall(r"^```mermaid\n(.*?)^```", text, re.S | re.M)


def test_readme_length_and_section_order():
    n = len(README.splitlines())
    assert 120 <= n <= 160, n
    heads = re.findall(r"^## (.+)$", README, re.M)
    assert heads == SECTIONS
    assert README.startswith("# ")


def test_first_paragraph_and_title_name_no_tools():
    assert "agentkit" not in README.splitlines()[0].lower()


def test_what_this_does_is_short():
    assert len(section(README, SECTIONS[0]).split()) <= 120


def test_workflow_chart_node_count():
    chart = mermaid_blocks(section(README, SECTIONS[1]))[0]
    nodes = set(re.findall(r"\b([A-Z])(?=[\[\{ ])", chart))
    assert 8 <= len(nodes) <= 16, len(nodes)


def test_results_section_bullets_and_charts():
    body = section(README, SECTIONS[3])
    assert 4 <= len(re.findall(r"^- ", body, re.M)) <= 7
    assert "synthetic" in body
    for path in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", README):
        assert (BUILD / path).is_file(), path


def test_limits_has_at_most_six_bullets_and_required_points():
    body = section(README, "Limits")
    assert len(re.findall(r"^- ", body, re.M)) <= 6
    for needle in ("synthetic", "real-world", "No live model run", "not model scores", "live/live_config.yaml"):
        assert needle in body


def test_broke_section_is_the_single_line():
    assert section(README, SECTIONS[-1]).strip() == "Filled in after the independent review."


def test_pasted_example_lines_exist_in_files():
    body = section(README, "See it run")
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
    chart = mermaid_blocks(section(README, "See it run"))[0]
    defined = set(re.findall(r"^\s*(K\d+)\[", chart, re.M))
    used = set(re.findall(r"\bK\d+\b", chart))
    assert used <= defined


def test_numbers_match_results_json():
    cov, ev, plans, val, cut = (RESULTS[k] for k in ("coverage", "evals", "plans", "validation", "cut"))
    body = section(README, SECTIONS[3])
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
    cut_body = section(README, "The step to cut")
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
    files = [BUILD / "README.md", BUILD / "DESIGN.md", BUILD / "CHANGELOG.md", BUILD / "VALIDATION.md"]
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


def test_no_real_product_names_in_docs():
    banned = ("salesforce", "hubspot", "slack", "gmail", "linkedin", "outreach.io", "zoominfo", "apollo", "gong", "workday", "openai", "gpt")
    for f in [BUILD / "README.md", BUILD / "DESIGN.md"] + sorted((BUILD / "reports").glob("*.md")):
        low = f.read_text().lower()
        for w in banned:
            assert w not in low, (f.name, w)
