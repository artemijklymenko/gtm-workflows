import csv
import json
import re
import shutil
from pathlib import Path

import pytest

from agentkit.audit import verify

from knowassist.assistant import Budget
from knowassist.config import BUILD
from knowassist.corpus import DocError
from knowassist.pipeline import read_questions, run_pipeline

PIPELINE_MODULES = ["answer", "assistant", "checks", "config", "corpus", "gaps", "index", "match", "notes", "pipeline", "render", "retrieve", "textutil"]


def quiet(*a):
    pass


def copy_inputs(tmp_path):
    dst = tmp_path / "build"
    shutil.copytree(BUILD / "inputs", dst / "inputs")
    return dst


def small_build(tmp_path, n=20):
    """A copy of the inputs with only the first n questions, so a test that needs its own run stays fast."""
    b = copy_inputs(tmp_path)
    lines = (b / "inputs" / "questions_log.csv").read_text(encoding="utf-8").splitlines()
    (b / "inputs" / "questions_log.csv").write_text("\n".join(lines[:n + 1]) + "\n", encoding="utf-8")
    return b


def read_all(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def test_the_run_summary_adds_up(pipeline_run):
    _, s = pipeline_run
    assert s["questions"] == 300
    assert s["answered"] + s["not_in_documents"] + s["withheld"] + s["routed_to_person"] + s["not_run"] + s["empty"] == 300
    assert s["off_topic"] + s["gap_questions"] == s["not_in_documents"]
    assert s["documents"] == 47 and s["quarantined_documents"] == 0 and s["flagged_lines"] == 1


def test_the_audit_log_verifies_and_has_one_entry_per_question(pipeline_run):
    out, s = pipeline_run
    v = verify(out / "audit.jsonl")
    assert v.ok and s["audit"]["ok"] and v.entries == s["audit"]["entries"]
    events = [json.loads(line) for line in (out / "audit.jsonl").read_text().splitlines()]
    assert sum(1 for e in events if e["event"].startswith("question_")) == 300
    assert {e["subject"] for e in events if e["event"].startswith("question_")} == {f"Q{n:04d}" for n in range(1, 301)}


def test_the_audit_log_records_the_passages_behind_an_answer(pipeline_run):
    out, _ = pipeline_run
    e = next(json.loads(line) for line in (out / "audit.jsonl").read_text().splitlines() if '"question_answered"' in line)
    assert e["details"]["retrieved"] and e["details"]["answer"] and e["details"]["question"]


def test_a_tampered_audit_log_is_found(pipeline_run, tmp_path):
    out, _ = pipeline_run
    lines = (out / "audit.jsonl").read_text().splitlines()
    lines[10] = lines[10].replace("question", "qvestion", 1)
    p = tmp_path / "audit.jsonl"
    p.write_text("\n".join(lines) + "\n")
    assert not verify(p).ok


def test_the_flagged_document_line_is_listed(pipeline_run):
    out, _ = pipeline_run
    rows = list(csv.DictReader(open(out / "flags.csv", encoding="utf-8")))
    assert [r["passage_id"] for r in rows] == ["integration-hr-payroll-files#note-for-automated-readers"]


def test_four_documents_are_marked_superseded(pipeline_run):
    out, _ = pipeline_run
    rows = list(csv.DictReader(open(out / "passages.csv", encoding="utf-8")))
    assert {r["doc_id"] for r in rows if r["status"] == "superseded"} == {"guide-api-v1", "guide-analytics-v1", "guide-shift-swaps-v1", "support-policy-v1"}


def test_a_fresh_run_reproduces_the_committed_outputs_byte_for_byte(pipeline_run):
    out, _ = pipeline_run
    fresh = read_all(out)
    assert fresh and set(fresh) == set(read_all(BUILD / "out"))
    for name, data in fresh.items():
        assert (BUILD / "out" / name).read_bytes() == data, name


def test_the_pipeline_never_reads_the_eval_set_or_the_answer_key():
    for name in PIPELINE_MODULES:
        src = (BUILD / "knowassist" / f"{name}.py").read_text()
        for banned in ("evals/", "cases.yaml", "answer/", "questions_key", "planted_traps", "accuracy"):
            assert banned not in src, (name, banned)
        assert not re.search(r"from \.(accuracy|live_entry|gen_inputs)", src), name


def test_the_pipeline_runs_the_same_with_evals_and_answer_moved_away(cfg, tmp_path, pipeline_run):
    held = []
    try:
        for name in ("evals", "answer"):
            src = BUILD / name
            if src.exists():
                dst = BUILD / f"{name}.moved"
                src.rename(dst)
                held.append((src, dst))
        moved = tmp_path / "moved"
        run_pipeline(cfg, BUILD, moved, say=quiet)
    finally:
        for src, dst in held:
            dst.rename(src)
    assert read_all(pipeline_run[0]) == read_all(moved)


def test_a_broken_document_is_quarantined_and_the_run_goes_on(cfg, tmp_path):
    b = small_build(tmp_path)
    (b / "inputs" / "docs" / "broken.md").write_text("not a document")
    s = run_pipeline(cfg, b, tmp_path / "out", say=quiet)
    assert s["quarantined_documents"] == 1 and s["documents"] == 47 and s["answered"] > 5
    assert "no front matter" in (tmp_path / "out" / "quarantine.csv").read_text()


def test_a_missing_document_folder_is_a_clear_message(cfg, tmp_path):
    b = copy_inputs(tmp_path)
    shutil.rmtree(b / "inputs" / "docs")
    with pytest.raises(DocError, match="document folder not found"):
        run_pipeline(cfg, b, tmp_path / "out", say=quiet)


def test_an_empty_document_folder_is_a_clear_message(cfg, tmp_path):
    b = copy_inputs(tmp_path)
    for f in (b / "inputs" / "docs").glob("*.md"):
        f.unlink()
    with pytest.raises(DocError, match="no documents"):
        run_pipeline(cfg, b, tmp_path / "out", say=quiet)


def test_a_missing_question_log_is_a_clear_message(cfg, tmp_path):
    b = copy_inputs(tmp_path)
    (b / "inputs" / "questions_log.csv").unlink()
    with pytest.raises(DocError, match="question log not found"):
        run_pipeline(cfg, b, tmp_path / "out", say=quiet)


def test_malformed_and_duplicate_question_rows_are_skipped_with_a_reason(tmp_path):
    p = tmp_path / "q.csv"
    p.write_text("q_id,asked_on,question\nQ1,2026-01-01,what is the API rate limit\n,2026-01-02,no id\nQ1,2026-01-03,duplicate\nQ2,2026-01-04\n")
    rows, skipped = read_questions(p)
    assert [r["q_id"] for r in rows] == ["Q1"] and [s[0] for s in skipped] == [3, 4, 5]
    assert "duplicate q_id Q1" in skipped[1][1]


def test_a_question_log_without_the_columns_is_refused(tmp_path):
    p = tmp_path / "q.csv"
    p.write_text("id,text\n1,hello\n")
    with pytest.raises(DocError, match="needs the columns"):
        read_questions(p)


def test_an_empty_question_log_gives_an_empty_run(cfg, tmp_path):
    b = copy_inputs(tmp_path)
    (b / "inputs" / "questions_log.csv").write_text("q_id,asked_on,question\n")
    s = run_pipeline(cfg, b, tmp_path / "out", say=quiet)
    assert s["questions"] == 0 and s["gaps"] == [] and len(s["notes"]) == 3


def test_missing_shared_data_still_writes_the_note_and_says_why(cfg, tmp_path):
    bad = dict(cfg, data_dir="nowhere/at/all")
    s = run_pipeline(bad, small_build(tmp_path), tmp_path / "out", say=quiet)
    assert len(s["notes"]) == 3 and "shared data file not found" in s["notes"][0]["body_md"]
    assert "Matching was skipped" in s["notes"][0]["body_md"]


def test_a_week_with_no_changes_writes_no_note(cfg, tmp_path):
    seen = []
    quiet_cfg = dict(cfg, notes=dict(cfg["notes"], weeks=["2026-03-23"]))
    s = run_pipeline(quiet_cfg, small_build(tmp_path), tmp_path / "out", say=seen.append)
    assert s["notes"] == [] and seen == ["no changes in the week of 2026-03-23, no note written"]
    assert len(s["approvals"]) == 1


def test_the_budget_cap_leaves_the_rest_not_run_and_still_writes_reports(cfg, tmp_path):
    s = run_pipeline(cfg, small_build(tmp_path, 30), tmp_path / "out", budget=Budget(10, 10**6), say=quiet)
    assert s["not_run"] == 20 and s["answered"] + s["not_in_documents"] + s["withheld"] == 10
    assert (tmp_path / "out" / "answers.csv").is_file() and verify(tmp_path / "out" / "audit.jsonl").ok
    assert all("call cap" in i["problems"][0] for n in s["notes"] for i in n["items"] if i["problems"])


def test_a_failing_model_step_routes_every_question_to_a_person(cfg, tmp_path):
    from agentkit.model import BaselineClient
    client = BaselineClient({"answer": lambda p: {"x": 1}, "write_note": lambda p: {"x": 1}})
    s = run_pipeline(cfg, small_build(tmp_path), tmp_path / "out", client=client, say=quiet)
    assert s["routed_to_person"] == 20 and s["answered"] == 0
    assert all(i["problems"] for n in s["notes"] for i in n["items"])


def test_answers_csv_has_a_row_per_question(pipeline_run):
    out, _ = pipeline_run
    rows = list(csv.DictReader(open(out / "answers.csv", encoding="utf-8")))
    assert len(rows) == 300 and rows[0]["q_id"] == "Q0001"
    assert all(r["status"] in {"answered", "not_in_documents", "withheld", "routed_to_person", "not_run", "empty"} for r in rows)
