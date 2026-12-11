import copy

import pytest

from stackaudit import rubric, usage
from stackaudit.usage import classify_seats


@pytest.fixture(scope="module")
def tc(data, cfg):
    return {r["tool_id"]: r for r in usage.tool_costs(data, cfg, classify_seats(data, cfg))}


def test_three_requests_three_outcomes(data, cfg, tc):
    res = [rubric.score_request(r, data, cfg, tc) for r in data.requests]
    assert [r["outcome"] for r in res] == ["decline", "approve", "pilot first"]
    assert [r["total"] for r in res][1:] == [14, 10]


def test_capability_already_in_the_stack_blocks_the_request(data, cfg, tc):
    r = rubric.score_request(data.requests[0], data, cfg, tc)
    assert r["points"]["capability_exists"] == 0 and r["outcome"] == "decline" and "Conversation recording" in r["reason"]


def test_a_perfect_request_scores_fourteen(data, cfg, tc):
    assert rubric.score_request(data.requests[1], data, cfg, tc)["total"] == cfg["rubric"]["max_points"]


@pytest.mark.parametrize("field,old,new,delta", [("pilot", "yes", "planned", -1), ("pilot", "yes", "no", -2), ("term", 12, 24, -1), ("term", 12, 36, -2),
                                                  ("requirements", "yes", "partial", -1), ("references", 2, 1, -1), ("references", 2, 0, -2),
                                                  ("api", "open", "limited", -1), ("mapping", "all", "some", -1)])
def test_changing_an_answer_moves_the_score_by_the_stated_points(data, cfg, tc, field, old, new, delta):
    base = copy.deepcopy(data.requests[1])
    assert base[field] == old
    a = rubric.score_request(base, data, cfg, tc)["total"]
    base[field] = new
    assert rubric.score_request(base, data, cfg, tc)["total"] - a == delta


def test_no_crm_mapping_is_blocking_even_with_a_high_total(data, cfg, tc):
    r = copy.deepcopy(data.requests[1])
    r["mapping"] = "none"
    out = rubric.score_request(r, data, cfg, tc)
    assert out["total"] == 12 and out["outcome"] == "decline"


def test_a_zero_on_a_non_blocking_criterion_cannot_be_approved(data, cfg, tc):
    r = copy.deepcopy(data.requests[1])
    r["pilot"] = "no"
    out = rubric.score_request(r, data, cfg, tc)
    assert out["total"] == 12 and out["outcome"] == "pilot first"


def test_low_total_is_declined(data, cfg, tc):
    r = copy.deepcopy(data.requests[1])
    r.update({"pilot": "no", "term": 36, "requirements": "no", "references": 0, "api": "limited"})
    assert rubric.score_request(r, data, cfg, tc)["outcome"] == "decline"


def test_capability_held_only_in_part_scores_one(data, cfg, tc):
    d = copy.deepcopy(data)
    d.caps["T19"]["video_messages"] = (1, 0.8)
    r = copy.deepcopy(data.requests[1])
    r["capability"] = "video_messages"
    assert rubric.score_request(r, d, cfg, tc)["points"]["capability_exists"] == 1
    assert rubric.score_request(r, data, cfg, tc)["points"]["capability_exists"] == 0


def test_capability_held_in_full_but_by_a_tool_nobody_uses_scores_one(data, cfg, tc):
    tc2 = {k: dict(v, seats_active=0) for k, v in tc.items()}
    r = copy.deepcopy(data.requests[1])
    r["capability"] = "e_signature"
    assert rubric.score_request(r, data, cfg, tc2)["points"]["capability_exists"] == 1
    assert rubric.score_request(r, data, cfg, tc)["points"]["capability_exists"] == 0


def test_the_criteria_list_has_seven_entries():
    assert len(rubric.CRITERIA) == 7
