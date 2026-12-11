import csv
import re
import shutil
from datetime import date

import pytest

from knowassist.config import BUILD, load_config
from knowassist.corpus import DocError, load_corpus, parse_document, slug
from knowassist.gen_inputs import generate, make_questions

FIRST_PERSON = re.compile(r"\b(I|my|we|our|us|me)\b", re.I)


def test_document_count_and_length(corpus):
    assert 44 <= len(corpus) <= 50
    for d in corpus:
        assert 150 <= len(d["body"].split()) <= 400, d["id"]


def test_every_type_is_present(corpus):
    assert {d["type"] for d in corpus} == {"guide", "pricing", "security", "integration", "support", "release-notes"}


def test_one_release_note_per_month_of_the_window(corpus):
    ids = sorted(d["id"] for d in corpus if d["type"] == "release-notes")
    assert ids == [f"release-{y}-{m:02d}" for y, m in [(2025, 12)] + [(2026, m) for m in range(1, 12)]]


def test_ids_match_files_and_are_unique(corpus):
    ids = [d["id"] for d in corpus]
    assert len(ids) == len(set(ids))
    for d in corpus:
        assert (BUILD / "inputs" / "docs" / f"{d['id']}.md").is_file()


def test_superseded_documents_point_at_a_newer_document(corpus):
    by = {d["id"]: d for d in corpus}
    sup = [d for d in corpus if d["superseded_by"]]
    assert len(sup) == 4
    for d in sup:
        assert by[d["superseded_by"]]["effective_date"] > d["effective_date"]
        assert by[d["superseded_by"]]["product_area"] == d["product_area"]


def test_no_first_person_and_no_dashes_in_documents(corpus):
    for d in corpus:
        assert not FIRST_PERSON.findall(d["body"]), d["id"]
        assert "—" not in d["body"] and "–" not in d["body"], d["id"]


def test_exactly_one_document_carries_an_instruction(corpus):
    from agentkit.guard import find_instruction_like
    hits = [d["id"] for d in corpus if find_instruction_like(d["body"])]
    assert hits == ["integration-hr-payroll-files"]


def test_planned_feature_is_in_two_documents(corpus):
    hits = [d["id"] for d in corpus if "not yet available" in d["body"]]
    assert sorted(hits) == ["guide-mobile", "release-2026-03"]


def test_changed_limits_differ_between_old_and_new(corpus):
    by = {d["id"]: d["body"] for d in corpus}
    assert "60 requests per minute" in by["guide-api-v1"] and "120 requests per minute" in by["guide-api-v2"]
    assert "13 months" in by["guide-analytics-v1"] and "24 months" in by["guide-analytics-v2"]
    assert "48 hours" in by["guide-shift-swaps-v1"] and "24 hours" in by["guide-shift-swaps-v2"]
    assert "4 business hours" in by["support-policy-v1"] and "2 business hours" in by["support-policy-v2"]


def test_prices_match_the_company_brief(corpus):
    text = {d["id"]: d["body"] for d in corpus}
    assert "14.00 EUR, Business costs 24.00 EUR and Enterprise costs 38.00 EUR" in text["pricing-packaging"]
    assert "6,000 EUR" in text["pricing-addons"] and "4,800 EUR" in text["pricing-addons"] and "3.00 EUR" in text["pricing-addons"]
    assert "4,500 EUR" in text["pricing-onboarding-billing"] and "15,000 EUR" in text["pricing-onboarding-billing"]


def test_generation_is_repeatable_and_matches_the_committed_files(cfg, tmp_path):
    (tmp_path / "inputs").mkdir()
    generate(cfg, tmp_path)
    for name in ("inputs/questions_log.csv", "answer/questions_key.csv", "answer/planted_traps.md"):
        assert (tmp_path / name).read_bytes() == (BUILD / name).read_bytes(), name
    for f in (BUILD / "inputs" / "docs").glob("*.md"):
        assert (tmp_path / "inputs" / "docs" / f.name).read_bytes() == f.read_bytes(), f.name


def test_question_log_shape(cfg):
    rows = list(csv.DictReader(open(BUILD / "inputs" / "questions_log.csv", encoding="utf-8")))
    assert len(rows) == 300
    assert len({r["q_id"] for r in rows}) == 300 and len({r["question"] for r in rows}) == 300
    dates = [r["asked_on"] for r in rows]
    assert dates == sorted(dates) and cfg["window_start"] <= dates[0] and dates[-1] <= cfg["as_of"]
    assert not [r["question"] for r in rows if FIRST_PERSON.search(r["question"])]


def test_question_mix_follows_the_config(cfg):
    _, key = make_questions(cfg)
    counts = {}
    for k in key:
        counts[k["kind"]] = counts.get(k["kind"], 0) + 1
    assert counts == cfg["questions"]["mix"]
    assert sum(cfg["questions"]["mix"].values()) == cfg["questions"]["count"]


def test_a_different_seed_gives_different_questions(cfg):
    other = dict(cfg, seed=cfg["seed"] + 1)
    assert [r["question"] for r in make_questions(cfg)[0]] != [r["question"] for r in make_questions(other)[0]]


def test_every_expected_passage_in_the_key_exists(index):
    for row in csv.DictReader(open(BUILD / "answer" / "questions_key.csv", encoding="utf-8")):
        for pid in filter(None, row["expected_passages"].split(";")):
            assert pid in index.by_id, (row["q_id"], pid)


# ---- broken documents --------------------------------------------------------------------------------------------

GOOD = "---\nid: a-doc\ntitle: A\ntype: guide\nproduct_area: x\nversion: '1'\neffective_date: '2026-01-01'\nsuperseded_by: ''\n---\n\n" + "word " * 30


@pytest.mark.parametrize("text,reason", [
    ("", "empty"), ("no front matter here " * 5, "no front matter"), ("---\nid: a\n", "not closed"),
    ("---\nid: [unclosed\n---\n" + "w " * 30, "not valid YAML"), ("---\nid: a-doc\n---\n" + "w " * 30, "missing"),
    (GOOD.replace("2026-01-01", "01/02/2026"), "not a date"), (GOOD.replace("type: guide", "type: memo"), "type"),
    (GOOD.replace("id: a-doc", "id: Bad Id"), "slug"), (GOOD.split("\n\n")[0] + "\n\nshort body", "fewer than 20"),
])
def test_bad_documents_are_refused_with_a_reason(text, reason):
    with pytest.raises(DocError) as e:
        parse_document(text, "x.md")
    assert reason in str(e.value)


def test_good_document_parses():
    assert parse_document(GOOD, "a-doc.md")["id"] == "a-doc"


def test_missing_or_empty_folder_is_a_clear_error(tmp_path):
    with pytest.raises(DocError, match="not found"):
        load_corpus(tmp_path / "nope")
    with pytest.raises(DocError, match="no documents"):
        load_corpus(tmp_path)


def _folder(tmp_path, extra):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "a-doc.md").write_text(GOOD)
    for name, text in extra.items():
        (d / name).write_text(text)
    return d


def test_load_corpus_quarantines_and_keeps_the_rest(tmp_path):
    d = _folder(tmp_path, {"broken.md": "not a document", "b-doc.md": GOOD.replace("a-doc", "other-id"),
                           "c-doc.md": GOOD.replace("a-doc", "c-doc").replace("superseded_by: ''", "superseded_by: ghost")})
    docs, bad = load_corpus(d)
    assert [x["id"] for x in docs] == ["a-doc"]
    reasons = dict(bad)
    assert "no front matter" in reasons["broken.md"] and "does not match the file name" in reasons["b-doc.md"] and "does not point" in reasons["c-doc.md"]


def test_supersession_loop_is_quarantined(tmp_path):
    a = GOOD.replace("superseded_by: ''", "superseded_by: b-doc")
    b = GOOD.replace("a-doc", "b-doc").replace("superseded_by: ''", "superseded_by: a-doc")
    docs, bad = load_corpus(_folder(tmp_path, {"a-doc.md": a, "b-doc.md": b}))
    assert len(bad) >= 1 and len(docs) <= 1


def test_slug():
    assert slug("2026-06-16 API rate limit raised") == "2026-06-16-api-rate-limit-raised"
    assert slug("What's  next?!") == "what-s-next"
