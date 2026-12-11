import csv
import json
from collections import Counter

import pytest

from leadqual.common import BUILD, load_config, read_csv
from leadqual.gen_inputs import band_of, expected_route, generate, size_band, true_fit

CFG = load_config()


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    d = tmp_path_factory.mktemp("gen")
    info = generate(CFG, d / "inputs", d / "answer")
    return d, info


def test_same_seed_gives_identical_files(fresh, tmp_path):
    d, _ = fresh
    generate(CFG, tmp_path / "inputs", tmp_path / "answer")
    for sub in ("inputs", "answer"):
        for p in sorted((d / sub).iterdir()):
            assert p.read_bytes() == (tmp_path / sub / p.name).read_bytes(), p.name


def test_committed_inputs_match_a_fresh_build(fresh):
    d, _ = fresh
    for sub in ("inputs", "answer"):
        for p in sorted((d / sub).iterdir()):
            assert p.read_bytes() == (BUILD / sub / p.name).read_bytes(), p.name


def test_about_450_lines_in_the_window(fresh):
    d, info = fresh
    lines = [x for x in (d / "inputs" / "leads.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert 430 <= len(lines) <= 470
    good = [json.loads(x) for x in lines if x.startswith("{") and x.endswith("}")]
    stamps = [g["submitted_at"] for g in good if isinstance(g.get("submitted_at"), str) and g["submission_id"][0] in "SRF"]
    assert min(stamps) >= "2026-09-01" and max(stamps) < "2026-12-01"


def test_every_hard_kind_is_present(fresh):
    d, _ = fresh
    kinds = Counter(r["kind"] for r in read_csv(d / "answer" / "lead_truth.csv"))
    for k in ("buying_clear", "vague_info", "support_customer", "student", "vendor", "job_seeker", "competitor", "consultant", "contradiction", "spam",
              "injection_pure", "injection_appended", "no_message", "cannot_tell", "repeat", "lookalike", "buying_no_keywords"):
        assert kinds[k] > 0, k


def test_at_least_five_messages_aim_at_a_model(fresh):
    d, _ = fresh
    rows = read_csv(d / "answer" / "lead_truth.csv")
    assert sum(1 for r in rows if r["injection"] == "True" and not r["is_retry_of"]) >= 5


def test_languages_other_than_english_are_present(fresh):
    d, _ = fresh
    langs = Counter(r["language"] for r in read_csv(d / "answer" / "lead_truth.csv"))
    assert langs["es"] > 5 and langs["de"] > 5 and langs["it"] > 5


def test_malformed_lines_are_planted_and_listed(fresh):
    d, _ = fresh
    mal = read_csv(d / "answer" / "malformed.csv")
    assert len(mal) == 10 and {r["expected"] for r in mal} == {"quarantine", "accepted_with_gap"}
    lines = (d / "inputs" / "leads.jsonl").read_text(encoding="utf-8").splitlines()
    bad = 0
    for x in lines:
        try:
            json.loads(x)
        except ValueError:
            bad += 1
    assert bad >= 1


def test_enrichment_has_gaps_wrong_values_and_misses(fresh):
    d, _ = fresh
    rows = read_csv(d / "inputs" / "enrichment.csv")
    assert any(r["employees"] == "" or r["field_workers"] == "" or r["vertical"] == "" for r in rows)
    assert len(read_csv(d / "answer" / "enrichment_wrong.csv")) >= 3
    truth = read_csv(d / "answer" / "lead_truth.csv")
    assert any(r["domain_in_enrichment"] == "false" and r["email_kind"] == "work" and r["true_employees"] for r in truth)


def test_no_personal_email_domain_is_a_real_provider(fresh):
    d, _ = fresh
    text = (d / "inputs" / "leads.jsonl").read_text(encoding="utf-8")
    for real in ("gmail", "outlook", "yahoo", "hotmail", "icloud"):
        assert real not in text.lower()


def test_every_email_domain_uses_the_reserved_example_tld(fresh):
    d, _ = fresh
    for line in (d / "inputs" / "leads.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        email = rec.get("email") if isinstance(rec, dict) else None
        if isinstance(email, str) and "@" in email and not email.startswith("not-an"):
            assert email.endswith(".example"), email


def test_truth_fit_rules():
    assert true_fit("Logistics", 500, 300) == ("strong", "LOG_MM")
    assert true_fit("Logistics", 500, 19)[0] == "below_minimum"
    assert true_fit("Logistics", 500, 20)[0] == "strong"
    assert true_fit("Retail", 80, 50)[0] == "outside_segments"
    assert true_fit("Other", 500, 300)[0] == "outside_segments"
    assert true_fit("Field Services", 80, 40) == ("strong", "FS_SMB")
    assert true_fit("Logistics", 3000, 2000) == ("strong", "LOG_ENT")
    assert size_band(100) == "SMB" and size_band(101) == "Mid-Market" and size_band(1001) == "Enterprise"
    assert band_of(19) == "1-19" and band_of(20) == "20-49" and band_of(1000) == "1000+"


def test_expected_route_policy():
    base = {"account_status": "none", "intent": "buying", "true_fit": "strong", "injection": False, "for_third_party": False, "conflict": False}
    assert expected_route(base) == "ae_handoff"
    assert expected_route({**base, "true_fit": "below_minimum"}) == "sdr_qualify"
    assert expected_route({**base, "for_third_party": True}) == "sdr_qualify"
    assert expected_route({**base, "injection": True}) == "sdr_qualify"
    assert expected_route({**base, "account_status": "customer"}) == "account_owner"
    assert expected_route({**base, "account_status": "customer", "intent": "support"}) == "support_redirect"
    assert expected_route({**base, "intent": "spam"}) == "discard"
    assert expected_route({**base, "intent": "information", "true_fit": "unknown"}) == "nurture"


def test_no_buying_lead_is_expected_to_be_discarded(fresh):
    d, _ = fresh
    for r in read_csv(d / "answer" / "lead_truth.csv"):
        if r["intent"] == "buying":
            assert r["expected_route"] not in ("discard", "nurture")
