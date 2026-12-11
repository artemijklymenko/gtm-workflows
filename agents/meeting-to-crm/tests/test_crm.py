import csv

import pytest
from agentkit.clock import FixedClock
from conftest import HERE
from meetcrm.crm import CrmError, CrmStandIn, StaleWrite


@pytest.fixture
def crm():
    rows = list(csv.DictReader(open(HERE / "inputs" / "crm_start.csv")))[:3]
    return CrmStandIn(rows, FixedClock("2026-11-30"))


def prop(crm, action, payload, pid="P-0001"):
    did = next(iter(crm.deals))
    return {"id": pid, "action": action, "payload": {"deal_id": did, "note_id": "N-001", **payload}, "decided_by": "auto"}


def test_close_date_write_records_history(crm):
    did = next(iter(crm.deals))
    old = crm.deals[did]["close_date"]
    crm.write(prop(crm, "crm_update_close_date", {"old": old, "new": "2027-02-01"}))
    assert crm.deals[did]["close_date"] == "2027-02-01"
    h = crm.history[-1]
    assert (h["field"], h["old"], h["new"], h["source_note"], h["proposal_id"]) == ("close_date", old, "2027-02-01", "N-001", "P-0001")


def test_the_same_proposal_twice_changes_nothing(crm):
    p = prop(crm, "crm_set_next_step", {"text": "send quote", "date": "2026-12-10"})
    crm.write(p)
    n = len(crm.history)
    again = crm.write(p)
    assert again["skipped"] == "already applied" and len(crm.history) == n


def test_stale_old_value_is_refused(crm):
    did = next(iter(crm.deals))
    with pytest.raises(StaleWrite):
        crm.write(prop(crm, "crm_update_close_date", {"old": "1999-01-01", "new": "2027-02-01"}))
    assert crm.history == []


def test_stale_seats_and_amount_are_refused(crm):
    with pytest.raises(StaleWrite):
        crm.write(prop(crm, "crm_update_seats", {"old": -1, "new": 10}))
    with pytest.raises(StaleWrite):
        crm.write(prop(crm, "crm_update_amount", {"old": -1, "new": 10}))


def test_unknown_deal_and_action(crm):
    with pytest.raises(CrmError):
        crm.write({"id": "P-0002", "action": "crm_update_close_date", "payload": {"deal_id": "D404"}, "decided_by": "auto"})
    with pytest.raises(CrmError):
        crm.write(prop(crm, "crm_delete_deal", {}, "P-0003"))


def test_meeting_log_only_moves_the_last_meeting_forward(crm):
    did = next(iter(crm.deals))
    crm.write(prop(crm, "crm_log_meeting", {"meeting_date": "2026-10-10", "summary": "A. B."}, "P-0004"))
    crm.write(prop(crm, "crm_log_meeting", {"meeting_date": "2026-09-30", "summary": "C. D."}, "P-0005"))
    assert crm.deals[did]["last_meeting_date"] == "2026-10-10" and crm.deals[did]["meetings_logged"] == 2


def test_stakeholder_role_update_replaces_the_old_entry(crm):
    did = next(iter(crm.deals))
    crm.write(prop(crm, "crm_add_stakeholder", {"text": "Maren T", "role": "champion"}, "P-0006"))
    crm.write(prop(crm, "crm_add_stakeholder", {"text": "Maren T", "role": "budget_owner"}, "P-0007"))
    assert [s for s in crm.deals[did]["stakeholders"] if s.startswith("Maren")] == ["Maren T:budget_owner"]


def test_risk_and_competitor_do_not_duplicate(crm):
    did = next(iter(crm.deals))
    for i, pid in enumerate(("P-0008", "P-0009")):
        crm.write(prop(crm, "crm_add_risk", {"category": "legal_review"}, pid))
        crm.write(prop(crm, "crm_set_competitor", {"text": "C-02"}, pid + "x"))
    assert crm.deals[did]["risks"].count("legal_review") == 1 and crm.deals[did]["competitor"] == "C-02"


def test_history_timestamps_never_go_backwards(full_run):
    run, out = full_run
    ts = [h["ts"] for h in run.crm.history]
    assert ts == sorted(ts)
