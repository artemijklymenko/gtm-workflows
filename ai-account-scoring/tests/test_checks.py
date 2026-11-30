import copy
from acctscore.config import load_config
from acctscore.checks import run_checks
from acctscore.model_interface import build_facts, standin_writer
from acctscore.pipeline import generate_checked

CFG = load_config()
ACCT = {"account_id": "A1", "name": "Testco Works", "segment_id": "S", "industry": "Courier Services",
        "country": "Spain", "employees": 300, "field_workers": 120, "number_of_sites": 4,
        "current_tooling": "spreadsheets", "hiring_field_staff": "yes"}
SCORED = {"tier": "A", "score": 5, "reasons": ["current tooling: spreadsheets (+3 points)",
                                               "120 field workers (+2 points)"], "flags": [], "account_notes": []}
FACTS = build_facts(ACCT, SCORED, {"S": "Logistics Mid-Market"}, "2026-11-30")
GOOD = standin_writer(FACTS, CFG)


def failing(brief):
    return run_checks(brief, FACTS, CFG)["failures"]


def bad(**changes):
    b = copy.deepcopy(GOOD)
    b.update(changes)
    return b


def test_good_brief_passes():
    assert failing(GOOD) == []


def test_invented_number_is_caught():
    f = failing(bad(summary=GOOD["summary"] + " It has 85 depots."))
    assert any(x["check"] == "facts_only" and "85" in x["detail"] for x in f)


def test_invented_person_is_caught():
    f = failing(bad(summary=GOOD["summary"] + " The operations lead is Maria Gonzalez."))
    assert any(x["check"] == "facts_only" and "Gonzalez" in x["detail"] for x in f)


def test_invented_news_is_caught():
    f = failing(bad(summary=GOOD["summary"] + " The company recently announced a new depot."))
    assert any(x["check"] == "banned" and "news" in x["detail"] for x in f)


def test_over_long_brief_is_caught():
    f = failing(bad(summary=GOOD["summary"] + " Testco Works is a company." * 40))
    assert any(x["check"] == "limits" and "too long" in x["detail"] for x in f)


def test_missing_field_is_caught():
    b = copy.deepcopy(GOOD)
    del b["summary"]
    f = failing(b)
    assert f == [{"check": "schema", "detail": "missing field: summary"}]


def test_wrong_list_size_and_type_caught():
    assert any("2 to 3 items" in x["detail"] for x in failing(bad(questions_for_first_call=["Only one?"])))
    assert any("must be a list" in x["detail"] for x in failing(bad(questions_for_first_call="a string")))


def test_contact_competitor_hype_and_exclamation_caught():
    f = failing(bad(signal_to_consider="Email jo@testco.example or call +34 600 123 456!"))
    assert any("banned content (contact)" in x["detail"] for x in f) and any("exclamation" in x["detail"] for x in f)
    f = failing(bad(summary=GOOD["summary"] + " Testco Works is unhappy with its current vendor."))
    assert any("competitor" in x["detail"] for x in f)
    f = failing(bad(summary=GOOD["summary"] + " This is a perfect account."))
    assert any("hype word: perfect" in x["detail"] for x in f)


def test_date_in_facts_is_not_mistaken_for_phone():
    assert not any("contact" in x["detail"] for x in failing(bad(summary=GOOD["summary"] + " Facts as of 2026-11-30.")))


def test_retry_once_then_route_to_human_with_failures_shown():
    calls = []

    def always_bad(facts, cfg, note):
        calls.append(note)
        return bad(summary=GOOD["summary"] + " It has 85 depots.")

    brief, result, attempts = generate_checked(always_bad, FACTS, CFG)
    assert attempts == 2 and len(calls) == 2 and calls[0] == "" and "85" in calls[1]
    assert not result["passed"] and result["failures"]


def test_retry_fixes_problem():
    def writer(facts, cfg, note):
        return GOOD if note else bad(summary=GOOD["summary"] + " It has 85 depots.")

    brief, result, attempts = generate_checked(writer, FACTS, CFG)
    assert attempts == 2 and result["passed"]


def test_brief_that_mentions_a_tier_or_score_is_caught():
    """Shadow mode: the score must not leak into a brief, even in the model's own words."""
    for text in (" This is a tier A account.", " Its fit score is high.", " It scored well."):
        f = failing(bad(summary=GOOD["summary"] + text))
        assert any("score_leak" in x["detail"] for x in f), text
