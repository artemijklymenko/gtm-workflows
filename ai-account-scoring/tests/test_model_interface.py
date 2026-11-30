import pytest
from acctscore.config import load_config
from acctscore.model_interface import build_facts, facts_block, render_prompts, standin_writer, get_writer

CFG = load_config()
ACCT = {"account_id": "A1", "name": "Testco Works", "segment_id": "S", "industry": "Courier Services",
        "country": "Spain", "employees": 300, "field_workers": 120, "number_of_sites": 4,
        "current_tooling": "spreadsheets", "hiring_field_staff": "yes"}
SCORED = {"tier": "A", "score": 5, "reasons": ["current tooling: spreadsheets (+3 points)"], "flags": [], "account_notes": []}


def facts(**kw):
    return build_facts(dict(ACCT, **kw), SCORED, {"S": "Logistics Mid-Market"}, "2026-11-30")


def test_standin_is_labelled_and_deterministic():
    a, b = standin_writer(facts(), CFG), standin_writer(facts(), CFG)
    assert a == b and a["_meta"]["is_standin"] is True and "standin" in a["_meta"]["writer"]


def test_standin_marks_missing_facts_and_does_not_guess():
    b = standin_writer(facts(field_workers=None), CFG)
    assert "field_workers" in b["missing_facts"] and "not provided" in b["summary"]


def test_prompt_renders_with_facts_and_schema():
    system, user = render_prompts(facts(), CFG)
    assert "company_name: Testco Works" in user and '"headline"' in user
    for placeholder in ("{facts_block}", "{schema}", "{min_words}", "{max_words}", "{retry_note}"):
        assert placeholder not in user
    assert "Use only the facts" in system


def test_no_live_writer():
    with pytest.raises(NotImplementedError):
        get_writer("live")
