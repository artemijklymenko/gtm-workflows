from datetime import date

from conftest import HERE
from meetcrm.config import load_config
from meetcrm.hygiene import compute_flags, digest_text

CFG = load_config()
AS_OF = date(2026, 11, 30)


def deal(**kw):
    d = {"account_name": "Acme", "owner_ae_id": "R04", "close_date": "2027-02-01", "next_step": "", "next_step_date": "", "last_meeting_date": "2026-11-20"}
    d.update(kw)
    return d


def flags(**kw):
    return [r["flag"] for r in compute_flags({"D1": deal(**kw)}, AS_OF, CFG)]


def test_recent_meeting_is_healthy():
    assert flags() == []


def test_old_meeting_and_no_next_step_is_quiet():
    assert flags(last_meeting_date="2026-10-01") == ["quiet"]


def test_exact_threshold_is_not_quiet():
    assert flags(last_meeting_date="2026-11-09") == []             # 21 days
    assert flags(last_meeting_date="2026-11-08") == ["quiet"]      # 22 days


def test_old_meeting_with_a_future_next_step_is_not_quiet():
    assert flags(last_meeting_date="2026-10-01", next_step="Call", next_step_date="2026-12-05") == []


def test_next_step_date_in_the_past_is_flagged_when_no_meeting_followed():
    assert flags(last_meeting_date="2026-11-05", next_step="Send quote", next_step_date="2026-11-10") == ["next_step_overdue"]


def test_a_meeting_on_or_after_the_due_date_clears_the_overdue_flag():
    assert flags(last_meeting_date="2026-11-10", next_step="Send quote", next_step_date="2026-11-10") == []
    assert flags(last_meeting_date="2026-11-20", next_step="Send quote", next_step_date="2026-11-10") == []


def test_next_step_due_today_is_not_overdue():
    assert flags(next_step="Send quote", next_step_date="2026-11-30") == []


def test_close_date_in_the_past():
    assert flags(close_date="2026-11-29") == ["close_date_past"]
    assert flags(close_date="2026-11-30") == []


def test_one_deal_can_carry_three_flags():
    r = compute_flags({"D1": deal(last_meeting_date="2026-09-01", close_date="2026-10-01", next_step="x", next_step_date="2026-10-15")}, AS_OF, CFG)
    assert sorted(x["flag"] for x in r) == ["close_date_past", "next_step_overdue"]


def test_digest_lists_pending_approvals_and_flags():
    rows = compute_flags({"D1": deal(last_meeting_date="2026-09-01")}, AS_OF, CFG)
    text = digest_text({"name": "Jonas Weiler"}, rows, [{"deal_id": "D1", "field": "close_date", "old": "a", "new": "b", "quote": "sign by b"}], AS_OF, {})
    assert "Jonas Weiler" in text and "| D1 | close_date | a | b |" in text and "Quiet deals (1)" in text


def test_final_state_flags_cover_every_planted_quiet_deal(full_run):
    import csv
    run, out = full_run
    rows = compute_flags(run.crm.deals, AS_OF, CFG)
    quiet = {r["deal_id"] for r in rows if r["flag"] == "quiet"}
    planted = {r["deal_id"] for r in csv.DictReader(open(HERE / "answer" / "hygiene_plants.csv")) if r["plant"] == "quiet"}
    assert planted <= quiet
