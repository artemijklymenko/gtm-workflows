from datetime import date, timedelta

from dqmon.ledger import Ledger
from dqmon.scan import fid


def f(rule="DEAL-STALE", rec="D1", owner="R04"):
    return {"finding_id": fid(rule, rec), "rule_id": rule, "object": "deal", "record": rec, "score_object": "deal", "score_record": rec,
            "severity": "medium", "owner": owner, "detail": "x"}


D0 = date(2026, 11, 1)


def test_same_problem_on_two_days_is_one_finding_with_age_two():
    L = Ledger()
    L.update(D0, [f()], [], {})
    L.update(D0 + timedelta(days=1), [f()], [], {})
    assert len(L.rows) == 1
    assert L.age(f()["finding_id"], D0 + timedelta(days=1)) == 2
    assert L.rows[f()["finding_id"]]["first_seen"] == "2026-11-01"


def test_closing_records_the_reason():
    L = Ledger()
    L.update(D0, [f()], [], {})
    L.update(D0 + timedelta(days=1), [], [], {"edit": {f()["finding_id"]}})
    r = L.rows[f()["finding_id"]]
    assert (r["status"], r["closed_by"], r["closed_on"]) == ("closed", "owner", "2026-11-02")
    assert not L.open_ids


def test_other_change_is_the_default_reason():
    L = Ledger()
    L.update(D0, [f()], [], {})
    L.update(D0 + timedelta(days=1), [], [], {})
    assert L.rows[f()["finding_id"]]["closed_by"] == "other change"


def test_a_finding_that_returns_keeps_its_id_and_counts_an_episode():
    L = Ledger()
    L.update(D0, [f()], [], {})
    L.update(D0 + timedelta(days=1), [], [], {})
    L.update(D0 + timedelta(days=5), [f()], [], {})
    r = L.rows[f()["finding_id"]]
    assert (r["episodes"], r["status"], r["episode_start"], r["first_seen"]) == (2, "open", "2026-11-06", "2026-11-01")
    assert L.age(f()["finding_id"], D0 + timedelta(days=5)) == 1


def test_auto_fixed_finding_is_recorded_as_closed_the_same_day():
    L = Ledger()
    L.update(D0, [], [f("ACC-COUNTRY-VARIANT", "A1")], {})
    r = L.rows[fid("ACC-COUNTRY-VARIANT", "A1")]
    assert (r["status"], r["closed_by"], r["first_seen"], r["closed_on"]) == ("closed", "auto-fix", "2026-11-01", "2026-11-01")


def test_open_finding_cleared_by_auto_fix_is_closed_by_auto_fix_once():
    L = Ledger()
    L.update(D0, [f("ACC-COUNTRY-VARIANT", "A1")], [], {})
    L.update(D0 + timedelta(days=1), [], [f("ACC-COUNTRY-VARIANT", "A1")], {})
    r = L.rows[fid("ACC-COUNTRY-VARIANT", "A1")]
    assert (r["closed_by"], r["episodes"]) == ("auto-fix", 1)


def test_merge_is_the_reason_when_a_record_was_merged():
    L = Ledger()
    L.update(D0, [f("ACC-DUP-LIKELY", "A1|A2")], [], {})
    L.update(D0 + timedelta(days=1), [], [], {"merge": {"A1", "A2"}})
    assert L.rows[fid("ACC-DUP-LIKELY", "A1|A2")]["closed_by"] == "merge"
