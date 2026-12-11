import datetime as dt

import pytest

from helpers import CUSTOMER, DEAL, MATCHED, WEBINAR, StubCRM, cfg, reg
from webinarflow.clock import Clock
from webinarflow.compose import opening_line, question_topic
from webinarflow.pipeline import allocate_sdr
from webinarflow.route import plan, sdr_for
from webinarflow.score import engagement, is_engaged

C = cfg()
LISTS = {"dnc": [], "dnc_emails": set(), "dnc_domains": set(), "escalations": [], "touches": []}


def eng(**kw):
    return engagement(reg(**kw), 60, C)


def test_score_formula_matches_config_and_caps_at_100():
    full = eng(minutes=60, question="Q?", poll_replacing="yes", poll_timeline="within_3_months")
    assert full["score"] == 100.0 and full["band"] == "high"
    assert eng(minutes=30)["score"] == 45.0                      # 30 for attending, 15 for half the time
    assert eng(minutes=0, attended=False)["score"] == 0.0 and eng(attended=False, minutes=0)["band"] == "none"
    assert eng(minutes=60, question="Q?")["score"] == 75.0


@pytest.mark.parametrize("field,low,high", [("minutes", 10, 50), ("question", "", "Q?"), ("poll_replacing", "no", "yes"), ("poll_timeline", "six_to_twelve_months", "within_3_months")])
def test_score_rises_with_each_input(field, low, high):
    assert eng(**{field: low})["score"] < eng(**{field: high})["score"]


def test_config_poll_keys_are_strings_not_booleans():
    assert set(C["score"]["replacing_tool"]) == {"yes", "evaluating", "no", "not_sure"}


def test_a_no_show_scores_zero_even_with_poll_data():
    assert eng(attended=False, minutes=0, poll_replacing="yes", question="Q?")["score"] == 0.0


def test_unrecognised_poll_answers_score_zero_and_are_listed():
    e = eng(poll_replacing="soon")
    assert e["parts"]["replacing_tool"] == 0.0 and e["unrecognised"] == ["poll_replacing=soon"]


def test_bands_use_config_cut_points():
    assert eng(minutes=59)["band"] == "medium" and eng(minutes=6)["band"] == "low" and eng(minutes=60)["band"] == "high"
    assert eng(minutes=60, question="Q?")["band"] == "high"


def test_engaged_rule_can_be_switched_to_attended_only():
    low = eng(minutes=6)
    assert not is_engaged(reg(minutes=6), low, C)
    c2 = {**C, "score": {**C["score"], "engaged_rule": "attended"}}
    assert is_engaged(reg(minutes=6), low, c2)


# ---- routing
def rec(cls_extra, **regkw):
    r = reg(**regkw)
    cls = {"category": "target_account", "reason": "x", "account_id": "A1", "deal": None, "customer": None, "segment_id": "LOG_MM", "vertical": "Logistics"}
    cls.update(cls_extra)
    return {"person_key": r["person_key"], "reg": r, "match": MATCHED, "cls": cls, "eng": engagement(r, 60, C), "topic": ""}


def go(cls_extra, lists=None, crm=None, **regkw):
    return plan(rec(cls_extra, **regkw), lists or LISTS, WEBINAR, crm or StubCRM(), C)


def test_open_deal_attendee_gets_an_ae_task_that_quotes_the_question():
    out = go({"category": "open_deal", "deal": DEAL}, question="How is pricing structured for about 80 field workers?", minutes=40)
    a = out["actions"][0]
    assert a["kind"] == "ae_task" and a["owner_id"] == "R04" and a["priority"] == "high"
    assert '"How is pricing structured for about 80 field workers?"' in a["body"] and "D1" in a["body"] and "Proposal" in a["body"]


def test_open_deal_no_show_gets_a_note_and_the_no_show_nurture_not_a_task():
    out = go({"category": "open_deal", "deal": DEAL}, attended=False, minutes=0)
    assert [a["kind"] for a in out["actions"]] == ["ae_note", "nurture_no_show"]


def test_open_deal_at_a_customer_also_notes_the_csm():
    out = go({"category": "open_deal", "deal": DEAL, "customer": CUSTOMER})
    assert [a["kind"] for a in out["actions"]] == ["ae_task", "csm_note"] and out["actions"][1]["owner_id"] == "R18"


def test_customer_gets_a_note_and_a_question_becomes_a_task():
    plain = go({"category": "customer", "customer": CUSTOMER})
    assert [a["kind"] for a in plain["actions"]] == ["csm_note"]
    asked = go({"category": "customer", "customer": CUSTOMER}, question="The export failed last week, who is the contact for that?")
    assert [a["kind"] for a in asked["actions"]] == ["csm_note", "csm_task"] and asked["actions"][1]["owner_id"] == "R18"


def test_engaged_target_goes_to_the_sdr_for_the_segment_with_an_opening_line():
    out = go({}, minutes=50, question="Is a pilot with one depot first possible?")
    a = out["actions"][0]
    assert a["kind"] == "sdr_task" and a["owner_id"] == "R12" and a["pool"] == "sdr" and "Suggested opening: You asked" in a["body"]


def test_low_engagement_and_no_show_go_to_the_two_nurture_tracks():
    assert go({}, minutes=3)["actions"][0]["kind"] == "nurture_attended"
    assert go({}, attended=False, minutes=0)["actions"][0]["kind"] == "nurture_no_show"


@pytest.mark.parametrize("cat", ["outside_profile", "competitor", "student_or_job_seeker"])
def test_no_sales_follow_up_for_outside_competitor_and_student_with_a_reason(cat):
    out = go({"category": cat, "reason": "why", "account_id": ""}, minutes=60, question="Q?")
    assert out["actions"] == [] and out["follow_up"] == "no_follow_up_why"


def test_unknown_is_held_for_review():
    out = go({"category": "unknown", "reason": "unknown_personal_domain", "account_id": ""}, minutes=60)
    assert out["actions"] == [] and out["follow_up"].startswith("held_for_review")


def test_do_not_contact_blocks_everything():
    lists = {**LISTS, "dnc_emails": {"a.b@firm.example"}}
    out = go({"category": "open_deal", "deal": DEAL, "customer": CUSTOMER}, lists)
    assert out["actions"] == [] and out["suppression"] == "do_not_contact" and out["follow_up"] == "suppressed_do_not_contact"
    out = go({}, {**LISTS, "dnc_domains": {"firm.example"}})
    assert out["suppression"] == "do_not_contact"


def test_open_escalation_blocks_sales_and_nurture_but_keeps_the_csm():
    lists = {**LISTS, "escalations": [{"account_id": "A1", "opened_on": "2026-02-01", "closed_on": "", "status": "open"}]}
    assert go({}, lists, minutes=50)["actions"] == []
    out = go({"category": "customer", "customer": CUSTOMER}, lists, question="Q?")
    assert [a["kind"] for a in out["actions"]] == ["csm_note", "csm_task"] and out["suppression"] == "open_escalation"


def test_resolved_or_future_escalations_do_not_suppress():
    done = {**LISTS, "escalations": [{"account_id": "A1", "opened_on": "2026-01-01", "closed_on": "2026-02-01", "status": "resolved"}]}
    future = {**LISTS, "escalations": [{"account_id": "A1", "opened_on": "2026-03-01", "closed_on": "", "status": "open"}]}
    closed_later = {**LISTS, "escalations": [{"account_id": "A1", "opened_on": "2026-02-01", "closed_on": "2026-02-20", "status": "escalated"}]}
    assert go({}, done, minutes=50)["suppression"] == "" and go({}, future, minutes=50)["suppression"] == ""
    assert go({}, closed_later, minutes=50)["suppression"] == "open_escalation"


def test_recent_touch_by_the_same_team_turns_the_task_into_a_note():
    lists = {**LISTS, "touches": [{"email": "a.b@firm.example", "team": "SDR", "touched_on": "2026-02-14"}]}
    out = go({}, lists, minutes=50)
    assert [a["kind"] for a in out["actions"]] == ["sdr_note_recent_touch"] and out["suppression"] == "recent_touch"
    assert "pool" in out["actions"][0] and out["actions"][0]["pool"] == ""


def test_recent_touch_by_another_team_or_long_ago_does_not_suppress():
    other = {**LISTS, "touches": [{"email": "a.b@firm.example", "team": "AE", "touched_on": "2026-02-14"}]}
    old = {**LISTS, "touches": [{"email": "a.b@firm.example", "team": "SDR", "touched_on": "2026-02-10"}]}
    assert go({}, other, minutes=50)["actions"][0]["kind"] == "sdr_task"
    assert go({}, old, minutes=50)["actions"][0]["kind"] == "sdr_task"


def test_recent_touch_by_marketing_drops_the_nurture():
    lists = {**LISTS, "touches": [{"email": "a.b@firm.example", "team": "MKT", "touched_on": "2026-02-16"}]}
    assert go({}, lists, minutes=3)["actions"] == []


def test_suppression_order_dnc_then_escalation_then_touch():
    lists = {**LISTS, "dnc_emails": {"a.b@firm.example"}, "escalations": [{"account_id": "A1", "opened_on": "2026-02-01", "closed_on": "", "status": "open"}],
             "touches": [{"email": "a.b@firm.example", "team": "SDR", "touched_on": "2026-02-16"}]}
    assert go({}, lists, minutes=50)["suppression"] == "do_not_contact"
    lists["dnc_emails"] = set()
    assert go({}, lists, minutes=50)["suppression"] == "open_escalation"


def test_sdr_for_segment():
    assert sdr_for("LOG_ENT", C) == "R12" and sdr_for("HC_MM", C) == "R15" and sdr_for("NOPE", C) == ""


# ---- opening line
def test_opening_line_uses_only_what_the_person_did_and_said():
    r = reg(minutes=55, question="Does it flag overtime before it happens?", poll_replacing="evaluating", poll_timeline="within_3_months", poll_current_tool="spreadsheets")
    line = opening_line(r, "Test webinar", 60)
    assert '"Does it flag overtime before it happens?"' in line and "evaluating a new tool" in line and "within three months" in line and "spreadsheets" in line
    quiet = opening_line(reg(minutes=10), "Test webinar", 60)
    assert quiet == 'You joined the webinar "Test webinar". Would a short call help?'
    assert "replacing" not in quiet and "decide" not in quiet and "asked" not in quiet


def test_opening_line_claims_a_long_stay_only_at_80_percent():
    assert "stayed for most" not in opening_line(reg(minutes=47), "T", 60)
    assert "stayed for most" in opening_line(reg(minutes=48), "T", 60)


def test_opening_line_has_no_first_person_words():
    import re
    line = opening_line(reg(minutes=55, question="Q?", poll_replacing="yes", poll_timeline="within_3_months", poll_current_tool="in_house_tool"), "T", 60)
    assert not re.search(r"\b(I|we|our|us|my)\b", line)


def test_question_topics_by_first_matching_keyword():
    assert question_topic("What does it cost to add 60 more users?", C) == "pricing"
    assert question_topic("Can it enforce rest periods between shifts?", C) == "overtime_and_rules"
    assert question_topic("Will the slides be shared?", C) == "other" and question_topic("", C) == ""


# ---- the SDR cap and the clock
def test_cap_is_never_exceeded_and_overflow_is_ranked_and_nothing_is_lost():
    clock = Clock(C)
    items = [(f"k{i}", "R12", (-float(100 - i), 0, f"k{i}")) for i in range(20)] + [("z1", "R13", (-50.0, 0, "z1"))]
    out = allocate_sdr(items, {}, dt.datetime(2026, 2, 17, 11, 30), clock, 8)
    assert len(out) == 21
    per_day = {}
    for k, t in out.items():
        if k.startswith("k"):
            per_day[t.date()] = per_day.get(t.date(), 0) + 1
    assert max(per_day.values()) == 8 and sorted(per_day.values()) == [4, 8, 8]
    assert all(out[f"k{i}"] <= out[f"k{i + 1}"] for i in range(19))      # best rank first
    assert out["k0"] == dt.datetime(2026, 2, 17, 11, 30) and out["k8"] == dt.datetime(2026, 2, 18, 9, 0) and out["z1"] == out["k0"]


def test_frozen_tasks_use_up_the_cap():
    clock = Clock(C)
    out = allocate_sdr([("n1", "R12", (0, 0, "n1"))], {("R12", "2026-02-17"): 8}, dt.datetime(2026, 2, 17, 11, 30), clock, 8)
    assert out["n1"] == dt.datetime(2026, 2, 18, 9, 0)


def test_clock_counts_working_hours_only():
    c = Clock(C)
    assert c.working_minutes(dt.datetime(2026, 2, 17, 11, 0), dt.datetime(2026, 2, 17, 12, 30)) == 90
    assert c.working_minutes(dt.datetime(2026, 2, 17, 17, 0), dt.datetime(2026, 2, 18, 9, 30)) == 60            # 30 minutes each side of the night
    assert c.working_minutes(dt.datetime(2026, 2, 20, 17, 0), dt.datetime(2026, 2, 23, 9, 30)) == 60            # the weekend counts for nothing
    assert c.working_minutes(dt.datetime(2026, 2, 17, 12, 0), dt.datetime(2026, 2, 17, 11, 0)) == 0


def test_next_open_and_late_arrival_skip_weekends():
    c = Clock(C)
    assert c.next_open(dt.datetime(2026, 2, 17, 18, 0)) == dt.datetime(2026, 2, 18, 9, 0)
    assert c.next_open(dt.datetime(2026, 2, 21, 12, 0)) == dt.datetime(2026, 2, 23, 9, 0)
    assert c.next_open(dt.datetime(2026, 2, 17, 7, 0)) == dt.datetime(2026, 2, 17, 9, 0)
    assert c.late_arrival(dt.datetime(2026, 2, 20, 16, 0)) == dt.datetime(2026, 2, 23, 14, 0)
    assert c.next_batch(dt.datetime(2026, 2, 17, 11, 30)) == dt.datetime(2026, 2, 18, 9, 0)
    assert c.next_batch(dt.datetime(2026, 2, 17, 7, 30)) == dt.datetime(2026, 2, 17, 9, 0)


def test_run_end_is_start_plus_a_row_based_duration():
    c = Clock(C)
    assert c.run_end(dt.datetime(2026, 2, 17, 11, 20), 300) == dt.datetime(2026, 2, 17, 11, 29)
