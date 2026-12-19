"""The README, the reports and the writing rules, checked against the files the run wrote."""
import json
import re

import yaml
from leadqual.common import BUILD

README = (BUILD / "README.md").read_text(encoding="utf-8")
DETAIL = (BUILD / "notes/DETAIL.md").read_text(encoding="utf-8")
BOTH = README + "\n" + DETAIL   # the short page and the full write-up


def section(title, text=None):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", DETAIL if text == "detail" else README, re.S | re.M)
    assert m, title
    return m.group(1)


def run_text():
    parts = []
    for folder in ("out", "reports"):
        for p in sorted((BUILD / folder).glob("*")):
            if p.suffix in (".md", ".csv", ".jsonl", ".json"):
                parts.append(p.read_text(encoding="utf-8"))
    parts.append((BUILD / "notes/VALIDATION.md").read_text(encoding="utf-8"))
    parts.append((BUILD / "inputs" / "leads.jsonl").read_text(encoding="utf-8"))
    return "\n".join(parts)


def test_the_page_has_at_most_900_words_and_the_nine_headings_in_order():
    assert len(README.split()) <= 900
    assert README.splitlines()[0].startswith("# ")
    assert re.findall(r"^## (.+)$", README, re.M) == ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits", "In a real stack", "Run it", "More"]
    assert DETAIL.startswith("The full write-up behind the build's page: method, worked examples and every result.")


def test_the_detail_has_the_twelve_sections_in_order_and_the_model_table():
    heads = re.findall(r"^## (.+)$", DETAIL, re.M)
    assert heads == ["What this does for a revenue team", "In short", "The workflow on one page", "See it run", "Results on the test data", "Where the model is used, and where it is not",
                     "How the parts work", "Run it", "When it stops working", "The step to cut", "Limits", "Decisions a team would need to make", "What broke while building it"]


def test_section_12_is_filled_in_with_three_to_six_bullets():
    body = section("What broke while building it", "detail")
    assert "Filled in after" not in body and 3 <= len(re.findall(r"^- ", body, re.M)) <= 6


def test_the_intro_is_short_and_the_limits_say_what_they_must():
    assert len(section("What this does for a revenue team").split()) <= 90
    limits = section("Limits")
    assert len(re.findall(r"^- ", limits, re.M)) <= 6
    low = limits.lower()
    assert "synthetic" in low and "invented" in low and "no live model run" in low and "not model scores" in low
    assert "rules baseline" in section("In short") and "no live model run" in section("In short").lower()


def test_the_readme_says_once_that_the_live_run_is_wired_and_not_run():
    assert BOTH.count("is wired through `live/live_config.yaml` and has not been run") == 2 and README.count("is wired through `live/live_config.yaml` and has not been run") == 1


def test_every_number_in_the_results_is_in_a_file_the_run_wrote():
    text = run_text()
    results = section("Results on the test data", "detail") + section("The step to cut", "detail")
    results = re.sub(r"!\[.*?\]\(.*?\)", "", results)
    numbers = set(re.findall(r"\d[\d,]*(?:\.\d+)?%?", results))
    assert len(numbers) >= 12
    missing = sorted(n for n in numbers if n not in text)
    assert not missing, missing


def test_the_headline_numbers_are_in_a_file_the_run_wrote():
    head = yaml.safe_load((BUILD / "build.yaml").read_text(encoding="utf-8"))["headline_result"]
    assert head != "PENDING"
    numbers = re.findall(r"\d[\d,]*(?:\.\d+)?%?", head)
    heads = json.loads((BUILD / "reports" / "headline.json").read_text())
    assert head == heads["sentence"]
    text = run_text()
    assert numbers and all(n in text for n in numbers)


def test_pasted_lines_in_see_it_run_are_real_lines_from_the_files():
    text = run_text()
    blocks = re.findall(r"```\n(.*?)```", section("See it run", "detail"), re.S)
    lines = [ln for b in blocks for ln in b.splitlines() if ln.strip()]
    assert len(lines) >= 4
    for ln in lines:
        assert ln.strip().rstrip(",") in text or ln.strip() in text, ln[:80]


def test_the_charts_the_readme_embeds_exist():
    for path in re.findall(r"!\[.*?\]\((.*?)\)", DETAIL):
        assert (BUILD / "notes" / path).is_file(), path
    assert len(list((BUILD / "reports" / "charts").glob("*.png"))) == 3


def test_the_three_reports_and_the_prompts_readme_exist():
    for p in ("reports/LEAD_FLOW.md", "reports/EVALS.md", "notes/VALIDATION.md", "prompts/README.md", "notes/CHANGELOG.md", "DESIGN.md"):
        assert (BUILD / p).is_file(), p


def test_build_yaml_has_the_required_fields():
    b = yaml.safe_load((BUILD / "build.yaml").read_text(encoding="utf-8"))
    assert b["group"] == "agents" and b["theme"] == "Leads and pipeline" and b["ai_step"] is True
    assert b["run"] == "python agents/inbound-lead-qualification/run.py"


DOCS = ["README.md", "notes/DETAIL.md", "DESIGN.md", "notes/CHANGELOG.md", "prompts/README.md", "reports/LEAD_FLOW.md", "notes/VALIDATION.md"]
FIRST_PERSON = re.compile(r"(?<![\w`])(I|I'm|I've|I'll|my|mine|me|we|we're|our|ours|us)(?![\w`])")


def test_no_document_is_written_in_the_first_person():
    for name in DOCS:
        text = re.sub(r"```.*?```", "", (BUILD / name).read_text(encoding="utf-8"), flags=re.S)
        text = re.sub(r"`[^`]*`", "", text)
        hits = [m.group(0) for m in FIRST_PERSON.finditer(text)]
        assert not hits, (name, hits[:3])


def test_no_em_or_en_dashes_in_the_documents():
    for name in DOCS + ["reports/EVALS.md"]:
        assert "—" not in (BUILD / name).read_text(encoding="utf-8") and "–" not in (BUILD / name).read_text(encoding="utf-8"), name


def test_every_address_in_the_inputs_uses_a_reserved_example_domain():
    for line in (BUILD / "inputs" / "leads.jsonl").read_text(encoding="utf-8").splitlines():
        for addr in re.findall(r"[\w.+-]+@([\w.-]+)", line):
            assert addr.endswith(".example"), addr


def test_the_discard_digest_lists_every_discarded_lead():
    digest = (BUILD / "out" / "discard_digest.md").read_text(encoding="utf-8")
    total = int(re.search(r"Total discarded: (\d+)", digest).group(1))
    rows = [ln for ln in (BUILD / "out" / "decisions.csv").read_text(encoding="utf-8").splitlines() if ",discard," in ln]
    assert total == len(rows) == json.loads((BUILD / "reports" / "headline.json").read_text())["discarded"]


def test_simulated_timings_are_worded_as_properties_of_the_simulation():
    flow = (BUILD / "reports" / "LEAD_FLOW.md").read_text(encoding="utf-8")
    assert "property of the simulation" in flow and "not a measured latency" in flow
    results = section("Results on the test data", "detail")
    assert "In the simulation" in results and "not a measurement" in results
    assert "in the simulation" in yaml.safe_load((BUILD / "build.yaml").read_text(encoding="utf-8"))["headline_result"]


def test_the_readme_states_the_fail_safe_its_price_the_tripwire_the_wrapper_and_the_tier():
    low = BOTH.lower()
    assert "tripwire, not the protection" in low
    assert "thin subclasses of the kit's audit log and approval queue" in low
    assert "dismiss guard rescued" in low and "also reached an sdr or ae" in low and "not a guarantee" in low
    assert "risk tier" in low and "medium" in low
    val = (BUILD / "notes/VALIDATION.md").read_text(encoding="utf-8")
    assert "## Why no buyer is lost, and what it costs" in val
    m = re.search(r"read (\d+) of 212 buying leads as something else and each still reached a person.*?rescued (\d+)\. The price is that (\d+) of (\d+) non-buying leads \(([\d.]+%)\)", DETAIL)
    assert m
    for n in m.groups():
        assert n in val


def test_the_in_short_section_exists_and_is_at_most_ten_lines():
    import re as _re
    m = _re.search(r"^## In short\n(.*?)(?=^## )", README, _re.S | _re.M)
    assert m, "the README needs an 'In short' section"
    lines = [l for l in m.group(1).splitlines() if l.strip()]
    assert 3 <= len(lines) <= 10 and all(l.startswith("- ") for l in lines)
    low = m.group(1).lower()
    assert "rule:" in low and "boundary:" in low and "decision" in low and "result on the synthetic data" in low
    assert README.index("## What this does for a revenue team") < README.index("## In short") < README.index("## The workflow on one page")


def test_what_it_found_numbers_are_in_the_detail_or_a_file_the_run_wrote():
    part = section("What it found")
    assert 1 <= len(re.findall(r"^- ", part, re.M)) <= 6
    text = run_text() + DETAIL
    missing = sorted(n for n in set(re.findall(r"\d[\d,]*(?:\.\d+)?%?", part)) if n not in text)
    assert not missing, missing
    assert "not a guarantee" in part and "not a measurement" in part
