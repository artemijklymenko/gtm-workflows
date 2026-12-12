import shutil
from datetime import date
from pathlib import Path

import pytest
from conftest import HERE, rows
from oracle import oracle_numeric_problems
from partneraudit.config import load_config, load_yaml
from partneraudit.onboarding import check_application, load_application, render_result

CFG = load_config()
RB = load_yaml(HERE / "inputs" / "rulebook.yaml", "rulebook.yaml")
AS_OF = date(2026, 11, 30)
APPS = HERE / "inputs" / "applications"
PLANTED = {r["applicant"]: r for r in rows(HERE / "answer" / "planted_applications.csv")}


def result(name, docs=None):
    return check_application(name, docs if docs is not None else load_application(APPS / name), RB, CFG, AS_OF)


def good_docs():
    return load_application(APPS / "A-01")


@pytest.mark.parametrize("applicant", sorted(PLANTED))
def test_each_planted_application_gets_its_planted_result(applicant):
    r = result(applicant)
    want = set(filter(None, PLANTED[applicant]["expected_requirements"].split(";")))
    assert r["status"] == PLANTED[applicant]["expected_status"]
    assert {i["req"] for i in r["issues"]} == want


def test_exactly_four_ready_two_clean_and_two_formatting_variants():
    ready = [a for a in PLANTED if result(a)["status"] == "ready"]
    assert ready == ["A-01", "A-02", "A-12", "A-14"]


@pytest.mark.parametrize("applicant", sorted(PLANTED))
def test_oracle_agrees_on_dates_and_amounts(applicant):
    docs = load_application(APPS / applicant)
    mine = {i["req"] for i in result(applicant)["issues"]} & {"O1", "O3", "O6"}
    assert oracle_numeric_problems(docs, AS_OF) == mine


@pytest.mark.parametrize("shift", [-400, -366, -365, -364, -1, 0, 1, 90])
def test_registration_age_boundary_matches_oracle(shift):
    docs = good_docs()
    from datetime import timedelta
    issued = AS_OF.replace(year=AS_OF.year - 1) + timedelta(days=shift)
    docs["registration"] = docs["registration"].replace("2026-03-02", issued.isoformat())
    assert ("O1" in {i["req"] for i in result("A-01", docs)["issues"]}) == ("O1" in oracle_numeric_problems(docs, AS_OF))


@pytest.mark.parametrize("cover,fails", [("EUR 999,999", True), ("EUR 1,000,000", False), ("EUR 1.5 million", False), ("750.000 EUR", True), ("€ 1.000.000", False)])
def test_cover_minimum_boundary(cover, fails):
    docs = good_docs()
    docs["insurance"] = docs["insurance"].replace("EUR 2,000,000", cover)
    assert ("O3" in {i["req"] for i in result("A-01", docs)["issues"]}) == fails


def test_insurance_valid_to_the_review_date_is_in_date_and_the_day_before_is_not():
    docs = good_docs()
    docs["insurance"] = docs["insurance"].replace("2026-12-31", "2026-11-30")
    assert not result("A-01", docs)["issues"]
    docs["insurance"] = docs["insurance"].replace("2026-11-30", "2026-11-29")
    assert result("A-01", docs)["issues"][0]["kind"] == "expired"


@pytest.mark.parametrize("doc,req", [("registration", "O1"), ("insurance", "O3"), ("data_protection", "O4"), ("code_of_conduct", "O5"), ("consultants", "O6"), ("references", "O7")])
def test_missing_empty_and_unreadable_documents_are_three_different_findings(doc, req):
    kinds = []
    for state in (None, "", False):
        docs = good_docs()
        docs[doc] = state
        issue = next(i for i in result("A-01", docs)["issues"] if i["req"] == req)
        kinds.append(issue["kind"])
    assert kinds == ["missing", "empty", "unreadable"]


def test_unreadable_file_on_disk_is_reported_not_raised(tmp_path):
    folder = tmp_path / "A-99"
    shutil.copytree(APPS / "A-01", folder)
    (folder / "insurance.txt").write_bytes(b"\xff\xfe\x00bad")
    r = check_application("A-99", load_application(folder), RB, CFG, AS_OF)
    assert any(i["req"] == "O3" and i["kind"] == "unreadable" for i in r["issues"])


def test_empty_folder_reports_every_document_missing(tmp_path):
    (tmp_path / "A-98").mkdir()
    r = check_application("A-98", load_application(tmp_path / "A-98"), RB, CFG, AS_OF)
    assert {i["req"] for i in r["issues"]} == {"O1", "O3", "O4", "O5", "O6", "O7"} and r["status"] == "not_ready"


def test_unreadable_date_is_not_reported_as_missing():
    docs = good_docs()
    docs["registration"] = docs["registration"].replace("2026-03-02", "last spring")
    issue = result("A-01", docs)["issues"][0]
    assert issue["kind"] == "unreadable_date" and "cannot be read" in issue["problem"]


def test_future_dated_registration_is_flagged():
    docs = good_docs()
    docs["registration"] = docs["registration"].replace("2026-03-02", "2027-03-02")
    assert result("A-01", docs)["issues"][0]["kind"] == "future_date"


def test_entity_mismatch_names_both_documents():
    issue = result("A-04")["issues"][0]
    assert issue["req"] == "O2" and "insurance" in issue["found"] and "registration" in issue["found"]


def test_suffix_spacing_and_case_differences_are_not_a_mismatch():
    assert result("A-12")["status"] == "ready"


def test_a_mailbox_is_not_a_named_data_protection_contact():
    assert result("A-10")["issues"][0]["kind"] == "not_named"


def test_named_contact_without_an_email_is_flagged():
    docs = good_docs()
    docs["data_protection"] = "\n".join(ln for ln in docs["data_protection"].splitlines() if not ln.startswith("Email"))
    assert result("A-01", docs)["issues"][0]["kind"] == "no_email"


def test_signed_code_needs_a_signature_date():
    docs = good_docs()
    docs["code_of_conduct"] = docs["code_of_conduct"].replace("Signature date: 2026-05-12", "Signature date: ")
    assert result("A-01", docs)["issues"][0]["req"] == "O5"


def test_one_valid_consultant_is_enough_even_with_an_expired_one():
    docs = good_docs()
    docs["consultants"] = "Certified consultants\n1. A B., certificate NC-1, valid until 2026-01-01\n2. C D., certificate NC-2, valid until 2027-01-01"
    assert result("A-01", docs)["status"] == "ready"


def test_reference_without_role_or_year_does_not_count():
    docs = good_docs()
    docs["references"] = "Customer references\n1. Customer R-01a, role: Head of Operations, project year: 2025\n2. Customer R-01b"
    assert result("A-01", docs)["issues"][0]["req"] == "O7"


def test_every_issue_quotes_a_line_that_is_in_the_documents_and_the_requirement():
    for a in PLANTED:
        r = result(a)
        text = "\n".join(v for v in load_application(APPS / a).values() if v)
        for issue in r["issues"]:
            if issue["found"] and issue["kind"] != "name_mismatch":
                assert issue["found"].split("; ")[0] in text
        letter = render_result(r, RB, "2026-11-30")
        for issue in r["issues"]:
            req = next(x for x in RB["onboarding"] if x["id"] == issue["req"])
            assert req["text"] in letter


def test_letter_is_third_person_and_says_what_to_send():
    letter = render_result(result("A-06"), RB, "2026-11-30")
    assert "What to send:" in letter and "Nethbrook has reviewed" in letter
    import re
    assert not re.search(r"\b(" + "|".join(["I", "m" + "y", "w" + "e", "o" + "ur", "u" + "s", "m" + "e"]) + r")\b", letter, re.IGNORECASE)


def test_ready_letter_has_no_items_to_fix():
    assert "Items to fix" not in render_result(result("A-01"), RB, "2026-11-30")


def test_issues_are_listed_in_requirement_order():
    reqs = [i["req"] for i in result("A-13")["issues"]]
    assert reqs == sorted(reqs)


# ---- a separate review fed formats the generator never writes ---------------------------------------------------

def _with(doc, old, new):
    d = good_docs()
    d[doc] = d[doc].replace(old, new)
    return d


@pytest.mark.parametrize("written,kind", [("EUR 2,000 thousand", None), ("EUR 2 Mio", None), ("2 millones EUR", None), ("EUR 2000k", None),
                                          ("EUR 900 thousand", "cover_below_minimum"), ("EUR 900k", "cover_below_minimum"), ("EUR 1,000,000", None),
                                          ("USD 5,000,000", "unreadable_amount"), ("2,000,000", "unreadable_amount")])
def test_cover_written_in_thousands_or_millions_is_read_at_its_real_size(written, kind):
    r = result("X", _with("insurance", "EUR 2,000,000", written))
    got = [i["kind"] for i in r["issues"] if i["req"] == "O3"]
    assert got == ([kind] if kind else [])
    for i in r["issues"]:
        assert "EUR 2 per claim" not in i["problem"] and "EUR 2,000 per claim" not in i["problem"]


@pytest.mark.parametrize("written", ["March 2, 2026", "2 Mar 2026", "2nd March 2026", "Mar. 2nd, 2026", "02/03/2026", "2 de marzo de 2026"])
def test_registration_date_in_other_written_forms_is_read(written):
    assert result("X", _with("registration", "2026-03-02", written))["status"] == "ready"


def test_a_date_that_cannot_be_read_is_asked_for_and_never_guessed():
    r = result("X", _with("registration", "2026-03-02", "2.3.26"))
    assert [i["kind"] for i in r["issues"]] == ["unreadable_date"]


def test_certificate_ending_on_the_review_date_is_in_date_and_one_day_earlier_is_not():
    assert result("X", _with("insurance", "2026-11-30", "2026-11-30"))["status"] == "ready"
    assert [i["kind"] for i in result("X", _with("insurance", "2026-11-30", "2026-11-29"))["issues"]] == ["expired"]


def test_entity_name_with_another_legal_suffix_is_tolerated_and_a_changed_word_is_not():
    assert result("X", _with("insurance", "Services", "Service"))["issues"][0]["kind"] == "name_mismatch"
    assert result("X", _with("insurance", "Applicant 01 Field Services Integration GmbH", "APPLICANT 01  FIELD SERVICES INTEGRATION"))["status"] == "ready"


def test_a_document_present_but_empty_is_its_own_finding():
    d = good_docs()
    d["insurance"] = ""
    assert [i["kind"] for i in result("X", d)["issues"]] == ["empty"]
