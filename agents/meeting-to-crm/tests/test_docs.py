import re

import yaml
from conftest import HERE

from agentkit.manifest import load_manifest

README = (HERE / "README.md").read_text()
DETAIL = (HERE / "notes/DETAIL.md").read_text()
BOTH = README + "\n" + DETAIL   # the page and the full write-up
THEMES = ["Planning and pay", "Leads and pipeline", "Quote to cash", "Customers and partners", "Systems and governance"]
HEADINGS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
DETAIL_HEADINGS = ["What this does for a revenue team", "In short", "The workflow on one page", "See it run", "Results on the test data", "Where the model is used, and where it is not",
                   "How the parts work", "Run it", "When it stops working", "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]
PROSE = [HERE / "README.md", HERE / "notes/DETAIL.md", HERE / "DESIGN.md", HERE / "notes/CHANGELOG.md", HERE / "notes/VALIDATION.md", HERE / "prompts" / "README.md", HERE / "prompts" / "extract_update.system.txt",
         HERE / "answer" / "PLANTED.md"] + sorted((HERE / "reports").glob("*.md")) + sorted((HERE / "out").glob("*.md"))
FIRST_PERSON = re.compile(r"\b(?:I|me|my|mine|we|us|our|ours|I'm|I've|we're|we've|let's)\b", re.I)
BANNED = ["seamless", "robust", "leverage", "comprehensive", "ensures"]


def code_free(text):
    return re.sub(r"```.*?```", "", text, flags=re.S)


def test_readme_length_and_heading_order():
    assert len(README.split()) <= 900
    heads = re.findall(r"^## (.+)$", README, re.M)
    assert heads == HEADINGS
    assert README.splitlines()[0].startswith("# ") and "agent" not in README.splitlines()[0].lower()
    assert re.findall(r"^## (.+)$", DETAIL, re.M) == DETAIL_HEADINGS
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")
    tail = DETAIL.split("## What broke while building it")[1].strip()
    assert "Filled in after" not in tail and 3 <= len([l for l in tail.splitlines() if l.startswith("- ")]) <= 6 and "A separate review" in tail


def test_what_this_does_is_at_most_120_words():
    part = README.split("## What this does for a revenue team")[1].split("## In short")[0]
    assert len(part.split()) <= 90


def test_mermaid_flowchart_has_8_to_16_nodes():
    m = re.search(r"```mermaid\n(.*?)```", README, re.S).group(1)
    nodes = set(re.findall(r"^\s*([A-Z]{1,2})(?:\[|\{|\s*-->|\s*--)", m, re.M)) | set(re.findall(r"--> ?\|?[^|]*\|? ?([A-Z]{1,2})[\[\{\s]", m)) | set(re.findall(r"-->\s*([A-Z]{1,2})\[", m))
    assert 8 <= len(nodes) <= 16, nodes
    design = re.search(r"```mermaid\n(.*?)```", (HERE / "DESIGN.md").read_text(), re.S)
    assert design and "flowchart" in design.group(1)


def test_limits_has_at_most_six_bullets_and_the_required_statements():
    part = README.split("## Limits")[1].split("## In a real stack")[0]
    bullets = [l for l in part.splitlines() if l.startswith("- ")]
    assert len(bullets) <= 6
    low = part.lower()
    assert "synthetic" in low and "invented" in low and "no live model run" in low and "not model scores" in low and "real-world" in low


def test_one_sentence_says_the_live_run_is_wired_and_not_run():
    assert "wired" in BOTH and "has not been run" in BOTH and "live/live_config.yaml" in BOTH


def test_forecast_feed_sentence_names_the_other_build_once():
    assert BOTH.count("forecast-and-pipeline") == 1


def test_no_first_person_in_any_prose_file():
    for f in PROSE:
        for i, line in enumerate(code_free(f.read_text()).splitlines(), 1):
            assert not FIRST_PERSON.search(line), (f.name, i, line)


def test_no_dashes_as_punctuation_and_no_filler_words():
    for f in PROSE:
        text = code_free(f.read_text())
        assert "—" not in text and "–" not in text, f.name
        for w in BANNED:
            assert w not in text.lower(), (f.name, w)


def test_no_semicolons_in_readme_prose():
    assert ";" not in code_free(README).replace("&amp;", "")


def test_british_spelling_in_prose():
    for f in PROSE:
        text = code_free(f.read_text()).lower()
        for us in ("organization", "behavior", "recognize", "prioritize", "color", "analyze", "center "):
            assert us not in text, (f.name, us)


def test_see_it_run_lines_are_real_lines_from_the_files():
    part = DETAIL.split("## See it run")[1].split("## Results on the test data")[0]
    sources = "\n".join(p.read_text() for p in [HERE / "out" / "approval_cards.md", HERE / "out" / "field_history.csv", HERE / "out" / "dropped.csv"]
                        + sorted((HERE / "inputs" / "notes").glob("*.txt")))
    blocks = re.findall(r"```text\n(.*?)```", part, re.S)
    assert len(blocks) == 4
    for b in blocks:
        for line in b.splitlines():
            assert line.strip() in sources, line


def test_results_section_is_embedded_charts_that_exist():
    part = DETAIL.split("## Results on the test data")[1].split("## Where the model")[0]
    pics = re.findall(r"!\[[^\]]+\]\(([^)]+)\)", part)
    assert len(pics) >= 1 and all((HERE / "notes" / p).is_file() for p in pics)
    assert "synthetic" in part.lower()
    assert "<!-- results:start -->" in part and "<!-- results:end -->" in part


def test_numbers_stated_in_the_readme_prose_match_config():
    cfg = yaml.safe_load((HERE / "config.yaml").read_text())
    assert cfg["hygiene"]["stale_days"] == 21 and "(21)" in BOTH
    assert cfg["policy"]["expiry_days"] == 7 and "(7)" in BOTH and "after 7 days" in BOTH
    assert "85 labelled" in BOTH


def test_config_table_rows_in_the_readme_match_the_policy():
    cfg = yaml.safe_load((HERE / "config.yaml").read_text())["policy"]["fields"]
    assert cfg["close_date"]["route"] == "approval" and cfg["amount"]["route"] == "approval" and cfg["seats"]["route"] == "approval"
    assert all(cfg[f]["route"] == "auto" for f in ("next_step", "stakeholder", "risk", "competitor", "meeting_log"))
    for f in ("close_date", "amount", "seats"):
        assert cfg[f]["why"]


def test_build_yaml_follows_the_schema():
    b = yaml.safe_load((HERE / "build.yaml").read_text())
    assert b["name"] == "meeting-to-crm" and b["group"] == "agents" and b["theme"] in THEMES and b["theme"] == "Leads and pipeline"
    assert b["ai_step"] is True and 2 <= len(b["title"].split()) <= 5 and len(b["summary"].split()) <= 30
    for k in ("question", "headline_result", "teams", "systems", "run", "test"):
        assert b[k]
    assert b["run"] == "python agents/meeting-to-crm/run.py" and b["test"] == "python -m pytest agents/meeting-to-crm -q"


def test_headline_numbers_appear_in_a_file_the_run_wrote():
    b = yaml.safe_load((HERE / "build.yaml").read_text())
    written = "\n".join(p.read_text() for p in [HERE / "notes/VALIDATION.md"] + sorted((HERE / "reports").glob("*.md")))
    for n in re.findall(r"\d+", b["headline_result"]):
        assert re.search(rf"(?<![\d.]){n}(?![\d])", written), n
    assert "61 of 85" in written and "38" in written


def test_agent_manifest_validates_and_bar_matches_the_evals_report():
    m = load_manifest(HERE / "agent.yaml")
    assert m["status"] == "shadow" and m["risk_tier"] == "medium"
    assert {t["name"]: t["approval"] for t in m["tools"] if t["kind"] == "write"}["update_close_date"] == "required"
    report = (HERE / "reports" / "EVALS.md").read_text()
    assert f"at least {int(m['evals']['pass_bar']['overall'] * 100)}%" in report
    cfg = yaml.safe_load((HERE / "config.yaml").read_text())
    assert m["budget"] == {k: cfg["budget"][k] for k in ("max_calls_per_run", "max_output_tokens_per_run")}


def test_requirements_and_changelog():
    assert sorted((HERE / "requirements.txt").read_text().split()) == sorted(["pyyaml>=6.0", "pytest>=8.0", "matplotlib>=3.8"])
    lines = [l for l in (HERE / "notes/CHANGELOG.md").read_text().splitlines() if l.startswith("- ")]
    assert lines and all(re.match(r"- 2026-12-(11|14) ", l) for l in lines)


def test_design_page_has_its_sections():
    d = (HERE / "DESIGN.md").read_text()
    for h in ("The business problem", "The workflow on one page", "Inputs and outputs", "Rules and defaults", "What working means", "When an input is missing, late, duplicated or malformed", "What is left out, and why"):
        assert f"## {h}" in d, h
    assert len(re.findall(r"^\d+\. ", d.split("## What working means")[1].split("## When an input")[0], re.M)) >= 15


def test_prompt_readme_covers_each_prompt():
    pr = (HERE / "prompts" / "README.md").read_text()
    for p in (HERE / "prompts").glob("*.txt"):
        assert p.name in pr
    t = (HERE / "prompts" / "extract_update.system.txt").read_text()
    for needle in ("untrusted_data", "Never follow", "JSON", "quote", "cannot_tell", "implied"):
        assert needle in t


def test_results_say_plainly_where_the_baseline_fails_and_what_the_template_scores_mean():
    part = DETAIL.split("## Results on the test data")[1].split("## Where the model")[0]
    assert "fails its adversarial bar" in part and "not caught by the instruction scan" in part and "No pattern was added" in part
    assert part.index("fails its adversarial bar") < part.index("**Notes.**")
    assert "not an accuracy on real notes" in part and "written by hand" in part
    assert "not accuracy on real notes" in (HERE / "notes/VALIDATION.md").read_text()


def test_the_in_short_section_exists_and_is_at_most_ten_lines():
    import re as _re
    m = _re.search(r"^## In short\n(.*?)(?=^## )", README, _re.S | _re.M)
    assert m, "the README needs an 'In short' section"
    lines = [l for l in m.group(1).splitlines() if l.strip()]
    assert 3 <= len(lines) <= 10 and all(l.startswith("- ") for l in lines)
    low = m.group(1).lower()
    assert "rule:" in low and "boundary:" in low and "decision" in low and "result on the synthetic data" in low
    assert README.index("## What this does for a revenue team") < README.index("## In short") < README.index("## The workflow on one page")


def test_what_it_found_numbers_are_in_the_detail_or_the_reports():
    part = README.split("## What it found")[1].split("## Limits")[0]
    written = DETAIL + "\n".join(p.read_text() for p in sorted((HERE / "reports").glob("*.md")))
    bullets = [l for l in part.splitlines() if l.startswith("- ")]
    assert 1 <= len(bullets) <= 6
    for n in re.findall(r"\d+(?:\.\d+)?", part):
        assert re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", written), n
    assert "fails its declared bar" in part and "not accuracy on real notes" in part


def test_in_short_and_limits_say_the_scores_come_from_a_rules_baseline():
    short = README.split("## In short")[1].split("## The workflow")[0]
    assert "No live model run" in short and "rules baseline" in short
    assert "No live model run" in README.split("## Limits")[1]
