import pytest
from dqmon import dups

from helpers import CFG, RULES, account, contact, state

W = CFG["duplicates"]["accounts"]["weights"]


def pair(**b):
    st = state([account("A1"), account("A2", **b)])
    ps = dups.account_pairs(st, CFG, floor=0.0)
    return ps[0] if ps else {"score": 0.0, "components": {}}


def test_weights_sum_to_one():
    assert sum(W.values()) == pytest.approx(1.0)
    assert sum(CFG["duplicates"]["contacts"]["weights"].values()) == pytest.approx(1.0)


def test_identical_records_score_one():
    assert pair()["score"] == 1.0


def test_legal_suffix_and_same_domain_is_likely():
    p = pair(name="Northfold Maintenance GmbH")
    assert p["score"] >= CFG["duplicates"]["accounts"]["likely"]


def test_spacing_and_case_differences_do_not_lower_the_name_score():
    assert pair(name="NORTHFOLD  MAINTENANCE")["components"]["name"] == 1.0


def test_one_letter_typo_keeps_name_similarity_high():
    assert pair(name="Northfld Maintenance")["components"]["name"] > 0.9


def test_same_domain_different_name_is_possible_not_likely():
    p = pair(name="NFD Holdings", phone="+49 30 999 888 77")
    assert CFG["duplicates"]["accounts"]["possible"] <= p["score"] < CFG["duplicates"]["accounts"]["likely"]


def test_same_name_and_city_with_a_different_domain_is_possible():
    p = pair(domain="northfold-group.example", phone="+49 999 888 777")
    assert CFG["duplicates"]["accounts"]["possible"] <= p["score"] < CFG["duplicates"]["accounts"]["likely"]


def test_same_name_in_another_country_scores_only_the_name_weight():
    p = pair(country="Portugal", city="Lisbon", domain="northfold-pt.example", phone="+351 999 888 777")
    assert p["score"] == pytest.approx(W["name"])


def test_name_only_matcher_would_merge_the_lookalike_and_the_scored_matcher_would_not():
    st = state([account("A1"), account("A2", country="Portugal", city="Lisbon", domain="northfold-pt.example", phone="+351 999 888 777")])
    assert [(p["a"], p["b"]) for p in dups.name_only_pairs(st, CFG)] == [("A1", "A2")]
    assert dups.account_pairs(st, CFG) == []


def test_blocking_still_finds_a_typo_in_the_first_word():
    st = state([account("A1", name="Clearwell Technical Services", domain="", phone=""), account("A2", name="Claerwell Technical Services", domain="", phone="")])
    assert dups.account_pairs(st, CFG, floor=0.5)


def test_country_spelling_does_not_hide_a_duplicate():
    p = pair(country="deutschland")
    assert p["components"]["country"] == 1.0


def test_phone_with_double_zero_prefix_matches():
    p = pair(phone="0049 301 234 567")
    assert p["components"]["phone"] == 1.0


def test_missing_values_never_count_as_agreement():
    st = state([account("A1", domain="", phone="", city=""), account("A2", domain="", phone="", city="")])
    comp = dups.account_pairs(st, CFG, floor=0.0)[0]["components"]
    assert comp["domain"] == comp["phone"] == comp["city"] == 0.0


def test_dup_findings_have_stable_ids_and_tiers():
    st = state([account("A1"), account("A2", name="Northfold Maintenance Ltd"), account("A3", name="Northfold Maintenence", domain="", phone="")])
    f, pairs = dups.dup_findings(st, CFG, RULES, "R17")
    f2, _ = dups.dup_findings(st, CFG, RULES, "R17")
    assert [x["finding_id"] for x in f] == [x["finding_id"] for x in f2]
    tiers = {p["a"] + p["b"]: p["tier"] for p in pairs}
    assert tiers["A1A2"] == "likely"
    assert all(x["owner"] == "R17" for x in f)


def test_each_pair_appears_once_with_sorted_ids():
    st = state([account("A2"), account("A1")])
    ps = dups.account_pairs(st, CFG)
    assert [(p["a"], p["b"]) for p in ps] == [("A1", "A2")]


def test_contact_same_email_different_case_is_likely():
    st = state([account()], [contact("K1"), contact("K2", email="MIRA.K@Northfold.Example")])
    ps = dups.contact_pairs(st, CFG)
    assert ps and ps[0]["score"] >= CFG["duplicates"]["contacts"]["likely"]


def test_contact_second_email_found_only_with_matching_phone():
    base = contact("K1")
    other = contact("K2", email="mira@northfold.example", phone=base["phone"])
    assert dups.contact_pairs(state([account()], [base, other]), CFG)
    other_nophone = contact("K3", email="mira@northfold.example", phone="")
    assert dups.contact_pairs(state([account()], [base, other_nophone]), CFG) == []


def test_different_people_in_one_account_are_not_paired():
    st = state([account()], [contact("K1"), contact("K2", name="Hana P.", email="hana.p@northfold.example", phone="+49 301 555 666")])
    assert dups.contact_pairs(st, CFG) == []
