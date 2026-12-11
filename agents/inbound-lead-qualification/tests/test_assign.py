from collections import Counter
from datetime import date, datetime, timedelta

import pytest

from leadqual.assign import Assigner
from leadqual.common import BUILD, load_config
from leadqual.crm import Crm
from leadqual.worktime import WorkCalendar

CFG = load_config()
TUE = datetime(2026, 10, 6, 10, 0)
NONE = {"account_id": "", "status": "none", "owner_ae": "", "deal_owner": "", "csm": "", "segment_id": ""}


def make(absences=None):
    crm = Crm(inputs_dir=BUILD / "inputs")
    crm.absences = {k: list(v) for k, v in (absences or {}).items()}
    cal = WorkCalendar(CFG, crm)
    return crm, cal, Assigner(crm, cal, CFG)


def acct(owner, seg="LOG_MM", status="known_prospect", deal_owner="", csm=""):
    return {"account_id": "A0001", "status": status, "owner_ae": owner, "deal_owner": deal_owner, "csm": csm, "segment_id": seg}


def one(a, route, t, match=NONE, seg="LOG_MM", sticky=None):
    return a.assign(route, t, t.date() if t.hour < 17 else t.date() + timedelta(days=1), match, seg, sticky)


def test_owner_in_work_keeps_the_lead():
    _, _, a = make()
    r = one(a, "ae_handoff", TUE, acct("R04"))
    assert (r["rep_id"], r["rule"], r["reason"]) == ("R04", "owner", "account owner")


def test_owner_on_leave_falls_back_to_coverage_and_says_why():
    _, _, a = make({"R04": [(date(2026, 10, 6), date(2026, 10, 8))]})
    r = one(a, "ae_handoff", TUE, acct("R04"))
    assert r["rep_id"] != "R04" and r["rule"] == "coverage_fallback" and "owner is out" in r["reason"]
    assert "LOG_MM" in make()[0].reps[r["rep_id"]].segments


def test_owner_who_left_is_replaced_by_coverage():
    _, _, a = make()
    r = one(a, "account_owner", datetime(2026, 11, 3, 10), acct("R11", status="customer"))
    assert r["rep_id"] != "R11" and "owner has left" in r["reason"]


def test_an_owner_before_the_leaving_date_still_owns():
    _, _, a = make()
    assert one(a, "ae_handoff", datetime(2026, 10, 29, 10), acct("R11"))["rep_id"] == "R11"


def test_open_deal_goes_to_the_deal_owner_not_the_account_owner():
    _, _, a = make()
    r = one(a, "account_owner", TUE, acct("R04", status="open_deal", deal_owner="R08"))
    assert r["rep_id"] == "R08"


def test_coverage_only_picks_aes_who_cover_the_segment():
    crm, _, a = make()
    for i in range(30):
        rep = one(a, "ae_handoff", TUE + timedelta(minutes=i), NONE, "FS_SMB")["rep_id"]
        assert "FS_SMB" in crm.reps[rep].segments


def test_rotation_is_within_one_assignment_across_reps_in_work():
    _, _, a = make()
    got = Counter(one(a, "ae_handoff", TUE + timedelta(minutes=i), NONE, "LOG_ENT")["rep_id"] for i in range(40))
    assert set(got) == {"R04", "R05", "R09"} and max(got.values()) - min(got.values()) <= 1


def test_a_rep_who_is_out_is_skipped_and_the_others_share_evenly():
    _, _, a = make({"R05": [(date(2026, 10, 1), date(2026, 10, 20))]})
    got = Counter(one(a, "ae_handoff", TUE + timedelta(minutes=i), NONE, "LOG_ENT")["rep_id"] for i in range(20))
    assert "R05" not in got and max(got.values()) - min(got.values()) <= 1


def test_a_new_rep_is_not_flooded_and_still_gets_a_fair_share():
    _, _, a = make()
    start = datetime(2026, 10, 19, 10)
    for rep in ("R04", "R08", "R11"):
        a.history[rep] = [start - timedelta(days=3, minutes=i) for i in range(6)]
    got = Counter(one(a, "ae_handoff", start + timedelta(minutes=i), NONE, "LOG_MM")["rep_id"] for i in range(8))
    assert got["R22"] == 2 and max(got.values()) == 2


def test_without_the_peer_median_rule_a_new_rep_would_take_everything():
    _, _, a = make()
    start = datetime(2026, 10, 19, 10)
    for rep in ("R04", "R08", "R11"):
        a.history[rep] = [start - timedelta(days=3, minutes=i) for i in range(6)]
    a.crm.reps["R22"].start = date(2026, 9, 1)
    got = Counter(one(a, "ae_handoff", start + timedelta(minutes=i), NONE, "LOG_MM")["rep_id"] for i in range(6))
    assert got["R22"] == 6


def test_a_rep_who_has_not_started_gets_nothing():
    _, _, a = make()
    got = {one(a, "ae_handoff", datetime(2026, 10, 14, 10) + timedelta(minutes=i), NONE, "LOG_MM")["rep_id"] for i in range(20)}
    assert "R22" not in got


def test_all_covering_aes_out_goes_to_the_manager():
    _, _, a = make({r: [(date(2026, 10, 1), date(2026, 10, 30))] for r in ("R06", "R07", "R10", "R05", "R08", "R04", "R09", "R11")})
    r = one(a, "ae_handoff", TUE, NONE, "FS_SMB")
    assert r["rule"] == "manager" and r["rep_id"] in ("R02", "R03", "R01")


def test_nobody_in_work_is_unassigned_with_a_reason():
    _, _, a = make({r: [(date(2026, 10, 1), date(2026, 10, 30))] for r in ("R06", "R07", "R10", "R02", "R03", "R01")})
    r = one(a, "ae_handoff", TUE, NONE, "FS_SMB")
    assert r["rep_id"] == "" and r["rule"] == "unassigned" and "no one in work" in r["reason"]


def test_sdr_rotation_skips_the_leaver_and_includes_the_new_sdr_after_the_start_date():
    _, _, a = make()
    before = {one(a, "sdr_qualify", datetime(2026, 10, 19, 10) + timedelta(minutes=i))["rep_id"] for i in range(16)}
    assert "R14" not in before and "R21" not in before
    a2 = make()[2]
    after = Counter(one(a2, "sdr_qualify", datetime(2026, 11, 4, 10) + timedelta(minutes=i))["rep_id"] for i in range(30))
    assert "R21" in after and "R14" not in after


def test_repeat_lead_goes_back_to_the_same_rep_when_in_work():
    _, _, a = make()
    assert one(a, "sdr_qualify", TUE, sticky="R13")["rep_id"] == "R13" and one(a, "sdr_qualify", TUE, sticky="R13")["rule"] == "sticky"


def test_sticky_rep_who_is_out_gets_a_fresh_pick():
    _, _, a = make({"R13": [(date(2026, 10, 6), date(2026, 10, 6))]})
    r = one(a, "sdr_qualify", TUE, sticky="R13")
    assert r["rep_id"] != "R13" and r["rule"] == "rotation"


def test_support_goes_to_the_customers_csm_or_another_when_out():
    _, _, a = make()
    assert one(a, "support_redirect", TUE, acct("R04", status="customer", csm="R18"))["rep_id"] == "R18"
    _, _, b = make({"R18": [(date(2026, 10, 6), date(2026, 10, 6))]})
    r = one(b, "support_redirect", TUE, acct("R04", status="customer", csm="R18"))
    assert r["rep_id"] in ("R19", "R20") and "CSM is out" in r["reason"]


def test_unmatched_support_uses_csm_rotation():
    _, _, a = make()
    assert one(a, "support_redirect", TUE)["reason"].endswith("no account matched")


def test_availability_is_judged_on_the_next_working_day_for_a_friday_evening_lead():
    _, _, a = make({"R04": [(date(2026, 10, 12), date(2026, 10, 13))], "R06": [(date(2026, 10, 9), date(2026, 10, 9))]})
    fri = datetime(2026, 10, 9, 19, 0)
    day = date(2026, 10, 13)                                  # 10 Oct and 11 Oct are a weekend, 12 Oct is a holiday
    r = a.assign("ae_handoff", fri, day, acct("R04"), "LOG_MM")
    assert r["rep_id"] != "R04" and "owner is out" in r["reason"]
    assert a.assign("ae_handoff", fri, day, acct("R06", "FS_SMB"), "FS_SMB")["rep_id"] == "R06"


@pytest.mark.parametrize("route", ["nurture", "discard"])
def test_no_rep_for_nurture_or_discard(route):
    _, _, a = make()
    assert one(a, route, TUE)["rep_id"] == ""


def test_assignment_counts_feed_the_next_pick():
    _, _, a = make()
    first = one(a, "ae_handoff", TUE, NONE, "LOG_ENT")["rep_id"]
    second = one(a, "ae_handoff", TUE + timedelta(minutes=1), NONE, "LOG_ENT")["rep_id"]
    assert first != second
