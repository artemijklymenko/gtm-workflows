"""The README, the build metadata and every generated file agree with the files the run wrote."""
import json
import re
import subprocess
import sys

import yaml
from agentreg import build, gate
from conftest import HERE, ROOT, make_agent

sys.path.insert(0, str(ROOT / "tools"))
import check_repo  # noqa: E402

FIRST_PERSON = check_repo.FIRST_PERSON

PAGE = (HERE / "README.md").read_text()
DETAIL = (HERE / "notes" / "DETAIL.md").read_text()
README = DETAIL  # the full write-up in notes/DETAIL.md carries the page's sections under their own headings
PAGE_HEADS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
REG = json.loads((HERE / "out" / "registry.json").read_text())
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".txt", ".json"}


def _text_files():
    return [p for p in HERE.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts]


def test_readme_follows_the_pattern_and_the_length():
    heads = re.findall(r"^## (.+)$", README, re.M)
    assert heads == ["What this does for a revenue team", "The workflow on one page", "See it run", "Results on the test data", "How the parts work", "Run it",
                     "When it stops working", "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")
    assert PAGE.startswith("# ")
    assert len(README.split("## What this does")[1].split("##")[0].split()) <= 120


def test_page_has_the_nine_headings_in_order_and_at_most_900_words():
    assert re.findall(r"^#{1,2} .+$", PAGE, re.M)[1:] == ["## " + h for h in PAGE_HEADS]
    assert len(PAGE.split()) <= 900
    assert re.findall(r"```mermaid\n.*?```", PAGE, re.S) == re.findall(r"```mermaid\n.*?```", DETAIL, re.S)
    short = PAGE.split("## In short")[1].split("## The workflow")[0]
    assert re.findall(r"^- ([A-Za-z ]+):", short, re.M) == ["Rule", "Boundary", "Decision for a team", "Result on the synthetic data"]
    assert "rules baseline" in short


def test_the_registry_row_in_the_readme_is_the_line_in_the_registry():
    block = README.split("## See it run")[1].split("```text\n")[1].split("```")[0].strip()
    assert block in (HERE / "REGISTRY.md").read_text().splitlines()


def test_the_gate_message_in_the_readme_is_the_message_the_fixture_produces(repo, policy):
    tools = [{"name": "read_message", "kind": "read", "target": "message files", "approval": "none"},
             {"name": "add_note", "kind": "write", "target": "CRM note", "approval": "none"}]
    make_agent(repo, manifest={"tools": tools})
    _, vs = gate.check_all(repo, policy)
    assert vs[0].line() in README


def test_readme_numbers_match_the_registry():
    s = REG["summary"]
    assert f"reads {s['agents']} agents against {len(yaml.safe_load((HERE / 'policy.yaml').read_text())['rules'])} rules" in README
    assert f"{s['violations']} unknown violations and {s['known_violations']} known {'one' if s['known_violations'] == 1 else 'ones'}" in README
    assert f"{s['qualify_for_live']} of {s['agents']} agents qualify for live-with-approval" in README
    earned = [a["promotion"]["earned"] for a in REG["agents"]]
    assert f"{earned.count('assisted')} agents earn assisted on the evidence and {earned.count('none')} earn nothing" in README
    ahead = (HERE / "reports" / "PROMOTION.md").read_text().split("Declared ahead of evidence: ")[-1].split(".")[0].split(", ")
    assert (f"{len(ahead)} agent declares a status ahead" if len(ahead) == 1 else f"{len(ahead)} agents declare a status ahead") in README
    decided = sum(a["stats"]["decisions_by_people"] for a in REG["agents"])
    changed = sum(a["stats"]["edited_or_rejected"] for a in REG["agents"])
    assert f"{changed} of {decided} decided proposals, {100 * changed / decided:.1f}%" in README
    shares = [a["stats"]["edited_or_rejected_share"] for a in REG["agents"] if a["stats"]["edited_or_rejected_share"] is not None]
    assert f"from {100 * min(shares):.0f}% to {100 * max(shares):.0f}%" in README
    few = sum(1 for a in REG["agents"] if 0 < a["stats"]["decisions_by_people"] <= 4)
    assert f"{['zero', 'one', 'two', 'three', 'four', 'five'][few]} agents have 1 to 4 decisions" in README.replace("four agents", "four agents") or f"{few} agents have 1 to 4 decisions" in README
    rows = []
    for a in REG["agents"]:
        usable = [r for r in a["evals"]["rows"] if r["baseline"] is not None and r["bar"] is not None]
        rows += [r for r in usable if r["name"] != "overall"] or usable
    met = sum(1 for r in rows if r["baseline_met"])
    assert f"met its declared bar on {met} of {len(rows)} measured steps" in README


def test_the_account_scoring_claims_in_the_readme_hold():
    a = next(x for x in REG["agents"] if x["controls"].startswith("own controls"))
    assert {"baseline scorecard", "audit log", "approval queue"} <= set(a["missing_evidence"])


def test_build_yaml_is_valid_and_its_headline_numbers_are_in_the_files():
    meta = yaml.safe_load((HERE / "build.yaml").read_text())
    assert meta["group"] == "agents" and meta["theme"] == "Systems and governance" and meta["ai_step"] is False
    assert meta["ci"]["extra_steps"] == ["python agents/agent-registry/check.py"]
    s = REG["summary"]
    head = meta["headline_result"]
    assert f"checks {s['agents']} agents" in head and f"finds {s['violations']} unknown violations and {s['known_violations']} known {'one' if s['known_violations'] == 1 else 'ones'}" in head
    assert f"{s['qualify_for_live']} of the {s['agents']} agents qualify" in head
    assert f"against {len(yaml.safe_load((HERE / 'policy.yaml').read_text())['rules'])} rules" in head
    assert len(meta["summary"].split()) <= 30


def test_no_file_uses_the_first_person():
    for p in _text_files():
        for n, line in enumerate(p.read_text().splitlines(), 1):
            line = re.sub(r"`[^`]*`", " ", line)
            assert not FIRST_PERSON.search(line), (p.relative_to(HERE), n, line[:80])


def test_no_file_uses_an_em_or_en_dash():
    for p in _text_files():
        text = p.read_text()
        assert chr(0x2014) not in text and chr(0x2013) not in text, p.relative_to(HERE)


def test_no_model_id_or_provider_name_appears_anywhere_in_this_build():
    secrets = set()
    for cfg in (ROOT / "agents").glob("*/live/live_config.yaml"):
        data = yaml.safe_load(cfg.read_text()) or {}
        secrets |= {str(data[k]).lower() for k in ("model", "provider") if data.get(k)}
    assert secrets
    for p in _text_files():
        low = p.read_text().lower()
        for s in secrets:
            if p.name == "test_docs.py":
                continue
            assert s not in low, (p.relative_to(HERE), "model or provider name")


def test_the_incident_template_has_every_heading_and_a_worked_example():
    text = (HERE / "docs" / "INCIDENT_TEMPLATE.md").read_text()
    heads = ["What happened", "Impact", "How it was noticed", "Which control should have caught it", "Cause", "What changed", "Follow-up"]
    template, example = text.split("# Worked example")
    for i, h in enumerate(heads, 1):
        assert f"## {i}. {h}" in template and f"## {i}. {h}" in example


def test_the_worked_example_quotes_a_sentence_from_an_agent_readme():
    text = (HERE / "docs" / "INCIDENT_TEMPLATE.md").read_text()
    quote = re.search(r'"(The writer now refuses[^"]+)"', text).group(1)
    assert quote in (ROOT / "agents" / "meeting-to-crm" / "README.md").read_text()


def test_the_changelog_dates_every_line():
    lines = [ln for ln in (HERE / "notes/CHANGELOG.md").read_text().splitlines() if ln.startswith("- ")]
    assert lines and all(re.match(r"- 2026-12-\d\d: ", ln) for ln in lines)


def test_charts_exist_and_the_readme_embeds_them():
    for name in re.findall(r"\]\(\.\./(reports/charts/[\w.]+)\)", README):
        assert (HERE / name).stat().st_size > 5000
    assert README.count("../reports/charts/") == 3


def test_generation_is_deterministic(policy):
    first, _ = build.render(ROOT, policy)
    second, _ = build.render(ROOT, policy)
    assert first == second


def test_every_policy_rule_has_a_reason_a_requirement_and_a_fix(policy):
    for rule, body in policy["rules"].items():
        assert body["requires"].strip() and body["why"].strip(), rule
        assert rule in gate.FIX
    assert set(gate.FIX) == set(policy["rules"])


def test_the_design_page_names_every_policy_rule(policy):
    design = (HERE / "DESIGN.md").read_text()
    for rule in policy["rules"]:
        assert f"`{rule}`" in design, rule


def test_the_gate_command_exits_zero_on_the_repository_and_one_on_a_broken_fixture(repo):
    ok = subprocess.run([sys.executable, str(HERE / "check.py")], capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout
    make_agent(repo, manifest={"tools": [{"name": "w", "kind": "write", "target": "CRM note", "approval": "none"}]})
    bad = subprocess.run([sys.executable, str(HERE / "check.py"), "--root", str(repo)], capture_output=True, text=True)
    assert bad.returncode == 1
    assert "VIOLATION: fixture-agent: write-approval:" in bad.stdout and "Fix:" in bad.stdout


def test_the_gate_command_with_no_agents_exits_two(repo):
    (repo / "agents").mkdir()
    r = subprocess.run([sys.executable, str(HERE / "check.py"), "--root", str(repo)], capture_output=True, text=True)
    assert r.returncode == 2 and "no agent found" in r.stdout


def test_the_pipeline_never_reads_an_answer_or_eval_folder():
    """The only mention is the existence check that tells the policy whether an agent has an answer folder. No content is opened."""
    for p in (HERE / "agentreg").glob("*.py"):
        text = p.read_text().replace('(folder / "answer").is_dir()', "")
        assert '/ "answer"' not in text and '/ "evals"' not in text and '"eval/' not in text, p.name
