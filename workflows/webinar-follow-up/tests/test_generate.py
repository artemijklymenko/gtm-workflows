import collections
import hashlib

from webinarflow.common import BUILD_DIR, read_csv
from webinarflow.generate import generate


def digest(folder):
    h = hashlib.sha256()
    for p in sorted(folder.glob("*.csv")):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def test_generator_is_deterministic_and_matches_committed_files(tmp_path):
    generate(tmp_path / "i1", tmp_path / "a1")
    generate(tmp_path / "i2", tmp_path / "a2")
    assert digest(tmp_path / "i1") == digest(tmp_path / "i2")
    assert digest(tmp_path / "a1") == digest(tmp_path / "a2")
    assert digest(tmp_path / "i1") == digest(BUILD_DIR / "inputs")
    assert digest(tmp_path / "a1") == digest(BUILD_DIR / "answer")


def test_about_950_registrations_over_three_webinars():
    n = 0
    for w in read_csv(BUILD_DIR / "inputs" / "webinars.csv"):
        n += len(read_csv(BUILD_DIR / "inputs" / f"export_{w['webinar_id']}.csv"))
    assert len(read_csv(BUILD_DIR / "inputs" / "webinars.csv")) == 3
    assert 900 <= n <= 1000


def test_every_planted_group_is_present():
    t = read_csv(BUILD_DIR / "answer" / "registrant_truth.csv")
    cats = collections.Counter(r["truth_category"] for r in t)
    for c in ("open_deal", "customer", "target_account", "new_company_in_profile", "outside_profile", "competitor", "student_or_job_seeker", "unknown", "internal"):
        assert cats[c] >= 15, c
    kinds = collections.Counter(r["domain_kind"] for r in t)
    for k in ("personal", "alt", "group", "academic", "competitor_other_domain", "business_no_enrichment"):
        assert kinds[k] >= 3, k
    assert {r["duplicate_kind"] for r in t} >= {"same_email", "two_email"}
    assert {r["late_kind"] for r in t} >= {"attended_flip", "minutes_change", "new_late_row"}
    assert len(read_csv(BUILD_DIR / "answer" / "defects.csv")) >= 12


def test_no_real_company_names_in_inputs():
    text = ""
    for p in sorted((BUILD_DIR / "inputs").glob("*.csv")):
        if p.name not in ("crm_contacts.csv",):
            text += p.read_text(encoding="utf-8").lower()
    for bad in ("liamg", "liamtoh", "oohay", "kooltuo", "nikdeknil", "topsbuh", "ecrofselas", "mooz"):    # stored reversed
        assert bad[::-1] not in text
