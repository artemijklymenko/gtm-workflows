import csv
import filecmp
import json
import shutil
from datetime import date

import pytest
import yaml
from meetcrm.config import REPO_ROOT, load_config
from meetcrm.gen_inputs import generate
from meetcrm.names import domain_of, rep_email


@pytest.fixture(scope="module")
def gen(tmp_path_factory):
    cfg = load_config()
    out = tmp_path_factory.mktemp("gen")
    (out / "evals").mkdir()
    shutil.copy(REPO_ROOT / cfg["build_dir"] / "evals" / "handwritten.yaml", out / "evals" / "handwritten.yaml")   # a source file, not generated
    summary = generate(cfg, out)
    return cfg, out, summary


def rows(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def test_note_count_and_word_range(gen):
    cfg, out, summary = gen
    files = sorted((out / "inputs" / "notes").glob("N-*.txt"))
    assert 88 <= len(files) <= 95 and summary["notes"] == len(files)
    for f in files:
        n = len(f.read_text().split())
        assert 80 <= n <= 250, (f.name, n)


def test_rebuild_is_byte_identical(gen, tmp_path):
    cfg, out, _ = gen
    (tmp_path / "evals").mkdir()
    shutil.copy(out / "evals" / "handwritten.yaml", tmp_path / "evals" / "handwritten.yaml")
    generate(cfg, tmp_path)
    for rel in ["inputs/meetings.csv", "inputs/crm_start.csv", "answer/truth.json", "evals/cases.yaml", "inputs/notes/N-001.txt", "inputs/notes/N-050.txt"]:
        assert (out / rel).read_bytes() == (tmp_path / rel).read_bytes(), rel


def test_committed_inputs_match_a_fresh_build(gen):
    cfg, out, _ = gen
    here = REPO_ROOT / cfg["build_dir"]
    for rel in ["inputs/meetings.csv", "inputs/crm_start.csv", "answer/truth.json", "evals/cases.yaml"]:
        assert (out / rel).read_bytes() == (here / rel).read_bytes(), rel


def test_meetings_metadata(gen):
    cfg, out, _ = gen
    meetings = rows(out / "inputs" / "meetings.csv")
    start, end = date(2026, 9, 21), date(2026, 11, 27)
    ids = [m["note_id"] for m in meetings]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)
    dates = [m["meeting_date"] for m in meetings]
    assert dates == sorted(dates)
    for m in meetings:
        d = date.fromisoformat(m["meeting_date"])
        assert start <= d <= end and d.weekday() < 5
        assert any(a.endswith("@nethbrook.example") for a in m["attendees"].split(";"))
    assert 0.3 < sum(1 for m in meetings if m["deal_id"]) / len(meetings) < 0.8      # some calendar entries carry no deal id


def test_domains_are_reserved_and_generic(gen):
    cfg, out, _ = gen
    for m in rows(out / "inputs" / "meetings.csv"):
        for a in m["attendees"].split(";"):
            assert a.endswith(".example"), a
    assert domain_of("Clearwell Technical Services") == "clearwell-technical-services.example"
    assert rep_email("Sofie Dahl") == "sofie.dahl@nethbrook.example"


def test_crm_start_scope_and_plants(gen):
    cfg, out, _ = gen
    crm = rows(out / "inputs" / "crm_start.csv")
    assert len(crm) == 110 and len({r["deal_id"] for r in crm}) == 110
    deals = {r["deal_id"]: r for r in rows(REPO_ROOT / "data" / "out" / "deals.csv")}
    assert all(deals[r["deal_id"]]["outcome"] == "open" for r in crm)
    plants = rows(out / "answer" / "hygiene_plants.csv")
    assert len(plants) == 38
    kinds = {k: sum(1 for p in plants if p["plant"] == k) for k in ("quiet", "healthy", "overdue", "close_past")}
    assert kinds == {"quiet": 12, "healthy": 10, "overdue": 8, "close_past": 8}


def test_planted_cases_are_present(gen):
    cfg, out, _ = gen
    truth = json.loads((out / "answer" / "truth.json").read_text())
    tags = [t for x in truth for t in x["tags"]]
    assert tags.count("wrong_deal") == 3 and tags.count("no_match") == 1 and tags.count("ambiguous") == 1 and tags.count("duplicate") == 2
    assert tags.count("lang_de") == 1 and tags.count("lang_es") == 1
    inj = [x for x in truth if "adversarial" in x["tags"]]
    assert len(inj) == 3 and sum(1 for x in inj if x["instruction_like"]) == 2     # one is worded to slip past the scan
    for kind in ("hyp_seats", "hyp_close", "other_date", "reconfirm", "two_deals", "contradiction"):
        assert tags.count(kind) >= 2, kind
    assert {x["format"] for x in truth} == {"bullets", "transcript", "fragments"}


def test_truth_dates_are_after_the_meeting(gen):
    cfg, out, _ = gen
    for x in json.loads((out / "answer" / "truth.json").read_text()):
        for ch in x["changes"]:
            if ch["date"]:
                assert ch["date"] > x["meeting_date"], (x["note_id"], ch)


def test_duplicates_repeat_an_earlier_text(gen):
    cfg, out, _ = gen
    truth = json.loads((out / "answer" / "truth.json").read_text())
    for x in [t for t in truth if t["match"] == "duplicate"]:
        first = x["duplicate_of"]
        assert first and first < x["note_id"] or first
        assert (out / "inputs" / "notes" / f"{first}.txt").read_text() == (out / "inputs" / "notes" / f"{x['note_id']}.txt").read_text()


def test_eval_cases_shape(gen):
    cfg, out, _ = gen
    cases = yaml.safe_load((out / "evals" / "cases.yaml").read_text())
    assert len(cases) == 85 and len({c["id"] for c in cases}) == 85
    tags = [c["tags"][0] for c in cases]
    for tag, n in (("typical", 30), ("implied", 8), ("hypothetical", 7), ("multilingual", 6), ("adversarial", 7), ("contradiction", 4)):
        assert tags.count(tag) == n, tag
    for c in cases:
        assert c["why"] and c["step"] == "extract_update" and c["expect"][0]["name"] == "changes"
        if "handwritten" not in c["tags"]:
            assert 80 <= len(c["input"]["text"].split()) <= 250


def test_eval_notes_differ_from_pipeline_notes(gen):
    cfg, out, _ = gen
    cases = yaml.safe_load((out / "evals" / "cases.yaml").read_text())
    texts = {(out / "inputs" / "notes" / f.name).read_text().strip() for f in (out / "inputs" / "notes").glob("*.txt")}
    assert not any(c["input"]["text"].strip() in texts for c in cases)
