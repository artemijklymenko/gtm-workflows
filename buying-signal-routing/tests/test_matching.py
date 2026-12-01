from datetime import date

from helpers import acct, make_ctx
from routing.matching import Matcher, normalize, normalize_domain

DAY = date(2026, 3, 2)


def matcher(cfg, accounts, domains=None):
    return Matcher(make_ctx(accounts, domains=domains), cfg)


def test_normalize(cfg):
    m = cfg["matching"]
    assert normalize("Clearwell Technical Services Ltd.", m) == "clearwell technical services"
    assert normalize("  ACME  &  Sons B.V. ", m) == "acme and sons"
    assert normalize("Café Östra AB", m) == "cafe ostra"
    assert normalize("The Alpha Freight Limited", m) == "alpha freight"
    assert normalize("Alpha, Freight", m) == "alpha freight"
    assert normalize("Ltd", m) == "ltd"      # a name that is only a suffix keeps it


def test_normalize_domain():
    assert normalize_domain("HTTPS://www.Alpha.example/pricing") == "alpha.example"
    assert normalize_domain("alpha.example") == "alpha.example"


def test_exact_and_suffix_variants_match(cfg):
    mt = matcher(cfg, [acct("A1", "Clearwell Technical Services"), acct("A2", "Ridgeway Works Transport")])
    for name in ["Clearwell Technical Services", "CLEARWELL TECHNICAL SERVICES", "Clearwell  Technical Services GmbH", "Clearwell Technical Services B.V."]:
        r = mt.match(name, "", DAY)
        assert (r["status"], r["account_id"]) == ("matched", "A1"), name


def test_a_typo_still_matches(cfg):
    mt = matcher(cfg, [acct("A1", "Clearwell Technical Services")])
    r = mt.match("Clearwell Technical Sevrices", "", DAY)
    assert r["status"] == "matched" and r["confidence"] >= 0.9


def test_a_dropped_word_needs_the_domain(cfg):
    mt = matcher(cfg, [acct("A1", "Clearwell Technical Services")], {"clearwelltechnicalservices.example": "A1"})
    r = mt.match("Clearwell Technical", "", DAY)
    assert r["status"] == "ambiguous" and r["reason"] == "low_confidence"
    r = mt.match("Clearwell Technical", "clearwelltechnicalservices.example", DAY)
    assert (r["status"], r["account_id"], r["confidence"], r["method"]) == ("matched", "A1", 0.95, "name_and_domain")


def test_a_name_that_fits_two_accounts_is_queued_not_guessed(cfg):
    mt = matcher(cfg, [acct("A1", "Ambergate Cross Freight"), acct("A2", "Ambergate Cross Stores")])
    r = mt.match("Ambergate Cross", "", DAY)
    assert r["status"] == "ambiguous" and r["account_id"] == ""
    assert {a for _, a in r["candidates"]} == {"A1", "A2"}


def test_a_domain_settles_a_two_account_name(cfg):
    mt = matcher(cfg, [acct("A1", "Ambergate Cross Freight"), acct("A2", "Ambergate Cross Stores")], {"ambergatecrossstores.example": "A2"})
    r = mt.match("Ambergate Cross", "ambergatecrossstores.example", DAY)
    assert (r["status"], r["account_id"]) == ("matched", "A2")


def test_a_domain_that_disagrees_with_the_name_is_queued(cfg):
    mt = matcher(cfg, [acct("A1", "Alpha Freight"), acct("A2", "Zeta Haulage")], {"zetahaulage.example": "A2"})
    r = mt.match("Alpha Freight", "zetahaulage.example", DAY)
    assert r["status"] == "ambiguous" and r["reason"] == "domain_name_conflict"


def test_domain_only(cfg):
    mt = matcher(cfg, [acct("A1", "Alpha Freight")], {"alphafreight.example": "A1"})
    r = mt.match("", "https://www.alphafreight.example/x", DAY)
    assert (r["status"], r["account_id"], r["confidence"]) == ("matched", "A1", 0.92)
    assert mt.match("", "unknown.example", DAY)["status"] == "no_account"


def test_a_company_that_is_not_an_account(cfg):
    mt = matcher(cfg, [acct("A1", "Alpha Freight")])
    assert mt.match("Harbourgate Prime Haulage", "", DAY)["status"] == "no_account"


def test_an_account_created_later_is_not_a_candidate(cfg):
    mt = matcher(cfg, [acct("A1", "Alpha Freight", created=date(2026, 4, 1))], {"alphafreight.example": "A1"})
    assert mt.match("Alpha Freight", "", DAY)["status"] == "no_account"
    assert mt.match("", "alphafreight.example", DAY)["status"] == "no_account"
    assert mt.match("Alpha Freight", "", date(2026, 4, 1))["status"] == "matched"


def test_an_exact_name_wins_over_a_near_identical_sibling(cfg):
    accounts = [acct("A1", "Ambergate Cross Technical Services"), acct("A2", "Ambergate Cross Technical Service")]
    mt = matcher(cfg, accounts)
    r = mt.match("Ambergate Cross Technical Services", "", DAY)
    assert (r["status"], r["account_id"], r["method"]) == ("matched", "A1", "name_exact")


def test_two_close_names_without_an_exact_hit_are_queued(cfg):
    accounts = [acct("A1", "Ambergate Cross Technical Services"), acct("A2", "Ambergate Cross Technical Service")]
    r = matcher(cfg, accounts).match("Ambergate Cross Technical Servic", "", DAY)
    assert r["status"] == "ambiguous" and r["reason"] == "close_second"


def test_matching_is_deterministic(cfg):
    mt = matcher(cfg, [acct("A1", "Alpha Freight"), acct("A2", "Alpha Freight Group")])
    assert mt.match("Alpha Freight", "", DAY) == mt.match("Alpha Freight", "", DAY)
