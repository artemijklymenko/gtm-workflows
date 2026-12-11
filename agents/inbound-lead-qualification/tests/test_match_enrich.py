import csv
from datetime import datetime

import pytest

from leadqual.common import BUILD, load_config
from leadqual.crm import Crm
from leadqual.enrich import Enrichment
from leadqual.match import Matcher, normalise_name

CFG = load_config()


@pytest.fixture(scope="module")
def crm():
    return Crm(inputs_dir=BUILD / "inputs")


@pytest.fixture(scope="module")
def matcher(crm):
    return Matcher(crm, CFG)


def lead(email="x@y.example", company="", country="", domain=None, personal=False):
    return {"email": email, "domain": domain or email.split("@")[1], "company": company, "country": country, "personal_email": personal, "submitted_at": datetime(2026, 10, 5, 10)}


def test_roster_overlay_adds_a_new_rep_and_ends_a_leaver(crm):
    assert crm.reps["R22"].role == "Account Executive" and crm.reps["R22"].segments == ["LOG_MM", "RET_MM"]
    assert crm.employed("R11", __import__("datetime").date(2026, 10, 29)) and not crm.employed("R11", __import__("datetime").date(2026, 10, 30))
    assert not crm.employed("R21", __import__("datetime").date(2026, 10, 30)) and crm.employed("R21", __import__("datetime").date(2026, 11, 2))


def test_contact_email_beats_everything(crm, matcher):
    k = next(iter(crm.contact_account))
    m = matcher.match(lead(email=k, company="Something else entirely"))
    assert m["how"] == "contact" and m["account_id"] == crm.contact_account[k]


def test_domain_match_gives_exact_confidence(crm, matcher):
    aid = sorted(crm.customers)[0]
    dom = next(d for d, a in crm.domain_account.items() if a == aid)
    m = matcher.match(lead(email=f"new.person@{dom}"))
    assert m["how"] == "domain" and m["status"] == "customer" and m["csm"] == crm.customers[aid]["csm_id"] and m["confidence"] == "exact"


def test_a_personal_email_never_matches_by_domain(matcher):
    m = matcher.match(lead(email="a@mail-provider-a.example", personal=True))
    assert m["how"] == "none"


def test_name_match_is_probable_and_ignores_legal_suffix(crm, matcher):
    aid = sorted(crm.customers)[3]
    acct = crm.accounts[aid]
    m = matcher.match(lead(email="a@mail-provider-a.example", personal=True, company=acct["name"].upper() + " Ltd", country=acct["country"]))
    assert m["account_id"] == aid and m["confidence"] == "probable" and "name_match_only" in m["flags"]


def test_a_matching_name_in_another_country_is_not_a_match(crm, matcher):
    aid = sorted(crm.customers)[3]
    other = "Poland" if crm.accounts[aid]["country"] != "Poland" else "Sweden"
    m = matcher.match(lead(email="a@p1.example", company=crm.accounts[aid]["name"], country=other))
    assert m["how"] == "none"


def test_a_short_name_is_a_miss_not_a_guess(crm, matcher):
    aid = sorted(crm.customers)[3]
    words = crm.accounts[aid]["name"].split()
    m = matcher.match(lead(email="a@mail-provider-a.example", personal=True, company=" ".join(words[:1]), country=crm.accounts[aid]["country"]))
    assert m["how"] == "none"


def test_status_open_deal_and_known_prospect(crm, matcher):
    od = next(a for a in sorted(crm.open_deals) if a not in crm.customers)
    kp = next(a for a in sorted(crm.accounts) if a not in crm.customers and a not in crm.open_deals)
    m1 = matcher.match(lead(email="a@x.example", company=crm.accounts[od]["name"], country=crm.accounts[od]["country"]))
    m2 = matcher.match(lead(email="a@x.example", company=crm.accounts[kp]["name"], country=crm.accounts[kp]["country"]))
    assert m1["status"] == "open_deal" and m1["deal_owner"] == crm.open_deals[od]["owner_ae_id"]
    assert m2["status"] == "known_prospect" and m2["owner_ae"] == crm.accounts[kp]["owner_ae_id"]


def test_empty_company_is_no_match(matcher):
    assert matcher.match(lead(email="a@zzz.example", company=""))["how"] == "none"


def test_normalise_name_strips_suffix_punctuation_and_case():
    assert normalise_name("Lowmoor Field Services GmbH.", CFG["matching"]["legal_suffixes"]) == "lowmoor field services"


def enr(tmp_path, rows, outages=()):
    p = tmp_path / "enrichment.csv"
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["domain", "company_name", "employees", "field_workers", "vertical", "country", "source"])
        w.writeheader()
        w.writerows(rows)
    with open(tmp_path / "enrichment_outages.csv", "w", newline="") as f:
        f.write("start,end\n" + "".join(f"{a},{b}\n" for a, b in outages))
    return Enrichment(tmp_path)


def test_found_returns_numbers_and_vertical(tmp_path):
    e = enr(tmp_path, [{"domain": "a.example", "employees": "300", "field_workers": "180", "vertical": "Logistics"}])
    r = e.lookup(lead(email="x@a.example"))
    assert r["status"] == "found" and r["data"] == {"employees": 300, "field_workers": 180, "vertical": "Logistics"} and r["gaps"] == []


def test_blank_fields_are_gaps(tmp_path):
    e = enr(tmp_path, [{"domain": "a.example", "employees": "", "field_workers": "10", "vertical": ""}])
    r = e.lookup(lead(email="x@a.example"))
    assert r["gaps"] == ["enrichment_missing_employees", "enrichment_missing_vertical"] and r["data"] == {"field_workers": 10}


def test_unknown_domain_is_not_found(tmp_path):
    assert enr(tmp_path, []).lookup(lead(email="x@nope.example"))["status"] == "not_found"


def test_personal_email_is_not_looked_up(tmp_path):
    e = enr(tmp_path, [])
    assert e.lookup(lead(personal=True))["status"] == "personal_email" and e.lookups == 0


def test_outage_window_returns_down(tmp_path):
    e = enr(tmp_path, [{"domain": "a.example", "employees": "1", "field_workers": "1", "vertical": "Retail"}], [("2026-10-05T09:00:00", "2026-10-05T12:00:00")])
    assert e.lookup(lead(email="x@a.example"))["status"] == "down"


def test_missing_enrichment_file_is_unavailable_not_a_crash(tmp_path):
    e = Enrichment(tmp_path)
    r = e.lookup(lead(email="x@a.example"))
    assert r["status"] == "unavailable" and r["gaps"] == ["enrichment_unavailable"]


def test_the_committed_outages_exist():
    assert len(Enrichment(BUILD / "inputs").outages) == 2
