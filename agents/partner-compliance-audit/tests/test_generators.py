import json
from collections import Counter

from conftest import HERE, rows


def test_the_world_has_58_partners_with_3_to_8_pages_and_six_monthly_files(built):
    root, _ = built
    partners = rows(root / "inputs" / "partners.csv")
    assert len(partners) == 58
    files = sorted(p.name for p in (root / "inputs" / "snapshots").iterdir())
    assert files == [f"2026-{m:02d}.jsonl" for m in range(6, 12)]
    for f in files:
        lines = [json.loads(x) for x in (root / "inputs" / "snapshots" / f).read_text().splitlines()]
        per = Counter(x["p"] for x in lines)
        assert 3 <= min(per.values()) and max(per.values()) <= 8


def test_all_four_languages_are_present_and_each_page_carries_its_partners_language(built):
    root, _ = built
    langs = {r["partner_id"]: r["language"] for r in rows(root / "inputs" / "partners.csv")}
    assert set(langs.values()) == {"en", "de", "es", "it"}
    for line in (root / "inputs" / "snapshots" / "2026-09.jsonl").read_text().splitlines():
        x = json.loads(line)
        assert x["lang"] == langs[x["p"]]


def test_the_committed_inputs_are_what_the_generator_writes_now(built):
    root, _ = built
    for rel in ("inputs/partners.csv", "inputs/snapshots/2026-06.jsonl", "inputs/snapshots/2026-11.jsonl",
                "inputs/certification_register.csv", "inputs/reviewer_desk.csv", "answer/planted_passages.csv"):
        assert (root / rel).read_bytes() == (HERE / rel).read_bytes(), rel


def test_fourteen_applications_each_with_documents(built):
    root, _ = built
    apps = sorted(p for p in (root / "inputs" / "applications").iterdir() if p.is_dir())
    assert [p.name for p in apps] == [f"A-{i:02d}" for i in range(1, 15)]
    assert all(len(list(p.glob("*.txt"))) >= 3 for p in apps)


def test_the_answer_key_lists_planted_items_and_the_audit_inputs_do_not_carry_it(built):
    root, _ = built
    planted = rows(root / "answer" / "planted_passages.csv")
    kinds = {r["kind"] for r in planted}
    assert {"violation", "decoy"} <= kinds
    assert "planted" not in (root / "inputs" / "reviewer_desk.csv").read_text().splitlines()[0]
