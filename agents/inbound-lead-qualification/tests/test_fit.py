import pytest

from leadqual.common import BUILD, load_config
from leadqual.crm import Crm
from leadqual.fit import assess, band_conflict, size_band, vertical_from_text

CFG = load_config()
CRM = Crm(inputs_dir=BUILD / "inputs")


def lead(company="", message="", band=""):
    return {"company": company, "message": message, "team_size_band": band}


def enr(**data):
    return {"status": "found", "data": data, "gaps": []}


NOMATCH = {"account_id": ""}


def fit(l=None, enrichment=None, facts=None, match=NOMATCH):
    return assess(l or lead(), match, enrichment, facts, CRM, CFG)


@pytest.mark.parametrize("emp,band", [(1, "SMB"), (100, "SMB"), (101, "Mid-Market"), (1000, "Mid-Market"), (1001, "Enterprise")])
def test_size_bands_at_the_edges(emp, band):
    assert size_band(emp, CFG) == band


@pytest.mark.parametrize("workers,expected", [(19, "below_minimum"), (20, "strong")])
def test_minimum_of_twenty_field_workers_on_both_sides(workers, expected):
    r = fit(enrichment=enr(vertical="Field Services", employees=60, field_workers=workers))
    assert r["fit"] == expected


@pytest.mark.parametrize("vertical,emp,seg", [("Logistics", 500, "LOG_MM"), ("Logistics", 2000, "LOG_ENT"), ("Field Services", 80, "FS_SMB"), ("Field Services", 400, "FS_MM"),
                                              ("Retail", 400, "RET_MM"), ("Healthcare", 400, "HC_MM")])
def test_each_of_the_six_segments(vertical, emp, seg):
    r = fit(enrichment=enr(vertical=vertical, employees=emp, field_workers=max(20, emp // 2)))
    assert (r["fit"], r["segment_id"]) == ("strong", seg)


@pytest.mark.parametrize("vertical,emp", [("Logistics", 80), ("Retail", 80), ("Retail", 3000), ("Healthcare", 80), ("Field Services", 3000)])
def test_size_vertical_pairs_outside_the_six_segments(vertical, emp):
    assert fit(enrichment=enr(vertical=vertical, employees=emp, field_workers=40))["fit"] == "outside_segments"


def test_other_vertical_is_outside_segments_even_when_large():
    assert fit(enrichment=enr(vertical="Other", employees=900, field_workers=500))["fit"] == "outside_segments"


def test_crm_account_beats_enrichment():
    aid = sorted(CRM.accounts)[0]
    r = fit(match={"account_id": aid}, enrichment=enr(vertical="Other", employees=3, field_workers=1))
    assert r["basis"]["vertical"] == "crm" and r["fit"] in ("strong", "below_minimum")


def test_message_number_with_enrichment_vertical_is_strong():
    r = fit(enrichment=enr(vertical="Logistics"), facts={"team_size": 300})
    assert r["fit"] == "strong" and r["segment_id"] == "LOG_MM" and r["basis"]["workers"] == "message"


def test_vertical_from_the_company_name_and_a_message_number_is_strong():
    r = fit(lead(company="Prospect P-1 (parcel carrier)"), facts={"team_size": 300})
    assert r["fit"] == "strong" and r["basis"]["vertical"] == "company"


def test_vertical_from_words_in_the_message_only_is_possible():
    r = fit(lead(company="Prospect P-1", message="We run a delivery fleet from three depots."), facts={"team_size": 300})
    assert r["fit"] == "possible" and r["basis"]["vertical"] == "message"


def test_form_band_alone_is_possible_when_vertical_is_known():
    r = fit(lead(company="Prospect P-2 (HVAC contractor)", band="200-999"))
    assert r["fit"] == "possible"


def test_form_band_below_minimum_is_below_minimum():
    assert fit(lead(company="Prospect P-3 (grocery chain)", band="1-19"))["fit"] == "below_minimum"


def test_nothing_known_is_unknown():
    assert fit(lead(company="Prospect P-4", message="Please send info."))["fit"] == "unknown"


def test_vertical_known_but_no_size_is_unknown():
    assert fit(lead(company="Prospect P-5 (grocery chain)"))["fit"] == "unknown"


def test_enrichment_gap_falls_back_to_the_message():
    r = fit(lead(company="Prospect P-6 (parcel carrier)"), enrichment=enr(employees=500), facts={"team_size": 250})
    assert r["fit"] == "strong" and r["vertical"] == "Logistics" and r["basis"] == {"vertical": "company", "workers": "message"}


def test_outside_words_win_over_vertical_words():
    assert vertical_from_text("Hotel group with a delivery fleet", CFG) == "Other"


@pytest.mark.parametrize("text,v", [("freight forwarder", "Logistics"), ("electrical installer", "Field Services"), ("fashion retailer", "Retail"), ("home-care provider", "Healthcare"), ("Acme", None)])
def test_vertical_keywords(text, v):
    assert vertical_from_text(text, CFG) == v


@pytest.mark.parametrize("band,n,conflict", [("1-19", 800, True), ("20-49", 300, True), ("200-999", 300, False), ("50-199", 300, False), ("", 800, False), ("1-19", None, False), ("1000+", 900, False)])
def test_band_conflict(band, n, conflict):
    assert band_conflict(band, n, CFG) is conflict


def test_conflicting_form_is_flagged_in_the_assessment():
    r = fit(lead(band="1-19"), enrichment=enr(vertical="Retail"), facts={"team_size": 700})
    assert r["conflict"] is True and r["basis"]["workers"] == "message"
