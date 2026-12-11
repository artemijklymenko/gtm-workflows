import json
import re
from pathlib import Path

import yaml

from funnelpack import config, dictionary

B = config.BUILD_DIR
README = (B / "README.md").read_text()
PACK = (B / "reports" / "FUNNEL_PACK_2026-11-30.md").read_text()


def section(text, title):
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(title), text, re.S | re.M)
    assert m, title
    return m.group(1)


def text_files():
    out = []
    for p in B.rglob("*"):
        if p.is_file() and p.suffix in (".md", ".yaml", ".py", ".txt", ".csv", ".json") and "__pycache__" not in p.parts \
                and ".pytest_cache" not in p.parts and p.parts[-2:] != ("tests", "test_docs.py"):
            out.append(p)
    return out


def corpus():
    parts = [p.read_text() for p in (B / "reports").glob("*.md")]
    parts.append((B / "VALIDATION.md").read_text())
    parts.append((B / "out" / "pack_facts.json").read_text())
    parts.append((B / "config.yaml").read_text())
    parts.append((B / "DESIGN.md").read_text())
    text = "\n".join(parts)
    return text + "\n" + text.replace(",", "")


def test_required_files_exist():
    for n in ("README.md", "DESIGN.md", "CHANGELOG.md", "build.yaml", "config.yaml", "requirements.txt", "run.py", "metrics.yaml",
              "VALIDATION.md", "reports/METRIC_DICTIONARY.md", "reports/FUNNEL_PACK_2026-11-30.md", "tests/conftest.py"):
        assert (B / n).is_file(), n
    assert (B / "requirements.txt").read_text().split() == ["pyyaml>=6.0", "pytest>=8.0", "matplotlib>=3.8"]


def test_readme_length_and_order():
    lines = README.splitlines()
    assert 120 <= len(lines) <= 160, len(lines)
    heads = [l for l in lines if l.startswith("#")]
    assert heads[0].startswith("# ") and "Claude" not in heads[0]
    assert [h[3:] for h in heads[1:]] == [
        "What this does for a revenue team", "The workflow on one page", "See it run", "Results on the test data",
        "How the parts work", "Run it", "When it stops working", "The step to cut", "Limits",
        "Decisions a team would need to make", "What broke while building it"]


def test_what_this_does_is_short():
    assert len(section(README, "What this does for a revenue team").split()) <= 120


def test_mermaid_node_count():
    block = re.search(r"```mermaid\n(.*?)```", README, re.S).group(1)
    nodes = set(re.findall(r"^\s*([A-Z]\w*)[\[\(]", block, re.M)) | set(re.findall(r"-->\s*([A-Z]\w*)[\[\(]", block))
    assert 8 <= len(nodes) <= 16, nodes


def test_see_it_run_lines_come_from_the_pack():
    blocks = re.findall(r"```\n(.*?)```", section(README, "See it run"), re.S)
    assert len(blocks) >= 3
    pack_lines = set(PACK.splitlines())
    for b in blocks:
        for line in b.splitlines():
            assert line in pack_lines, line


def test_charts_embedded_and_present():
    imgs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", README)
    assert len(imgs) >= 1
    for i in imgs:
        assert (B / i).is_file(), i


def test_numbers_in_the_readme_come_from_the_run_files():
    c = corpus()
    for title in ("See it run", "Results on the test data", "The step to cut", "Limits"):
        body = re.sub(r"```.*?```", "", section(README, title), flags=re.S)
        for tok in re.findall(r"\d[\d,]*(?:\.\d+)?%?", body):
            t = tok.rstrip(",")
            if len(t.replace(",", "").replace(".", "").replace("%", "")) < 2 and "." not in t:
                continue
            assert t in c or t.replace(",", "") in c, "%s (%s)" % (t, title)


def test_small_counts_in_the_readme_match_the_run():
    facts = {e["id"]: e["text"] for e in json.loads((B / "out" / "pack_facts.json").read_text())}
    res = section(README, "Results on the test data")
    assert "Five creation months" in res and "2025-12 to 2026-04" in res
    assert "Of the 9 headline rows" in res and "8 moved" in res
    assert re.search(r"%s of the %s tested rows|%s of the %s rows" % ("8", "9", "8", "9"), PACK)
    assert facts["velocity_quiet_inputs"] == "4" and facts["velocity_inputs"] == "4"
    assert "all 4 of its inputs" in section(README, "The step to cut")
    assert "All 5 planted spend problems" in res
    assert "5 of 5 planted problems found" in (B / "VALIDATION.md").read_text()
    assert "4 won deals each" in res
    assert "0 of each" in res and "Skipped stages: 0. Backward moves: 0." in PACK


def test_headline_result_numbers_are_in_the_run_files():
    meta = yaml.safe_load((B / "build.yaml").read_text())
    c = corpus()
    for tok in re.findall(r"\d[\d,]*(?:\.\d+)?%?", meta["headline_result"]):
        assert tok in c, tok


def test_build_yaml_schema():
    meta = yaml.safe_load((B / "build.yaml").read_text())
    assert set(meta) == {"name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test"}
    assert meta["name"] == "funnel-reporting" and meta["group"] == "workflows" and meta["theme"] == "Planning and pay"
    assert 2 <= len(meta["title"].split()) <= 5
    assert len(meta["summary"].split()) <= 30
    assert meta["run"] == "python workflows/funnel-reporting/run.py"
    assert meta["test"] == "python -m pytest workflows/funnel-reporting -q"


def test_what_broke_placeholder():
    assert section(README, "What broke while building it").strip() == "Filled in after the independent review."


def test_limits_section_has_required_content():
    lim = section(README, "Limits")
    bullets = [l for l in lim.splitlines() if l.startswith("- ")]
    assert len(bullets) <= 6
    assert "synthetic" in lim and "invented" in lim and "real-world result" in lim


def test_changelog_lines_are_dated():
    lines = [l for l in (B / "CHANGELOG.md").read_text().splitlines() if l.startswith("- ")]
    assert lines and all(l.startswith("- 2026-12-11: ") for l in lines)


def test_design_page_has_the_required_parts():
    d = (B / "DESIGN.md").read_text()
    for h in ("The business problem", "The workflow on one page", "Inputs and outputs", "The rules and their defaults",
              "What \"working\" means", "When an input is missing, late, duplicated or malformed", "Left out, and why"):
        assert "## " + h in d, h
    assert "```mermaid" in d


# ---- style rules, applied to every text file the build owns
DASHES = ("—", "–")
FIRST_PERSON = re.compile(r"\b(I|my|we|our|us|me|mine|ours)\b", re.I)
BANNED = re.compile(r"\b(seamless|seamlessly|robust|leverage|leverages|comprehensive|ensures|ensure)\b", re.I)
REAL_NAMES = re.compile(r"\b(salesforce|hubspot|snowflake|stripe|slack|zapier|gong|outreach|apollo|zoominfo|netsuite|quickbooks|xero|"
                        r"looker|tableau|power bi|marketo|pardot|intercom|zendesk|jira|notion|airtable|clay|linkedin|google|microsoft)\b", re.I)
AMERICAN = re.compile(r"\b(color|colors|organization|organizations|analyze|analyzed|behavior|center|normalize|prioritize|favor)\b", re.I)


def prose_files():
    return [p for p in text_files() if p.suffix in (".md",) or p.name in ("config.yaml", "metrics.yaml", "build.yaml")]


def strip_code(t):
    return re.sub(r"```.*?```", "", t, flags=re.S)


def test_no_em_or_en_dashes_anywhere():
    for p in text_files():
        t = p.read_text()
        assert not any(d in t for d in DASHES), p.name


def test_no_first_person_in_any_file():
    for p in prose_files():
        t = strip_code(p.read_text())
        t = re.sub(r"`[^`]*`", "", t)
        hits = FIRST_PERSON.findall(t)
        assert not hits, (p.name, hits[:3])


def test_no_ai_or_tool_mentions_and_no_real_names():
    for p in text_files():
        t = p.read_text()
        assert not re.search(r"\b(claude|anthropic|chatgpt|copilot|assistant)\b", t, re.I), p.name
        assert not REAL_NAMES.search(t), (p.name, REAL_NAMES.search(t).group(0))


def test_no_filler_words_and_british_spelling():
    for p in prose_files():
        t = strip_code(p.read_text())
        assert not BANNED.search(t), (p.name, BANNED.search(t).group(0))
        assert not AMERICAN.search(re.sub(r"`[^`]*`", "", t)), (p.name, AMERICAN.search(t).group(0))


def test_no_semicolons_in_readme_prose():
    assert ";" not in strip_code(README)


def test_pack_and_dictionary_are_free_of_dashes_and_first_person():
    for name in ("reports/FUNNEL_PACK_2026-11-30.md", "reports/METRIC_DICTIONARY.md"):
        t = (B / name).read_text()
        assert not any(d in t for d in DASHES)
        assert not FIRST_PERSON.search(re.sub(r"`[^`]*`", "", t))


def test_every_metric_in_the_dictionary_file_has_the_required_rows():
    t = (B / "reports" / "METRIC_DICTIONARY.md").read_text()
    for e in dictionary.load_dictionary():
        block = t.split("(`%s`)" % e["name"])[1].split("\n## ")[0]
        for row in ("Definition", "Population", "Anchored on", "Left out, and why", "Owner", "Function"):
            assert "| %s |" % row in block, (e["name"], row)
