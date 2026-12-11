import re

import yaml

from webinarflow.common import BUILD_DIR, read_csv

README = (BUILD_DIR / "README.md").read_text(encoding="utf-8")
NUM = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?%?")


def section(text, heading):
    return text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


def corpus():
    out = ""
    for p in sorted((BUILD_DIR / "reports").glob("*.md")) + [BUILD_DIR / "reports" / "key_figures.csv", BUILD_DIR / "out" / "run_log.csv"]:
        out += p.read_text(encoding="utf-8") + "\n"
    return out


def text_files():
    for p in sorted(BUILD_DIR.rglob("*")):
        if p.is_file() and p.suffix in (".md", ".csv", ".py", ".yaml", ".txt") and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts:
            yield p


def test_readme_follows_the_pattern_in_order():
    heads = re.findall(r"^## (.+)$", README, flags=re.M)
    assert heads == ["What this does for a revenue team", "The workflow on one page", "See it run", "Results on the test data", "How the parts work", "Run it", "When it stops working",
                     "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]
    assert README.startswith("# ")
    assert 120 <= len(README.rstrip("\n").split("\n")) <= 160
    assert section(README, "What broke while building it").strip() == "Filled in after the independent review."


def test_opening_paragraph_is_short_and_names_no_tool():
    para = section(README, "What this does for a revenue team")
    assert len(para.split()) <= 120
    first = README.split("## The workflow")[0].lower()
    for w in ("python", "csv", "yaml", "topsbuh"[::-1], "ecrofselas"[::-1], "edualc"[::-1]):
        assert w not in first


def test_mermaid_has_8_to_16_nodes():
    block = re.search(r"```mermaid\n(.*?)```", README, flags=re.S).group(1)
    nodes = set(re.findall(r"\b([A-Z])(?:\[|\{|\()", block))
    assert 8 <= len(nodes) <= 16


def test_results_section_shape_and_charts():
    res = section(README, "Results on the test data")
    bullets = [l for l in res.split("\n") if l.startswith("- ")]
    assert 4 <= len(bullets) <= 7
    assert "synthetic" in res.lower()
    imgs = re.findall(r"!\[[^\]]+\]\((reports/charts/[^)]+)\)", res)
    assert imgs and all((BUILD_DIR / i).exists() for i in imgs)


def test_every_number_in_results_and_the_step_to_cut_is_in_a_generated_file():
    text = corpus()
    for name in ("Results on the test data", "The step to cut"):
        for tok in NUM.findall(section(README, name)):
            core = tok.lstrip("-").rstrip("%")
            if len(core.replace(",", "").replace(".", "")) < 3 and "." not in core:
                continue
            assert core in text, (name, tok)


def test_pasted_example_lines_are_lines_of_a_generated_file():
    block = section(README, "See it run")
    lines = []
    for m in re.finditer(r"```\n(.*?)```", block, flags=re.S):
        lines += [l for l in m.group(1).split("\n") if l.strip()]
    assert len(lines) >= 3
    files = [BUILD_DIR / "reports" / "WORKED_EXAMPLE.md", BUILD_DIR / "out" / "crm_tasks.csv", BUILD_DIR / "out" / "timing.csv", BUILD_DIR / "out" / "registrants.csv"]
    for webinar in read_csv(BUILD_DIR / "inputs" / "webinars.csv"):
        files.append(BUILD_DIR / "inputs" / f"export_{webinar['webinar_id']}.csv")
    haystack = set()
    for f in files:
        haystack |= set(f.read_text(encoding="utf-8").split("\n"))
    for l in lines:
        assert l in haystack, l[:80]


def test_limits_section():
    lim = section(README, "Limits")
    bullets = [l for l in lim.split("\n") if l.startswith("- ")]
    assert len(bullets) <= 6
    low = lim.lower()
    assert "synthetic" in low and "invented" in low and "real-world" in low


def test_build_yaml_matches_the_schema():
    y = yaml.safe_load((BUILD_DIR / "build.yaml").read_text(encoding="utf-8"))
    assert set(y) == {"name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test"}
    assert y["name"] == "webinar-follow-up" and y["group"] == "workflows" and y["theme"] == "Leads and pipeline"
    assert 2 <= len(y["title"].split()) <= 5 and y["title"][0].isupper()
    assert len(y["summary"].split()) <= 30 and y["summary"].endswith(".")
    assert y["run"] == "python workflows/webinar-follow-up/run.py" and y["test"] == "python -m pytest workflows/webinar-follow-up -q"
    assert isinstance(y["teams"], list) and isinstance(y["systems"], list)
    text = corpus()
    for tok in NUM.findall(y["headline_result"]):
        core = tok.rstrip("%")
        if len(core.replace(".", "")) >= 3 or "." in core:
            assert core in text, tok


# Stored reversed so that this file does not itself contain the names it forbids.
BANNED = [w[::-1] for w in ['topsbuh', 'ecrofselas', 'liamg', 'liamtoh', 'oohay', 'kooltuo', 'nideknil', 'mooz', 'kcals', 'epirts', 'etiusten', 'otekram', 'reipaz', 'ianepo', 'tpgtahc', 'edualc', 'ciporhtna', 'tolipoc', 'floow', 'qitriaf', 'qitsiurtla', 'elimtseb', '8vonipo', 'ybhsa', 'gnog', 'tibraelc', 'ofnimooz', 'ollopa', 'etirbtneve', 'xebew', '42no', 'yldnelac']]


def test_no_real_company_or_product_names_anywhere_in_the_build():
    for p in text_files():
        if p.name == "test_docs.py":
            continue
        low = p.read_text(encoding="utf-8").lower()
        for w in BANNED:
            assert not re.search(rf"\b{w}\b", low), (p.relative_to(BUILD_DIR), "banned name")


def test_no_first_person_and_no_dashes_in_the_pages_and_generated_text():
    pages = [BUILD_DIR / n for n in ("README.md", "DESIGN.md", "CHANGELOG.md", "config.yaml", "generator_config.yaml", "build.yaml")] + sorted((BUILD_DIR / "reports").glob("*.md"))
    for p in pages:
        low = re.sub(r'"[^"\n]*"', "", p.read_text(encoding="utf-8"))
        assert not re.search(r"\b(I(?!\.)|we|our|us|my|me)\b", low), p.name
        assert "—" not in low and "–" not in low, p.name
    for p in sorted((BUILD_DIR / "inputs").glob("export_*.csv")) + sorted((BUILD_DIR / "out").glob("crm_*.csv")):
        for row in read_csv(p):
            for k in ("question", "body", "title", "company", "job_title"):
                if k in row:
                    assert not re.search(r"\b(I(?!\.)|we|our|us|my|me|We|Our|My)\b", row[k]), (p.name, row[k])


def test_no_tool_that_helped_write_the_code_is_named():
    for p in text_files():
        if p.name == "test_docs.py":
            continue
        low = p.read_text(encoding="utf-8").lower()
        assert "ai assistant" not in low and "co-authored" not in low, p.name


def test_the_changelog_has_one_dated_line_per_change():
    lines = [l for l in (BUILD_DIR / "CHANGELOG.md").read_text(encoding="utf-8").split("\n") if l.startswith("- ")]
    assert len(lines) >= 8 and all(l.startswith("- 2026-12-11: ") for l in lines)
