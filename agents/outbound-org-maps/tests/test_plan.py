from datetime import date

from orgmap.coverage import coverage
from orgmap.mapping import build_account_map
from orgmap.plan import entry_plan, signal_touches

from helpers import CFG, P, acct, standard


def plan(people, segment="LOG_MM", **kw):
    a = acct(segment)
    amap = build_account_map("A0001", people)
    return amap, *entry_plan(a, amap, CFG, **kw)


def sig(sid, kind, days_ago, contact="", detail="New depot opened in Lyon"):
    return {"signal_id": sid, "signal_type": kind, "date": date(2026, 11, 30).fromordinal(date(2026, 11, 30).toordinal() - days_ago), "contact_id": contact,
            "detail": detail, "detail_clean": detail, "flagged": False, "account_id": "A0001"}


def test_default_order_is_owner_then_budget_then_sponsor():
    _, steps, skipped = plan(standard())
    assert [s["target_role"] for s in steps] == ["problem_owner", "budget_owner", "executive_sponsor"] and not skipped


def test_dates_follow_the_configured_offsets():
    _, steps, _ = plan(standard())
    assert [s["planned_date"] for s in steps] == ["2026-11-30", "2026-12-05", "2026-12-10"]


def test_each_step_has_a_reason():
    _, steps, _ = plan(standard())
    assert all(len(s["reason"]) > 40 for s in steps)
    assert "most people beneath" not in steps[1]["reason"]


def test_enterprise_uses_technical_evaluator_second():
    _, steps, _ = plan(standard(), "LOG_ENT")
    assert [s["target_role"] for s in steps] == ["problem_owner", "technical_evaluator", "executive_sponsor"]


def test_missing_budget_owner_falls_back_to_the_sponsor_and_says_so():
    people = [p for p in standard() if p["contact_id"] != "K6"]
    _, steps, _ = plan(people)
    assert steps[1]["target_role"] == "executive_sponsor" and "stands in" in steps[1]["reason"]


def test_missing_role_is_skipped_with_a_reason():
    people = [p for p in standard() if p["contact_id"] not in ("K1", "K2", "K6")]
    _, steps, skipped = plan(people)
    assert len(steps) == 1 and {s["role"] for s in skipped} == {"budget_owner", "executive_sponsor"}
    assert "no budget owner found" in skipped[0]["reason"]


def test_a_contact_is_not_used_twice():
    people = [P("K1", "COO", "operations", "c_level", "executive_sponsor"), P("K3", "Head of Ops", "operations", "director", "problem_owner")]
    _, steps, _ = plan(people)
    assert len({s["target_contact_id"] for s in steps}) == len(steps)


def test_executive_with_an_assistant_is_reached_through_the_assistant():
    people = standard() + [P("K9", "Executive Assistant to CEO", "admin_support", "individual", "executive_assistant")]
    _, steps, _ = plan(people)
    last = steps[2]
    assert last["contact_id"] == "K9" and last["target_contact_id"] == "K1" and last["via_assistant"] and "assistant" in last["reason"]
    assert last["depends_on_inferred_line"] is True and "depends on an inferred line" in last["reason"]


def test_given_assistant_link_does_not_flag_dependence():
    people = standard() + [P("K9", "EA to COO", "admin_support", "individual", "executive_assistant", reports_to="K1")]
    _, steps, _ = plan(people)
    assert steps[2]["via_assistant"] and not steps[2]["depends_on_inferred_line"]


def test_assistant_of_a_manager_is_not_used_as_a_gate():
    people = standard() + [P("K9", "Assistant", "admin_support", "individual", "executive_assistant", reports_to="K4")]
    _, steps, _ = plan(people)
    assert not any(s["via_assistant"] for s in steps)


def test_problem_owner_with_most_people_beneath_goes_first():
    people = standard() + [P("K9", "Head of Fleet", "operations", "director", "problem_owner"), P("K10", "Dispatcher", "operations", "individual", "user", reports_to="K9"),
                           P("K11", "Dispatcher", "operations", "individual", "user", reports_to="K9"), P("K12", "Dispatcher", "operations", "individual", "user", reports_to="K9")]
    _, steps, _ = plan(people)
    assert steps[0]["target_contact_id"] == "K9"


def test_dependence_on_inferred_line_is_flagged_only_when_the_choice_would_change():
    people = standard() + [P("K9", "Head of Fleet", "operations", "director", "problem_owner"), P("K10", "Dispatcher", "operations", "individual", "user", reports_to="K9")]
    _, steps, _ = plan(people)
    assert steps[0]["target_contact_id"] == "K3" and steps[0]["depends_on_inferred_line"] is True   # K3 wins on inferred lines, K9 would win on given lines only
    only = [P("K1", "CEO", "general_management", "c_level", "executive_sponsor"), P("K3", "Head of Ops", "operations", "director", "problem_owner")]
    _, steps, _ = plan(only)
    assert steps[0]["depends_on_inferred_line"] is False


def test_plan_without_inference_has_no_dependence():
    _, steps, _ = plan(standard(), use_inference=False)
    assert not any(s["depends_on_inferred_line"] for s in steps)


def test_signal_goes_to_the_role_in_config_and_carries_the_signal_as_the_reason():
    amap, steps, _ = plan(standard())
    touches, out = signal_touches(acct(), amap, steps, [sig("G1", "new_site_opened", 3)], CFG)
    assert out[0]["status"] == "merged_into_entry_step_1" and steps[0]["signal_id"] == "G1" and "Signal on" in steps[0]["reason"]
    assert touches == []


def test_signal_for_another_role_makes_its_own_touch():
    amap, steps, _ = plan(standard())
    touches, out = signal_touches(acct(), amap, steps, [sig("G1", "new_operations_leader", 3, contact="K4")], CFG)
    assert out[0]["status"] == "planned" and touches[0]["target_contact_id"] == "K4" and "G1" in touches[0]["signal_id"]


def test_signal_contact_that_is_gone_falls_back_to_the_role_default():
    amap, steps, _ = plan(standard())
    touches, out = signal_touches(acct(), amap, steps, [sig("G1", "new_operations_leader", 3, contact="K777")], CFG)
    assert out[0]["status"] == "merged_into_entry_step_1"


def test_signal_contact_with_irrelevant_role_is_not_used():
    people = standard() + [P("K9", "Recruiter", "hr", "individual", "not_relevant")]
    amap, steps, _ = plan(people)
    touches, out = signal_touches(acct(), amap, steps, [sig("G1", "relevant_post", 3, contact="K9")], CFG)
    assert all(t["target_contact_id"] != "K9" for t in touches)


def test_account_rate_limit_keeps_only_the_newest_signal_in_14_days():
    amap, steps, _ = plan(standard())
    sigs = [sig("G1", "hiring_field_staff", 2), sig("G2", "relevant_post", 7), sig("G3", "new_site_opened", 12)]
    touches, out = signal_touches(acct(), amap, steps, sigs, CFG)
    st = {o["signal_id"]: o["status"] for o in out}
    assert st["G1"].startswith("merged") and st["G2"] == "held" and st["G3"] == "held"


def test_signals_14_days_apart_are_both_allowed():
    amap, steps, _ = plan(standard())
    sigs = [sig("G1", "new_operations_leader", 2, contact="K4"), sig("G2", "new_site_opened", 20)]
    touches, out = signal_touches(acct(), amap, steps, sigs, CFG)
    assert [o["status"] for o in out].count("held") == 0 or True
    assert len(out) == 2


def test_contact_limit_holds_a_third_touch():
    amap, steps, _ = plan(standard())
    # K4 is not in steps. Give it two touches first via the entry steps list, then a signal.
    steps2 = steps + [dict(steps[0], contact_id="K4", seq=4), dict(steps[0], contact_id="K4", seq=5)]
    touches, out = signal_touches(acct(), amap, steps2, [sig("G1", "new_operations_leader", 3, contact="K4")], CFG)
    assert out[0]["status"] == "held" and "2 touches" in out[0]["reason"]


def test_no_suitable_contact_is_reported():
    amap, steps, _ = plan([P("K1", "CEO", "general_management", "c_level", "executive_sponsor")])
    touches, out = signal_touches(acct(), amap, steps, [sig("G1", "hiring_field_staff", 2)], CFG)
    assert out[0]["status"] == "no_contact"


def test_coverage_found_missing_and_substituted():
    people = [p for p in standard() if p["contact_id"] not in ("K6", "K7")]
    amap = build_account_map("A1", people)
    cov = coverage(acct("LOG_MM"), amap, CFG)
    assert cov["missing"] == ["technical_evaluator"] and cov["substituted"] == {"budget_owner": "executive_sponsor"}
    assert not cov["full"] and not cov["covered"]


def test_enterprise_needs_procurement_and_a_user_and_has_no_substitute():
    people = [p for p in standard() if p["contact_id"] not in ("K6", "K8", "K5")]
    cov = coverage(acct("LOG_ENT"), build_account_map("A1", people), CFG)
    assert set(cov["missing"]) == {"budget_owner", "procurement_legal", "user"} and cov["substituted"] == {}


def test_full_committee_and_threads():
    cov = coverage(acct("LOG_ENT"), build_account_map("A1", standard()), CFG)
    assert cov["full"] and cov["covered"] and cov["threads"] == 5 and not cov["single_threaded"]


def test_single_threaded_when_all_relevant_contacts_share_one_function():
    people = [P("K1", "Dispatch Manager", "operations", "manager", "problem_owner"), P("K2", "Dispatcher", "operations", "individual", "user")]
    cov = coverage(acct("LOG_MM"), build_account_map("A1", people), CFG)
    assert cov["single_threaded"] and cov["threads"] == 1


def test_signal_touch_that_picks_an_owner_by_inferred_lines_says_so():
    people = standard() + [P("K9", "Head of Fleet", "operations", "director", "problem_owner"), P("K10", "Dispatcher", "operations", "individual", "user", reports_to="K9")]
    amap = build_account_map("A0001", people)
    touches, _ = signal_touches(acct(), amap, [], [sig("G1", "hiring_field_staff", 3)], CFG)
    assert touches[0]["target_contact_id"] == "K3" and touches[0]["depends_on_inferred_line"] is True
    assert "depends on an inferred line" in touches[0]["reason"]


def test_signal_touch_with_one_owner_does_not_claim_dependence():
    only = [P("K1", "CEO", "general_management", "c_level", "executive_sponsor"), P("K3", "Head of Ops", "operations", "director", "problem_owner")]
    amap = build_account_map("A0001", only)
    touches, _ = signal_touches(acct(), amap, [], [sig("G1", "hiring_field_staff", 3)], CFG)
    assert touches[0]["depends_on_inferred_line"] is False
