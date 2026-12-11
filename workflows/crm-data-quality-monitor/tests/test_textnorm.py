import pytest

from dqmon import textnorm as tn


@pytest.mark.parametrize("a,b", [("Clearwell Technical Services Ltd", "Clearwell Technical Services"),
                                 ("CLEARWELL  TECHNICAL SERVICES", "clearwell technical services"),
                                 ("Clearwell, Technical Services", "Clearwell Technical Services"),
                                 ("Ridgeway Works Transport S.p.A.", "Ridgeway Works Transport"),
                                 ("Ridgeway Works Transport Sp. z o.o.", "Ridgeway Works Transport"),
                                 ("Garnet Medical Transport GmbH", "Garnet Medical Transport")])
def test_names_normalise_to_one_form(a, b):
    assert tn.norm_name(a) == tn.norm_name(b)


def test_name_that_is_only_a_suffix_word_is_kept():
    assert tn.norm_name("Ltd") == "ltd"


def test_domain_normalisation():
    assert tn.norm_domain("https://WWW.Example.com/path") == "example.com"
    assert tn.norm_domain("") == ""


def test_phone_digits_and_double_zero_prefix():
    assert tn.digits("+34 612 345 678") == tn.digits("0034 612 345 678") == "34612345678"


@pytest.mark.parametrize("p,ok", [("", True), ("+49 301 234 567", True), ("n/a", False), ("12345", False), ("call office", False),
                                  ("+34 6xx 123", False), ("0000000", False), ("+49 30 1234 5678 9012 3456", False), ("(030) 123-4567", True)])
def test_phone_ok(p, ok):
    assert tn.phone_ok(p) is ok


@pytest.mark.parametrize("e,ok", [("mira.k@northfold.example", True), ("MIRA.K@Northfold.Example ", True), ("mira.k@@northfold.example", False),
                                  ("mira.k.northfold.example", False), ("mira.k@northfold", False), ("mira k@northfold.example", False)])
def test_email_ok(e, ok):
    assert tn.email_ok(e) is ok


@pytest.mark.parametrize("kind,v,c", [("country", "deutschland", "Germany"), ("country", " GERMANY ", "Germany"), ("country", "UK", "United Kingdom"),
                                      ("country", "Germany", "Germany"), ("country", "Germny", None), ("industry", "freight & transport", "Freight and Transport"),
                                      ("industry", "COURIER", "Courier Services"), ("industry", "Misc services", None)])
def test_canonical_maps(kind, v, c):
    assert tn.canonical(kind, v) == c


def test_city_clean():
    assert tn.city_clean("  berlin ") == "Berlin"
    assert tn.city_clean("BERLIN") == "Berlin"
    assert tn.city_clean("Berlin") == "Berlin"
