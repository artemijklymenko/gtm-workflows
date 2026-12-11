import copy

from acctscore.checks import run_checks
from acctscore.config import load_config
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


# ---- review fix 4: numbers by field, every text field, never raises, language, markup ----
def test_number_must_match_the_field_it_claims():
    wrong_site = failing(bad(summary=GOOD["summary"].replace("4 sites", "300 sites")))
    assert any("does not match its field" in x["detail"] and "number_of_sites" in x["detail"] for x in wrong_site)
    wrong_emp = failing(bad(summary=GOOD["summary"].replace("300 employees", "120 employees")))
    assert any("does not match its field" in x["detail"] and "employees" in x["detail"] for x in wrong_emp)
    assert failing(bad(summary=GOOD["summary"].replace("120 field workers", "120 field employees"))) == []   # same field, other noun
    assert failing(bad(summary=GOOD["summary"].replace("4 sites", "1,200 sites")))                           # not 4


def test_numbers_that_exist_only_in_notes_or_the_date_are_not_allowed():
    facts = build_facts(ACCT, dict(SCORED, account_notes=["fewer than 20 field workers: below the Qualified-stage minimum"]),
                        {"S": "Logistics Mid-Market"}, "2026-11-30")
    b = bad(summary=GOOD["summary"] + " It has 20 contractors.")
    assert any("number not in facts: 20" in x["detail"] for x in run_checks(b, facts, CFG)["failures"])
    assert any("number not in facts: 11" in x["detail"] for x in failing(bad(summary=GOOD["summary"] + " It has 11 regions.")))
    assert failing(bad(summary=GOOD["summary"] + " Facts as of 2026-11-30.")) == []                        # the date itself is fine


def test_number_words_are_flagged():
    f = failing(bad(summary=GOOD["summary"] + " It has about two hundred drivers."))
    assert any("number written as a word" in x["detail"] and "two" in x["detail"] for x in f)


def test_every_text_field_is_checked_including_missing_facts():
    assert any("Weber" in x["detail"] for x in failing(bad(missing_facts=["Ask about Jonas Weber"])))
    assert any("banned content (news)" in x["detail"] for x in failing(bad(missing_facts=["recently raised a round"])))
    assert any("banned content (contact)" in x["detail"] for x in failing(bad(signal_to_consider="mail a@b.example")))


def test_unknown_extra_keys_are_rejected_but_meta_is_allowed():
    assert any("unknown field: internal_score" in x["detail"] for x in failing(bad(internal_score=9)))
    assert failing(GOOD) == [] and "_meta" in GOOD


def test_checks_never_raise_on_any_kind_of_output():
    for weird in (None, "a string", ["a", "list"], 42, 3.5, True, {}, {"headline": None}, {"headline": 1, "summary": [1, 2]},
                  dict(GOOD, questions_for_first_call=[None, 3]), dict(GOOD, missing_facts="x"), dict(GOOD, summary=None),
                  dict(GOOD, signal_to_consider=["x"]), {1: "a", None: "b"}):
        res = run_checks(weird, FACTS, CFG)                       # must not raise
        assert res["passed"] is False and res["failures"], repr(weird)
    assert run_checks(GOOD, FACTS, CFG)["passed"]


def test_a_non_dict_output_is_a_schema_failure():
    for weird in (None, "text", ["x"]):
        f = run_checks(weird, FACTS, CFG)["failures"]
        assert f == [{"check": "schema", "detail": f"output is not a JSON object (got {type(weird).__name__})"}]


def test_other_checks_still_run_when_the_schema_fails():
    f = failing(bad(headline="word " * 30, summary=GOOD["summary"] + " It has 85 depots."))
    assert {x["check"] for x in f} >= {"schema", "facts_only"}


def test_brief_must_be_english():
    es = bad(headline="Testco Works: resumen", summary="Testco Works es una empresa de logística en España que trabaja con hojas de cálculo en todos sus centros de trabajo de la región.",
             questions_for_first_call=["Cómo se planifican hoy los turnos en las hojas de cálculo?", "Quién decide sobre el software?"])
    assert any(x["check"] == "language" for x in failing(es))
    assert not any(x["check"] == "language" for x in failing(GOOD))


def test_html_and_markdown_are_rejected():
    for text in (" <b>bold</b>", " **strong**", " see [link](http://x.example)", " `code`"):
        assert any(x["check"] == "markup" for x in failing(bad(summary=GOOD["summary"] + text))), text
    assert any(x["check"] == "markup" for x in failing(bad(questions_for_first_call=["- a bullet question?", "Who decides?"])))
