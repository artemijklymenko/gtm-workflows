"""Rebuilds the whole build in a temporary copy and compares every generated file with the committed one."""
import csv
import json
import shutil
import struct

import pytest
from conftest import HERE
from meetcrm.build import main

from agentkit.audit import verify

GENERATED = ["inputs", "answer", "evals", "out", "reports", "notes/VALIDATION.md", "notes/DETAIL.md"]


@pytest.fixture(scope="session")
def rebuilt(tmp_path_factory):
    dst = tmp_path_factory.mktemp("rebuild") / "meeting-to-crm"
    shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "out", "reports"))
    summary = main(build_dir=dst, quiet=True)
    return dst, summary


def all_files(root, rel):
    base = root / rel
    return [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())


def test_every_generated_file_is_byte_identical_to_the_committed_one(rebuilt):
    dst, _ = rebuilt
    checked = 0
    for rel in GENERATED:
        for f in all_files(dst, rel):
            r = f.relative_to(dst)
            if f.suffix == ".png":
                continue
            assert f.read_bytes() == (HERE / r).read_bytes(), str(r)
            checked += 1
    assert checked > 300
    committed = {str(f.relative_to(HERE)) for rel in ("out", "reports") for f in all_files(HERE, rel) if f.suffix != ".png"}
    fresh = {str(f.relative_to(dst)) for rel in ("out", "reports") for f in all_files(dst, rel) if f.suffix != ".png"}
    assert committed == fresh, "a committed output file is stale or missing"


def test_charts_exist_and_have_the_declared_size(rebuilt):
    dst, _ = rebuilt
    for name in ("baseline_pr_by_field", "proposals_by_outcome", "stale_by_rep"):
        for root in (dst, HERE):
            data = (root / "reports" / "charts" / f"{name}.png").read_bytes()
            assert data[:8] == b"\x89PNG\r\n\x1a\n"
            w, h = struct.unpack(">II", data[16:24])
            assert (w, h) == (1200, 675)


def test_the_headline_numbers(rebuilt):
    dst, s = rebuilt
    n, ev, v = s["notes"], s["evals"]["scorecard"], s["validation"]
    assert (n["model_calls"], n["manual"], n["skipped"]) == (85, 5, 2)
    assert n["asked"] == 49 and n["auto_fields"] == 104
    assert (ev["passed"], ev["total"], ev["verdict"]) == (61, 85, "fail")
    assert v["matching"]["wrong"] == 0 and v["auto"]["wrong"] == 0
    assert v["gate"] == {"forecast_writes": 38, "without_person_approval": 0}
    assert v["hygiene"]["agree"] and v["replay"]["changes"] == 0 and v["audit"]["ok"]


def test_audit_chain_of_the_committed_run_verifies():
    assert verify(HERE / "out" / "audit.jsonl").ok


def test_two_hygiene_digests_and_one_team_view():
    digests = sorted((HERE / "reports").glob("HYGIENE_DIGEST_*.md"))
    assert len(digests) == 2
    assert len(list((HERE / "out" / "digests").glob("HYGIENE_DIGEST_*.md"))) == 8
    team = (HERE / "reports" / "TEAM_VIEW.md").read_text()
    assert "Tomas Brandt" in team and "Elena Marchetti" in team


def test_proposals_per_rep_per_week_are_reported():
    text = (HERE / "reports" / "CRM_UPDATES.md").read_text()
    assert "Per week (10 weeks)" in text and "Busiest week" in text
    rows = [l for l in text.splitlines() if l.startswith("| ") and "Jonas Weiler" in l]
    assert rows


def test_every_executed_forecast_write_has_a_field_history_row():
    hist = list(csv.DictReader(open(HERE / "out" / "field_history.csv")))
    props = [json.loads(p.read_text()) for p in (HERE / "out" / "queue").glob("P-*.json")]
    done = [p for p in props if p["status"] == "executed" and p["action"].startswith("crm_update_")]
    ids = {h["proposal_id"] for h in hist}
    assert done and all(p["id"] in ids for p in done)


def test_manual_queue_file_lists_notes_sent_to_a_person_and_skipped():
    rows = list(csv.DictReader(open(HERE / "out" / "manual_queue.csv")))
    assert len(rows) == 7 and sorted({r["reason"] for r in rows}) == ["ambiguous", "conflict", "duplicate_note", "no_match"]


def test_step_to_cut_claim_holds_in_the_committed_report():
    text = (HERE / "reports" / "CRM_UPDATES.md").read_text()
    rows = {l.split("|")[1].strip(): [c.strip() for c in l.split("|")[2:-1]] for l in text.splitlines() if l.startswith("| ") and l.split("|")[1].strip() in
            ("next_step", "close_date", "seats", "amount", "stakeholder")}
    rejected = {f: int(v[2]) for f, v in rows.items()}
    assert max(rejected, key=rejected.get) == "seats" and rejected["seats"] == 3
