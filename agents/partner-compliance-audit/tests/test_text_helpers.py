from datetime import date

import pytest
from partneraudit.textutil import (
    entity_key,
    find_amounts,
    find_dates,
    fingerprint,
    months_between,
    norm_for_diff,
    parse_date,
    parse_number,
    sentence_at,
    sentences,
    split_passages,
    squash,
)


@pytest.mark.parametrize("text,expected", [("2026-03-02", date(2026, 3, 2)), ("02/03/2026", date(2026, 3, 2)), ("2 March 2026", date(2026, 3, 2)),
                                           ("2 marzo 2026", date(2026, 3, 2)), ("15 de junio de 2026", date(2026, 6, 15)), ("31/02/2026", None),
                                           ("next spring", None), ("", None)])
def test_parse_date(text, expected):
    assert parse_date(text) == expected


def test_find_dates_reads_three_formats_in_order():
    got = find_dates("issued 2 March 2026, then 02/03/2026 and 2026-03-02")
    assert [d for d, _, _ in got] == [date(2026, 3, 2)] * 3


@pytest.mark.parametrize("text,value", [("1.5", 1.5), ("2,000,000", 2000000), ("2.000.000", 2000000), ("750.000", 750000), ("24,00", 24.0), ("24.00", 24.0),
                                        ("4,500", 4500), ("2 000 000", 2000000), ("19", 19), ("0.5", 0.5)])
def test_parse_number(text, value):
    assert parse_number(text) == value


@pytest.mark.parametrize("text,value", [("EUR 2,000,000", 2e6), ("€ 2.000.000", 2e6), ("750.000 EUR", 750000), ("EUR 1.5 million", 1.5e6), ("19,50 EUR", 19.5),
                                        ("EUR 24.00", 24.0), ("2 000 000 EUR", 2e6), ("€1.2m", 1.2e6), ("EUR 900k", 900000)])
def test_find_amounts(text, value):
    assert find_amounts(text)[0][0] == value


def test_find_amounts_ignores_numbers_without_currency():
    assert find_amounts("A 25% cut and 300 seats") == []


@pytest.mark.parametrize("a,b", [("Applicant 12 Field Services Integration GmbH", "APPLICANT 12 Field Services Integration Gmbh"),
                                 ("Applicant 03 Logistics & Consulting S.r.l.", "Applicant 03 Logistics and Consulting SRL"),
                                 ("Applicant 12  Field Services Integration", "Applicant 12 Field Services Integration B.V.")])
def test_entity_names_that_match(a, b):
    assert entity_key(a) == entity_key(b)


@pytest.mark.parametrize("a,b", [("Applicant 04 Logistics Consulting S.r.l.", "Applicant 04 Freight Advisory S.r.l."),
                                 ("Applicant 04 Logistics Consulting", "Applicant 05 Logistics Consulting")])
def test_entity_names_that_differ(a, b):
    assert entity_key(a) != entity_key(b)


def test_split_passages_and_empty_blocks():
    assert split_passages("a\n\n\n  \n\nb  \n\n") == ["a", "b"]
    assert split_passages("") == []


def test_fingerprint_ignores_dates_case_and_spacing_only():
    assert fingerprint("Last updated: 2026-06-14") == fingerprint("last  updated: 2026-07-02")
    assert fingerprint("Price EUR 19") != fingerprint("Price EUR 24")


def test_norm_for_diff_removes_all_three_date_styles():
    assert "2026" not in norm_for_diff("a 2026-01-02 b 02/01/2026 c 2 January 2026")


def test_months_between_part_month_does_not_count():
    assert months_between(date(2025, 12, 2), date(2026, 11, 30)) == 11
    assert months_between(date(2025, 11, 30), date(2026, 11, 30)) == 12


def test_sentences_are_exact_substrings_and_sentence_at_finds_one():
    text = "First one. Second has EUR 19 per seat; third follows."
    for s in sentences(text):
        assert s in text
    assert "EUR 19" in sentence_at(text, text.index("EUR"))


def test_squash_folds_case_and_space():
    assert squash("Hello   WORLD") == "hello world"
