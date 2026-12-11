import math

import pytest

from health_priority import priority as pr

CFG = {
    "live_stages": ["Open", "Qualified", "Committed", "Built"],
    "min_built_requests": 2,
    "have_it_stages": ["Built", "Sold"],
    "retention": {"risk_weight": {"red": 1.0, "amber": 0.4, "green": 0.0, "too_new": 0.0}, "silent_decline_weight": 0.6},
    "expansion": {"healthy_weight": {"green": 1.0, "amber": 0.5, "red": 0.0, "too_new": 0.5}},
    "effort_exponent": 1.0,
    "mix_weights": {"retention": 0.5, "expansion": 0.5},
    "recommend": {"priority_hurdle_mix": 0.30, "effort_budget": 4, "decline_below_mix": 0.10, "min_value_score": 2.5,
                  "decline_large_customer_arr_eur": 100000, "decline_margin": 0.05},
}
CUSTOMERS = {
    "C1": {"status": "active", "arr_current_eur": 100000.0},
    "C2": {"status": "active", "arr_current_eur": 50000.0},
    "C3": {"status": "downgraded", "arr_current_eur": 20000.0},
    "C4": {"status": "churned", "arr_current_eur": 0.0, "arr_booked_eur": 40000.0},
}
HEALTH = {"C1": {"band": "red", "silent_decline": False}, "C2": {"band": "green", "silent_decline": False},
          "C3": {"band": "amber", "silent_decline": False}, "C4": {"band": "red", "silent_decline": False}}
SOLUTIONS = {"S1": {"name": "One", "effort": 2}, "S2": {"name": "Two", "effort": 4}}


def req(rid, cid, sid, vc, vu, stage, effort, date="2026-01-01"):
    return {"request_id": rid, "customer_id": cid, "solution_id": sid, "value_to_customer": vc,
            "value_to_us": vu, "stage": stage, "effort": effort, "requested_date": date}


REQS = [
    req("r1", "C1", "S1", 4, 3, "Open", 2),
    req("r2", "C2", "S1", 5, 4, "Qualified", 2),
    req("r3", "C2", "S1", 3, 3, "Open", 2),        # same customer, same solution: revenue counted once
    req("r4", "C3", "S2", 2, 5, "Open", 4),
    req("r5", "C4", "S2", 5, 5, "Open", 4),        # churned customer: out
    req("r6", "C1", "S2", 3, 2, "Declined", 4),    # declined: out
    req("r7", "C1", "S2", 5, 5, "Open", 4),
]


def test_retention_grows_with_risk_expansion_shrinks():
    r = req("x", "C1", "S1", 4, 3, "Open", 2)
    red = pr.score_request(r, 100000, "red", False, CFG)
    green = pr.score_request(r, 100000, "green", False, CFG)
    assert red["retention"] == pytest.approx(100000 * 1.0 * 0.8 / 2)   # 40000
    assert red["expansion"] == 0.0
    assert green["retention"] == 0.0
    assert green["expansion"] == pytest.approx(100000 * math.sqrt(12) / 5 / 2)


def test_at_risk_request_ranks_above_same_request_from_healthy_customer_on_retention():
    r = req("x", "C1", "S1", 4, 3, "Open", 2)
    assert (pr.score_request(r, 1e5, "red", False, CFG)["retention"]
            > pr.score_request(r, 1e5, "amber", False, CFG)["retention"]
            > pr.score_request(r, 1e5, "green", False, CFG)["retention"])


def test_silent_decline_counts_as_risk_for_green_customer():
    r = req("x", "C2", "S1", 5, 4, "Open", 2)
    s = pr.score_request(r, 50000, "green", True, CFG)
    assert s["retention"] == pytest.approx(50000 * 0.6 * 1.0 / 2)   # 15000
    # a red customer with silent decline keeps the red weight, not the lower one
    assert pr.risk_weight("red", True, CFG) == 1.0


def test_effort_divides_the_score():
    a = pr.score_request(req("x", "C1", "S", 5, 5, "Open", 1), 1000, "red", False, CFG)
    b = pr.score_request(req("x", "C1", "S", 5, 5, "Open", 5), 1000, "red", False, CFG)
    assert a["retention"] == pytest.approx(5 * b["retention"])


def test_eligibility_drops_churned_and_declined():
    elig, excluded = pr.eligible_requests(REQS, CUSTOMERS, CFG)
    assert [r["request_id"] for r in elig] == ["r1", "r2", "r3", "r4", "r7"]
    assert excluded["churned customer"] == 1 and excluded["stage Declined"] == 1


def test_rollup_counts_revenue_once_per_customer_per_solution():
    rows = {r["solution_id"]: r for r in pr.rollup(REQS, CUSTOMERS, HEALTH, SOLUTIONS, CFG)}
    s1 = rows["S1"]
    assert s1["requests"] == 3 and s1["customers"] == 2
    assert s1["revenue_eur"] == 150000.0            # C1 100000 + C2 50000, not 200000
    assert s1["revenue_at_risk_eur"] == 100000.0
    assert s1["risk_share"] == pytest.approx(2 / 3)
    assert s1["retention_score"] == pytest.approx(40000.0)
    assert s1["expansion_score"] == pytest.approx(50000 * math.sqrt(20) / 5 / 2)   # keeps r2, not r3
    assert s1["avg_value_customer"] == pytest.approx(4.0)   # (4 + 5 + 3) / 3, all live requests


def test_rollup_second_solution_hand_computed():
    s2 = {r["solution_id"]: r for r in pr.rollup(REQS, CUSTOMERS, HEALTH, SOLUTIONS, CFG)}["S2"]
    assert s2["customers"] == 2 and s2["requests"] == 2
    assert s2["revenue_eur"] == 120000.0
    assert s2["retention_score"] == pytest.approx(100000 * 1.0 * 1.0 / 4 + 20000 * 0.4 * 0.4 / 4)  # 25800
    assert s2["expansion_score"] == pytest.approx(20000 * 0.5 * math.sqrt(10) / 5 / 4)
    assert s2["stages"]["Declined"] == 1 and s2["stages"]["Open"] == 3   # stage mix keeps every request


def test_totals_across_solutions_are_not_additive():
    rows = pr.rollup(REQS, CUSTOMERS, HEALTH, SOLUTIONS, CFG)
    assert sum(r["revenue_eur"] for r in rows) == 270000.0
    unique_customers = {r["customer_id"] for r in pr.eligible_requests(REQS, CUSTOMERS, CFG)[0]}
    assert sum(CUSTOMERS[c]["arr_current_eur"] for c in unique_customers) == 170000.0   # C1 appears in both solutions


def test_mix_and_recommendation():
    rows = pr.add_mix(pr.rollup(REQS, CUSTOMERS, HEALTH, SOLUTIONS, CFG), CFG)
    by = {r["solution_id"]: r for r in rows}
    assert by["S1"]["mix"] == pytest.approx(1.0)
    assert by["S2"]["retention_norm"] == pytest.approx(25800 / 40000)
    out = {r["solution_id"]: r["action"] for r in pr.recommend(rows, CFG)}
    assert out == {"S1": "Build now", "S2": "Next"}   # S2 clears the hurdles but 2 + 4 effort points is over the budget of 4


def test_built_solution_is_sold_not_built_and_low_mix_is_declined():
    rows = [{"solution_id": "A", "name": "A", "effort": 1, "customers": 1, "requests": 1, "revenue_eur": 10.0,
             "risk_share": 0.0, "stages": {"Built": 2, "Sold": 0}, "built": True, "built_requests": 2, "have_it_customers": 1, "mix": 0.5,
             "retention_norm": 0.5, "expansion_norm": 0.5, "value_score": 4.0},
            {"solution_id": "B", "name": "B", "effort": 5, "customers": 1, "requests": 1, "revenue_eur": 10.0,
             "risk_share": 0.0, "stages": {"Built": 0, "Sold": 0}, "built": False, "mix": 0.02,
             "retention_norm": 0.0, "expansion_norm": 0.04, "value_score": 4.0}]
    out = {r["solution_id"]: r["action"] for r in pr.recommend(rows, CFG)}
    assert out == {"A": "Sell what is already built", "B": "Decline"}


def test_popular_low_value_request_does_not_outrank_one_valuable_customer():
    reqs = [req(f"p{i}", f"P{i}", "S1", 1, 1, "Open", 1) for i in range(10)]
    reqs.append(req("big", "BIG", "S2", 5, 5, "Open", 1))
    customers = {f"P{i}": {"status": "active", "arr_current_eur": 3000.0} for i in range(10)}
    customers["BIG"] = {"status": "active", "arr_current_eur": 90000.0}
    health = {c: {"band": "red", "silent_decline": False} for c in customers}
    sols = {"S1": {"name": "Popular", "effort": 1}, "S2": {"name": "Valuable", "effort": 1}}
    rows = {r["solution_id"]: r for r in pr.rollup(reqs, customers, health, sols, CFG)}
    assert rows["S1"]["requests"] == 10 and rows["S2"]["requests"] == 1
    assert rows["S2"]["retention_score"] > rows["S1"]["retention_score"]


def test_cheap_popular_low_value_solution_is_not_build_now():
    def row(sid, mix, value):
        return {"solution_id": sid, "name": sid, "effort": 1, "customers": 9, "requests": 9, "revenue_eur": 1000.0,
                "risk_share": 0.0, "stages": {"Built": 0, "Sold": 0}, "built": False, "mix": mix,
                "retention_norm": mix, "expansion_norm": mix, "value_score": value}
    out = {r["solution_id"]: r["action"] for r in pr.recommend([row("cheap", 0.9, 1.9), row("good", 0.5, 4.0)], CFG)}
    assert out == {"cheap": "Backlog", "good": "Build now"}


def test_too_new_customer_is_neither_at_risk_nor_called_healthy():
    r = req("x", "C1", "S1", 4, 3, "Open", 2)
    s = pr.score_request(r, 100000, "too_new", False, CFG)
    assert s["retention"] == 0.0
    assert s["expansion"] == pytest.approx(100000 * 0.5 * math.sqrt(12) / 5 / 2)


def reqs_at(*stages):
    return [req(f"r{i}", f"C{i}", "S1", 3, 3, st, 2) for i, st in enumerate(stages)]


def test_release_rule_sold_alone_never_counts():
    assert pr.release_status(reqs_at("Sold", "Sold", "Sold"), CFG) == "not built"


def test_release_rule_one_built_request_means_verify_and_two_means_released():
    assert pr.release_status(reqs_at("Built", "Open"), CFG) == "verify"
    assert pr.release_status(reqs_at("Built", "Sold", "Open"), CFG) == "verify"     # Sold does not add to Built
    assert pr.release_status(reqs_at("Built", "Built", "Open"), CFG) == "released"
    assert pr.release_status(reqs_at("Open", "Qualified"), CFG) == "not built"


def test_release_rule_threshold_comes_from_config():
    assert pr.release_status(reqs_at("Built", "Built"), dict(CFG, min_built_requests=3)) == "verify"


def test_single_built_request_is_labelled_verify_not_sell_or_build():
    rows = [{"solution_id": "A", "name": "A", "effort": 1, "customers": 3, "requests": 3, "revenue_eur": 10.0,
             "risk_share": 0.0, "stages": {"Built": 1, "Sold": 0}, "built": False, "verify": True, "built_requests": 1,
             "have_it_customers": 1, "mix": 0.9, "retention_norm": 0.9, "expansion_norm": 0.9, "value_score": 4.0}]
    out = pr.recommend(rows, CFG)
    assert out[0]["action"] == "Verify release status"


def test_customer_whose_own_request_is_built_is_not_still_waiting():
    reqs = [req("a", "C1", "S1", 4, 3, "Open", 2),
            req("b", "C2", "S1", 5, 4, "Built", 2),          # C2 already has it
            req("c", "C3", "S1", 3, 3, "Sold", 2),           # C3 already has it (signed order)
            req("d", "C3", "S1", 3, 3, "Open", 2)]           # ...even though it also has an Open request
    customers = {"C1": CUSTOMERS["C1"], "C2": CUSTOMERS["C2"], "C3": {"status": "active", "arr_current_eur": 30000.0}}
    health = {c: {"band": "red", "silent_decline": False} for c in customers}
    elig, excluded = pr.eligible_requests(reqs, customers, CFG)
    assert [r["request_id"] for r in elig] == ["a"]
    assert excluded["stage Sold"] == 1 and excluded["already has it"] == 2   # each request counted once, stage first
    row = pr.rollup(reqs, customers, health, SOLUTIONS, CFG)[0]
    assert row["customers"] == 1 and row["revenue_eur"] == 100000.0          # only C1 is still waiting
    assert row["have_it_customers"] == 2 and row["have_it_revenue_eur"] == 80000.0
    assert row["retention_score"] == pytest.approx(100000 * 1.0 * 0.8 / 2)   # C2 and C3 add nothing


def low_row(**kw):
    row = {"solution_id": "L", "name": "L", "effort": 3, "customers": 1, "requests": 1, "revenue_eur": 5000.0,
           "risk_share": 0.0, "stages": {"Built": 0, "Sold": 0}, "built": False, "verify": False, "built_requests": 0,
           "have_it_customers": 0, "mix": 0.01, "retention_norm": 0.0, "expansion_norm": 0.02, "value_score": 4.0,
           "has_committed": False, "largest_customer_arr_eur": 5000.0}
    row.update(kw)
    return row


def test_plain_low_demand_solution_is_still_declined():
    out = pr.recommend([low_row()], CFG)[0]
    assert out["action"] == "Decline"


def test_committed_request_blocks_auto_decline():
    out = pr.recommend([low_row(has_committed=True)], CFG)[0]
    assert out["action"] == "Validate with the account owner"
    assert "Committed" in out["reason"]


def test_large_requesting_customer_blocks_auto_decline():
    out = pr.recommend([low_row(largest_customer_arr_eur=100000.0)], CFG)[0]
    assert out["action"] == "Validate with the account owner"
    assert "EUR 100,000" in out["reason"] and "threshold" in out["reason"]
    assert pr.recommend([low_row(largest_customer_arr_eur=99999.0)], CFG)[0]["action"] == "Decline"


def test_mix_near_the_decline_line_blocks_auto_decline():
    out = pr.recommend([low_row(mix=0.06)], CFG)[0]          # 0.10 - 0.05 = 0.05 or above is too close
    assert out["action"] == "Validate with the account owner" and "within 0.05" in out["reason"]
    assert pr.recommend([low_row(mix=0.04)], CFG)[0]["action"] == "Decline"


def test_rollup_reports_committed_and_largest_customer():
    reqs = [req("a", "C1", "S1", 4, 3, "Committed", 2), req("b", "C2", "S1", 5, 4, "Open", 2)]
    row = pr.rollup(reqs, CUSTOMERS, HEALTH, SOLUTIONS, CFG)[0]
    assert row["has_committed"] is True and row["largest_customer_arr_eur"] == 100000.0


def cand(sid, mix, effort, value=4.0):
    return {"solution_id": sid, "name": sid, "effort": effort, "customers": 3, "requests": 3, "revenue_eur": 1000.0,
            "risk_share": 0.0, "stages": {"Built": 0, "Sold": 0}, "built": False, "verify": False, "built_requests": 0,
            "have_it_customers": 0, "mix": mix, "retention_norm": mix, "expansion_norm": mix, "value_score": value,
            "has_committed": False, "largest_customer_arr_eur": 1000.0}


def actions(rows, **cfg_change):
    cfg = dict(CFG, recommend=dict(CFG["recommend"], **cfg_change))
    return {r["solution_id"]: r["action"] for r in pr.recommend(rows, cfg)}


def test_build_now_needs_the_priority_hurdle_the_value_hurdle_and_budget():
    rows = [cand("A", 0.9, 2), cand("B", 0.8, 2), cand("C", 0.7, 2), cand("D", 0.2, 1), cand("E", 0.6, 1, value=2.0)]
    out = actions(rows)       # hurdle 0.30, budget 4
    assert out == {"A": "Build now", "B": "Build now", "C": "Next",      # C clears both hurdles but 2 + 2 + 2 > 4
                   "D": "Backlog",                                      # mix under the priority hurdle
                   "E": "Backlog"}                                      # cheap and high on mix, but under the value hurdle


def test_budget_is_taken_in_priority_order_and_stops_at_first_miss():
    rows = [cand("A", 0.9, 3), cand("B", 0.8, 3), cand("C", 0.7, 1)]
    out = actions(rows)       # budget 4: A uses 3, B does not fit; C would fit but comes after B, so it is next too
    assert out == {"A": "Build now", "B": "Next", "C": "Next"}
    assert actions(rows, effort_budget=7) == {"A": "Build now", "B": "Build now", "C": "Build now"}


def test_empty_build_now_is_allowed_when_nothing_clears_the_hurdles():
    assert set(actions([cand("A", 0.2, 1)]).values()) == {"Backlog"}


def test_sensitivity_changes_one_choice_at_a_time():
    reqs = [req("a", "C1", "S1", 4, 3, "Open", 2), req("b", "C3", "S2", 3, 3, "Open", 4)]
    cfg = dict(CFG, recommend=dict(CFG["recommend"], priority_hurdle_mix=0.0, decline_below_mix=0.0, decline_margin=0.0,
                                   effort_budget=2))
    settings, summ = pr.sensitivity(reqs, CUSTOMERS, HEALTH, SOLUTIONS, cfg, [2, 6])
    labels = [x["label"] for x in settings]
    assert labels[0] == "Effort exponent 1" and "Effort budget 6" in labels and summ["n"] == 10
    big = [x for x in settings if x["label"] == "Effort budget 6"][0]
    small = [x for x in settings if x["label"] == "Effort budget 2"][0]
    assert len(big["build"]) >= len(small["build"])


def test_requests_from_churned_customers_are_counted_beside_the_ranking():
    customers = dict(CUSTOMERS, C4={"status": "churned", "arr_current_eur": 0.0, "arr_booked_eur": 40000.0},
                     C5={"status": "churned", "arr_current_eur": 0.0, "arr_booked_eur": 25000.0})
    health = dict(HEALTH, C5={"band": "red", "silent_decline": False})
    reqs = [req("a", "C1", "S1", 4, 3, "Open", 2), req("b", "C4", "S1", 5, 5, "Open", 2),
            req("c", "C4", "S1", 3, 3, "Qualified", 2),      # same churned customer twice: booked ARR counted once
            req("d", "C5", "S1", 3, 3, "Declined", 2)]
    row = pr.rollup(reqs, customers, health, SOLUTIONS, CFG)[0]
    assert row["churned_requests"] == 3 and row["churned_customers"] == 2
    assert row["churned_booked_eur"] == 65000.0
    assert row["churned_open_requests"] == 2                  # the Declined one is not open
    assert row["all_requests"] == 4 and row["lost_or_at_risk_share"] == pytest.approx(1.0 * 3 / 4 + 1 / 4)  # C1 is red too
    assert row["customers"] == 1 and row["revenue_eur"] == 100000.0   # the ranking itself still leaves them out


def test_revenue_at_risk_includes_silent_decline_customers():
    reqs = [req("a", "C2", "S1", 4, 3, "Open", 2), req("b", "C1", "S1", 4, 3, "Open", 2)]
    health = {"C1": {"band": "green", "silent_decline": False}, "C2": {"band": "green", "silent_decline": True}}
    row = pr.rollup(reqs, CUSTOMERS, health, SOLUTIONS, CFG)[0]
    assert row["revenue_at_risk_eur"] == 50000.0       # C2 is green but flagged; C1 (100000) is green and clean
    assert row["risk_share"] == pytest.approx(50000 / 150000)
    assert row["retention_score"] == pytest.approx(50000 * 0.6 * 0.8 / 2)   # flagged customer gets the 0.6 risk weight


def test_churned_customers_are_excluded_from_ranking_and_scores():
    reqs = [req("a", "C1", "S1", 4, 3, "Open", 2), req("b", "C4", "S1", 5, 5, "Open", 2)]
    row = pr.rollup(reqs, CUSTOMERS, HEALTH, SOLUTIONS, CFG)[0]
    assert row["customers"] == 1 and row["requests"] == 1 and row["revenue_eur"] == 100000.0
    assert row["retention_score"] == pytest.approx(100000 * 0.8 / 2)
    ranked = pr.ranked([row], "retention")
    assert ranked[0]["customers"] == 1
    elig, _ = pr.eligible_requests(reqs, CUSTOMERS, CFG)
    assert [r["request_id"] for r in elig] == ["a"]


def test_left_out_breakdown_adds_up_to_all_requests_and_counts_each_once():
    reqs = [req("a", "C1", "S1", 4, 3, "Open", 2),
            req("b", "C2", "S1", 5, 4, "Built", 2),          # has it
            req("c", "C3", "S1", 3, 3, "Sold", 2),           # stage Sold (also makes C3 "have it")
            req("d", "C3", "S1", 3, 3, "Open", 2),           # already has it
            req("e", "C1", "S2", 3, 3, "Declined", 2),
            req("f", "C4", "S2", 3, 3, "Declined", 2),       # churned and Declined: counted once, as Declined
            req("g", "C4", "S2", 3, 3, "Open", 2)]           # churned, live stage
    customers = {"C1": CUSTOMERS["C1"], "C2": CUSTOMERS["C2"], "C3": {"status": "active", "arr_current_eur": 30000.0},
                 "C4": CUSTOMERS["C4"]}
    elig, ex = pr.eligible_requests(reqs, customers, CFG)
    assert [r["request_id"] for r in elig] == ["a"]
    assert dict(ex) == {"stage Sold": 1, "already has it": 2, "stage Declined": 2, "churned customer": 1}
    assert sum(ex.values()) + len(elig) == len(reqs)
