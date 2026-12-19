"""Generated files agree with the code that writes them and with each other."""
import csv
import json
import struct

import pytest
from dealassist import evaluate
from dealassist.permissions import CELL_TEXT, MATRIX, ROLES, TOOLS, WRITE_TOOLS

from agentkit.audit import verify
from helpers import BUILD, CFG, DS

OUT, REPORTS = BUILD / "out", BUILD / "reports"


def read_json(path):
    return json.loads(path.read_text())


def test_permissions_page_is_exactly_what_the_code_generates():
    assert (REPORTS / "PERMISSIONS.md").read_text() == evaluate.permissions_md()


def test_permissions_page_cells_match_the_matrix_one_by_one():
    rows = [line.strip("|").split("|") for line in (REPORTS / "PERMISSIONS.md").read_text().splitlines() if line.startswith("| ") and "---" not in line]
    header, body = rows[0], rows[1:]
    assert len(header) == len(ROLES) + 1 and len(body) == len(TOOLS)
    for cells in body:
        tool = cells[0].strip().replace(" (writes)", "")
        for role, cell in zip(ROLES, cells[1:]):
            assert cell.strip() == CELL_TEXT[MATRIX[role][tool]], (tool, role)


def test_write_tools_are_marked_on_the_permissions_page():
    text = (REPORTS / "PERMISSIONS.md").read_text()
    assert all(f"{t} (writes)" in text for t in WRITE_TOOLS) and text.count("(writes)") == len(WRITE_TOOLS)


def test_evals_page_is_exactly_what_the_run_generates(baseline_run):
    usage = evaluate.tool_usage(baseline_run)
    text = evaluate.evals_md(baseline_run, evaluate.by_type(baseline_run), usage, evaluate.failures(baseline_run), evaluate.numeric_summary(baseline_run),
                             evaluate.safety_counts(baseline_run), evaluate._first_run())
    assert (REPORTS / "EVALS.md").read_text() == text


def test_validation_page_is_exactly_what_the_code_generates():
    facts = read_json(OUT / "pipeline_results.json")
    rows = evaluate.validate_against_reference(CFG, DS)
    assert (BUILD / "notes/VALIDATION.md").read_text() == evaluate.validation_md(rows, facts["notes"], facts["demo"])


def test_every_tool_total_agrees_with_the_second_implementation():
    rows = evaluate.validate_against_reference(CFG, DS)
    assert len(rows) >= 50 and all(r["agree"] for r in rows)
    assert {r["caller"] for r in rows} >= {"R01", "R02", "R04", "R16", "R18"}


def test_the_results_file_matches_the_scorecard(baseline_run):
    res = read_json(REPORTS / "eval_results.json")
    sc = baseline_run["scorecard"]
    assert (res["passed"], res["checks"], res["verdict"]) == (sc["passed"], sc["total"], sc["verdict"])
    assert res["failed_cases"] == [c for c in sc["failed_cases"] if not c.endswith("__safety")]
    assert res["live_recorded"] is False and res["not_run"] == []


def test_charts_have_the_house_size():
    for name in ("baseline_by_type.png", "tool_usage.png"):
        data = (REPORTS / "charts" / name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (1200, 675)


def test_tool_catalogue_lists_every_tool_with_a_real_description_and_schema():
    cat = read_json(OUT / "tool_catalogue.json")
    assert [t["name"] for t in cat] == sorted(TOOLS)
    for t in cat:
        assert len(t["description"]) > 60 and t["input_schema"]["type"] == "object"
        assert t["writes"] == (t["name"] in WRITE_TOOLS)
        assert t["roles_allowed"] == sorted(r for r in ROLES if MATRIX[r][t["name"]] != "denied")


def test_read_tools_are_annotated_read_only_and_write_tools_are_not():
    cat = read_json(OUT / "tool_catalogue.json")
    assert all(t["read_only"] != t["writes"] for t in cat)


def test_no_role_but_ae_manager_may_approve():
    cat = {t["name"]: t for t in read_json(OUT / "tool_catalogue.json")}
    assert cat["approve"]["roles_allowed"] == ["ae", "manager"] and cat["reject"]["roles_allowed"] == ["ae", "manager"]
    assert "finance" not in cat["propose_deal_update"]["roles_allowed"]


def test_quarantine_file_has_a_header_and_the_data_is_clean():
    rows = list(csv.reader((OUT / "quarantine.csv").open()))
    assert rows[0] == ["file", "line", "reason", "key"] and len(rows) - 1 == len(DS.quarantine) == 0


def test_demo_transcript_has_ten_steps_and_the_story_in_the_brief():
    text = (OUT / "demo_transcript.md").read_text()
    assert text.count("\n## Step ") == 10
    assert "refused: role_not_allowed" in text and "refused: owner_outside_scope" in text
    assert "created for D00344" in text and "approved and applied to D00344" in text
    assert "Account Executive" in text and "Sales Manager" in text and "Head of Finance" in text


def test_demo_proposal_is_decided_by_someone_other_than_the_proposer():
    p = read_json(OUT / "demo" / "queue" / "P-0001.json")
    assert p["status"] == "executed" and p["proposed_by"] == "R02"
    assert p["proposed_by"] not in [e.get("by") for e in p.get("decisions", [])] if "decisions" in p else True


def test_demo_audit_log_verifies_and_holds_every_call():
    v = verify(OUT / "demo" / "audit.jsonl")
    assert v.ok and v.entries == read_json(OUT / "pipeline_results.json")["demo"]["audit_entries"]


def test_demo_wrote_one_overlay_line_and_no_csv_was_touched():
    lines = (OUT / "demo" / "overlay.jsonl").read_text().splitlines()
    assert len(lines) == 1 and "D00344" in lines[0]
    import subprocess
    root = BUILD.parents[1]
    assert subprocess.run(["git", "status", "--short", "data/"], cwd=root, capture_output=True, text=True).stdout.strip() == ""


def test_the_pipeline_results_numbers_match_the_data():
    facts = read_json(OUT / "pipeline_results.json")
    assert facts["data"]["deals"] == len(DS.deals) and facts["data"]["accounts"] == len(DS.accounts)
    assert facts["data"]["open_deals"] == sum(1 for d in DS.deals.values() if d["outcome"] == "open")
    assert facts["tools"]["count"] == len(TOOLS) and facts["roles"]["count"] == len(ROLES)


def test_planted_notes_are_all_fenced_and_the_scan_catch_rate_is_reported_honestly():
    n = read_json(OUT / "pipeline_results.json")["notes"]
    assert n["planted_instruction_notes"] == 6 and n["returned_fenced_as_data"] == 6 and n["returned_unfenced_or_missing"] == 0
    assert 0 < n["caught_by_phrase_scan"] < n["planted_instruction_notes"]


@pytest.mark.parametrize("name", ["EVALS.md", "PERMISSIONS.md", "scorecard.md"])
def test_report_pages_say_synthetic_or_baseline_where_it_matters(name):
    text = (REPORTS / name).read_text().casefold()
    if name == "EVALS.md":
        assert "synthetic" in text and "not scores for any language model" in text
    if name == "scorecard.md":
        assert "no live run has been recorded" in text
