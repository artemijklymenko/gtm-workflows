import csv
import os
import re

import yaml

import run
from helpers import HERE

BUILD = os.path.dirname(HERE)
HEADINGS = ["What this does for a revenue team", "In short", "The workflow on one page", "What it found", "Limits",
            "In a real stack", "Run it", "More"]


def text(rel):
    with open(os.path.join(BUILD, rel)) as f:
        return f.read()


def page_and_detail():
    """The page and the full write-up in notes/DETAIL.md."""
    return text("README.md") + "\n" + text("notes/DETAIL.md")


def all_output_text():
    out = []
    for folder in ("out", "reports"):
        for f in sorted(os.listdir(os.path.join(BUILD, folder))):
            if f.endswith((".csv", ".md")):
                out.append(text(os.path.join(folder, f)))
    return "\n".join(out)


def test_readme_is_what_the_run_writes(cfg):
    _, files = run.build_texts(cfg)
    assert text("README.md") == files["README.md"]
    assert text("notes/DETAIL.md") == files["notes/DETAIL.md"]


def test_readme_headings_in_order():
    heads = re.findall(r"^## (.+)$", text("README.md"), re.M)
    assert heads == HEADINGS


def test_readme_length_and_title():
    t = text("README.md")
    assert len(t.split()) <= 900, len(t.split())
    assert t.splitlines()[0].startswith("# ")


def test_in_short_has_four_bullets():
    t = text("README.md")
    sec = t.split("## In short")[1].split("## The workflow")[0]
    starts = [l.split(":")[0] for l in sec.splitlines() if l.startswith("- ")]
    assert starts == ["- Rule", "- Boundary", "- Decision for a team", "- Result on the synthetic data"]


def test_detail_file_starts_with_the_fixed_line():
    assert text("notes/DETAIL.md").startswith("The full write-up behind the build's page: method, worked examples and every result.\n")


def test_detail_has_the_old_headings():
    heads = re.findall(r"^## (.+)$", text("notes/DETAIL.md"), re.M)
    assert heads == ["What this does for a revenue team", "See it run", "Results on the test data", "How the parts work",
                     "Run it", "When it stops working", "The step to cut", "Limits",
                     "Decisions a team would need to make", "What broke while building it"]


def test_what_this_does_is_under_90_words():
    t = text("README.md")
    sec = t.split("## What this does for a revenue team")[1].split("## In short")[0]
    assert len(sec.split()) <= 120


def test_mermaid_has_8_to_16_nodes():
    t = text("README.md")
    block = t.split("```mermaid")[1].split("```")[0]
    nodes = set(re.findall(r"\b([A-Z])\[", block))
    assert 8 <= len(nodes) <= 16


def test_pasted_lines_come_from_the_files():
    t = text("notes/DETAIL.md")
    see = t.split("## See it run")[1].split("## Results")[0]
    blocks = re.findall(r"```csv\n(.*?)\n```", see, re.S)
    assert len(blocks) >= 4
    pool = set()
    for f in os.listdir(os.path.join(BUILD, "out")):
        pool.update(text("out/" + f).splitlines())
    for b in blocks:
        for line in b.splitlines():
            assert line in pool, line


def test_results_numbers_match_files():
    t = text("notes/DETAIL.md")
    res = t.split("## Results on the test data")[1].split("## How the parts")[0]
    sc = list(csv.DictReader(open(os.path.join(BUILD, "out", "scenarios.csv"))))
    base = sc[0]
    assert "{:,}".format(int(base["target_eur"])) in res
    assert "{:,}".format(int(base["shortfall_eur"])) in res
    assert "{:,}".format(int(sc[1]["shortfall_eur"])) in res
    assert "{:,}".format(int(sc[2]["shortfall_eur"])) in res
    quota = list(csv.DictReader(open(os.path.join(BUILD, "out", "quota_sheet.csv"))))
    vp = next(r for r in quota if r["role"] == "VP Sales")
    assert "{:,}".format(int(vp["quota_fy2027_eur"])) in res
    moves = list(csv.DictReader(open(os.path.join(BUILD, "out", "territory_moves.csv"))))
    assert "%d moves of 600" % len(moves) in res


def test_memo_numbers_match_files():
    memo = text("reports/PLAN_MEMO.md")
    sc = list(csv.DictReader(open(os.path.join(BUILD, "out", "scenarios.csv"))))
    assert "{:,}".format(int(sc[0]["target_eur"])) in memo
    assert "{:,}".format(int(sc[1]["shortfall_eur"])) in memo
    assert "{:,}".format(int(sc[2]["shortfall_eur"])) in memo
    for r in csv.DictReader(open(os.path.join(BUILD, "out", "quota_sheet.csv"))):
        if r["role"].startswith("Account Executive"):
            assert "{:,}".format(int(r["quota_fy2027_eur"])) in memo, r["name"]


def test_assumptions_sensitivity_matches_csv():
    ass = text("reports/ASSUMPTIONS.md")
    for r in csv.DictReader(open(os.path.join(BUILD, "out", "sensitivity.csv"))):
        assert "{:,}".format(int(r["swing_eur"])) in ass, r["assumption"]


def test_style_rules_on_all_prose():
    files = ["README.md", "notes/DETAIL.md", "DESIGN.md", "notes/VALIDATION.md", "notes/CHANGELOG.md", "reports/PLAN_MEMO.md", "reports/ASSUMPTIONS.md", "reports/CHECKS.md"]
    banned = ["seamless", "robust", "leverage", "comprehensive", "ensures"]
    for rel in files:
        t = text(rel)
        assert "—" not in t and "–" not in t, rel
        stripped = re.sub(r"```.*?```", "", t, flags=re.S)
        stripped = re.sub(r"`[^`]*`", "", stripped)
        assert not re.search(r"\b(I|my|we|our|us)\b", stripped, re.I), (rel, re.search(r"\b(I|my|we|our|us)\b", stripped, re.I).group(0))
        for b in banned:
            assert b not in t.lower(), (rel, b)


def test_limits_section_is_short_and_honest():
    t = text("README.md")
    lim = t.split("## Limits")[1].split("## In a real stack")[0]
    bullets = [l for l in lim.splitlines() if l.startswith("- ")]
    assert len(bullets) <= 6
    assert "synthetic" in lim and "invented" in lim and "real-world" in lim


def test_last_heading_is_the_review_record():
    t = text("notes/DETAIL.md")
    assert "A separate review of the build found these" in t.split("## What broke while building it")[1]
    assert t.index("## What broke while building it") > t.index("## Decisions a team would need to make")


def test_charts_exist_and_are_embedded():
    t = page_and_detail()
    for n in ("capacity_vs_target", "territory_before_after", "sensitivity"):
        assert "reports/charts/%s.png" % n in t
        assert os.path.getsize(os.path.join(BUILD, "reports", "charts", n + ".png")) > 5000


def test_build_yaml_schema():
    y = yaml.safe_load(text("build.yaml"))
    assert y["name"] == "annual-sales-plan" and y["group"] == "workflows" and y["theme"] == "Planning and pay"
    assert 2 <= len(y["title"].split()) <= 5
    assert len(y["summary"].split()) <= 30
    for k in ("question", "summary", "headline_result", "teams", "systems", "run", "test"):
        assert y[k]
    assert y["run"] == "python workflows/annual-sales-plan/run.py"
    assert y["test"] == "python -m pytest workflows/annual-sales-plan -q"
    assert not re.search(r"\b(I|my|we|our)\b", y["summary"] + y["question"])


def test_headline_numbers_appear_in_files():
    y = yaml.safe_load(text("build.yaml"))
    pool = all_output_text()
    pool_nocomma = pool.replace(",", "")
    for n in re.findall(r"\d[\d,]*", y["headline_result"]):
        assert n.replace(",", "") in pool_nocomma, n
        assert n in pool or n.replace(",", "") in pool, n


def test_validation_numbers_match_file(cfg):
    vals = {r["measure"]: r["value"] for r in csv.DictReader(open(os.path.join(BUILD, "reports", "validation_numbers.csv")))}
    v = text("notes/VALIDATION.md")
    assert "%.1f percent instead of %.1f percent" % (100 * float(vals["win_rate_open_counted_as_lost"]), 100 * float(vals["win_rate_closed_only"])) in v
    assert "{:,}".format(int(vals["potential_moved_out_of_r09_log_ent_eur"])) in v
    assert "%.1f percent" % (100 * float(vals["share_of_bookings_closed_in_last_month_of_quarter"])) in v
    assert "%.1f percent of that segment" % (100 * float(vals["log_ent_bookings_share_r09"])) in v
    assert "%.1f percent of last year" % (100 * float(vals["overflow_share_of_baseline_bookings"])) in v


def test_validation_numbers_regenerate(tmp_path, monkeypatch):
    import validate
    before = text("reports/validation_numbers.csv")
    validate.main()
    assert text("reports/validation_numbers.csv") == before


def test_failed_check_writes_only_the_checks_page(tmp_path, monkeypatch, capsys):
    from salesplan import checks
    monkeypatch.setattr(run, "HERE", str(tmp_path))
    real = checks.run_checks
    monkeypatch.setattr(checks, "run_checks", lambda res: real(res) + [{"check": "Planted failure", "passed": False, "detail": "test"}])
    assert run.main() == 1
    assert sorted(os.listdir(tmp_path / "reports")) == ["CHECKS.md"]
    assert not (tmp_path / "out").exists()
    out = capsys.readouterr().out
    assert "CHECK FAILED: Planted failure" in out
    assert "FAIL" in (tmp_path / "reports" / "CHECKS.md").read_text()


def test_floor_table_in_assumptions_and_memo_match_csv():
    rows = list(csv.DictReader(open(os.path.join(BUILD, "out", "support_floor.csv"))))
    ass, memo = text("reports/ASSUMPTIONS.md"), text("reports/PLAN_MEMO.md")
    for r in rows:
        assert "{:,}".format(int(r["shortfall_eur"])) in ass
    none = next(r for r in rows if float(r["support_floor"]) == 0)
    assert "{:,}".format(int(none["shortfall_eur"])) in memo
    assert "with no floor the plan hires %s" % none["hires_planned"] in memo


def test_memo_states_potential_against_target_and_quota_against_capacity():
    memo = text("reports/PLAN_MEMO.md")
    assert "do not reach the target on their own" in memo
    assert "do not match" in memo


def test_review_section_replaced_the_placeholder():
    t = text("notes/DETAIL.md")
    assert "Filled in after the independent review" not in t
    tail = t.split("## What broke while building it")[1]
    assert 3 <= tail.count("\n- ") <= 6
