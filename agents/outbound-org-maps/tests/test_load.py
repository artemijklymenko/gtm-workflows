import collections
import shutil

import pytest
from orgmap.common import BUILD, load_config
from orgmap.load import InputError, load_inputs

CFG = load_config()


@pytest.fixture(scope="module")
def loaded():
    return load_inputs(BUILD, CFG)


def work_copy(tmp_path):
    w = tmp_path / "b"
    shutil.copytree(BUILD / "inputs", w / "inputs")
    return w


def test_removal_reasons_are_counted(loaded):
    c = collections.Counter(r["reason"] for r in loaded["removed"])
    assert c["suppressed_do_not_contact"] == 10 and c["suppressed_csm_route"] == 6
    assert c["suppressed_open_conversation"] == 9          # 8 listed, plus the second directory row of one listed person
    assert c["stale_left_company"] > 0 and c["stale_not_verified"] > 0 and c["duplicate"] > 0


def test_suppressed_never_in_kept_contacts(loaded):
    gone = {r["contact_id"] for r in loaded["removed"] if r["reason"].startswith("suppressed")}
    assert gone and not gone & {c["contact_id"] for c in loaded["contacts"]}


def test_removed_list_keeps_no_name_or_title(loaded):
    assert set(loaded["removed"][0]) == {"contact_id", "account_id", "reason", "detail"}


def test_malformed_rows_are_quarantined_with_reasons(loaded):
    reasons = {q["reason"] for q in loaded["quarantine"] if q["file"] == "contacts.csv"}
    assert reasons == {"no contact id", "account is not on the target list", "no name", "last_verified is not a date"}


def test_signal_buckets(loaded):
    c = collections.Counter(e["status"] for e in loaded["signal_log"])
    assert c["quarantined"] == 3 and c["held"] == 2 and c["ignored"] == 5 and c["accepted"] == 38


def test_suppression_file_problems_are_quarantined(loaded):
    assert any(q["file"] == "suppression.csv" and "not in the directory" in q["reason"] for q in loaded["quarantine"])


def test_flagged_signals(loaded):
    assert sum(1 for e in loaded["signal_log"] if e["flagged"]) == 3


def test_missing_file_names_the_file(tmp_path):
    w = work_copy(tmp_path)
    (w / "inputs" / "signals.csv").unlink()
    with pytest.raises(InputError, match="signals.csv"):
        load_inputs(w, CFG)


def test_empty_file_gives_empty_result(tmp_path):
    w = work_copy(tmp_path)
    head = (w / "inputs" / "signals.csv").read_text().splitlines()[0]
    (w / "inputs" / "signals.csv").write_text(head + "\n")
    r = load_inputs(w, CFG)
    assert r["signals"] == [] and any("signals.csv has no rows" in n for n in r["notes"])


def test_missing_column_is_a_clear_error(tmp_path):
    w = work_copy(tmp_path)
    (w / "inputs" / "contacts.csv").write_text("contact_id,account_id\nK1,A0001\n")
    with pytest.raises(InputError, match="missing columns"):
        load_inputs(w, CFG)


def test_duplicate_keeps_most_recent(tmp_path):
    w = work_copy(tmp_path)
    p = w / "inputs" / "contacts.csv"
    acct = next(r for r in load_inputs(BUILD, CFG)["targets"])["account_id"]
    p.write_text("contact_id,account_id,name,title,department,location,reports_to,record_status,last_verified\n"
                 f"K1,{acct},Ana B.,Dispatcher,,X,,active,2026-01-01\nK2,{acct},ana b.,  dispatcher ,,X,,active,2026-05-01\n")
    r = load_inputs(w, CFG)
    assert [c["contact_id"] for c in r["contacts"]] == ["K2"]
    assert r["removed"][0]["reason"] == "duplicate"


def test_suppression_beats_other_problems(tmp_path):
    w = work_copy(tmp_path)
    acct = load_inputs(BUILD, CFG)["targets"][0]["account_id"]
    (w / "inputs" / "contacts.csv").write_text("contact_id,account_id,name,title,department,location,reports_to,record_status,last_verified\n"
                                               f"K1,{acct},Ana B.,Dispatcher,,X,,left_company,not-a-date\n")
    (w / "inputs" / "suppression.csv").write_text("suppression_id,contact_id,reason,note,added_date\nS1,K1,do_not_contact,,2026-01-01\n")
    r = load_inputs(w, CFG)
    assert [x["reason"] for x in r["removed"]] == ["suppressed_do_not_contact"] and not [q for q in r["quarantine"] if q["file"] == "contacts.csv"]


HEADER = "contact_id,account_id,name,title,department,location,reports_to,record_status,last_verified\n"


def _one_account(tmp_path, rows, suppression):
    w = work_copy(tmp_path)
    acct = load_inputs(BUILD, CFG)["targets"][0]["account_id"]
    (w / "inputs" / "contacts.csv").write_text(HEADER + "".join(r.format(a=acct) + "\n" for r in rows))
    (w / "inputs" / "suppression.csv").write_text("suppression_id,contact_id,reason,note,added_date\n" + "".join(f"S{i},{x},2026-01-01\n" for i, x in enumerate(suppression)).replace(",2026", ",,2026"))
    return load_inputs(w, CFG)


def test_second_row_of_a_suppressed_person_is_removed_too(tmp_path):
    r = _one_account(tmp_path, ["K1,{a},Ana B.,Head of Ops,,X,,active,2026-10-01", "K2,{a},ana  b.,HEAD OF OPS,,X,,active,2026-09-01", "K3,{a},Ben C.,Dispatcher,,X,,active,2026-10-01"],
                     ["K1,do_not_contact"])
    assert [c["contact_id"] for c in r["contacts"]] == ["K3"]
    assert {x["contact_id"]: x["reason"] for x in r["removed"]} == {"K1": "suppressed_do_not_contact", "K2": "suppressed_do_not_contact"}


def test_suppression_row_with_an_unreadable_reason_still_suppresses(tmp_path):
    r = _one_account(tmp_path, ["K1,{a},Ana B.,Head of Ops,,X,,active,2026-10-01", "K3,{a},Ben C.,Dispatcher,,X,,active,2026-10-01"], ["K1,never email"])
    assert [c["contact_id"] for c in r["contacts"]] == ["K3"]
    assert any("suppressed anyway" in q["reason"] for q in r["quarantine"] if q["file"] == "suppression.csv")


def test_suppression_matches_ids_in_any_case_with_stray_spaces(tmp_path):
    r = _one_account(tmp_path, ["K1,{a},Ana B.,Head of Ops,,X,,active,2026-10-01"], [" k1 ,do_not_contact"])
    assert r["contacts"] == [] and r["removed"][0]["reason"] == "suppressed_do_not_contact"


def test_suppression_row_with_a_blank_reason_still_suppresses(tmp_path):
    r = _one_account(tmp_path, ["K1,{a},Ana B.,Head of Ops,,X,,active,2026-10-01"], ["K1,"])
    assert r["contacts"] == []
