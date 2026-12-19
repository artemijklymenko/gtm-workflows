import pytest
from orgmap.agent import run_pipeline
from orgmap.common import BUILD, repo_root
from orgmap.validate import load_truth, validate


def T(cid, role="user", function="operations", parent="", assistant_of="", kind="normal"):
    return {"contact_id": cid, "account_id": "A1", "true_function": function, "true_seniority": "individual", "true_role": role, "true_parent_id": parent,
            "assistant_of": assistant_of, "title_kind": kind, "reports_to_given": "false", "planned": ""}


def node(role="user"):
    return {"cls": {"role": role, "function": "operations", "seniority": "individual"}, "title": "x"}


def fake(parents, nodes):
    return {"maps": {"A1": {"nodes": nodes, "parent": parents}}, "classifications": [], "touches": [], "coverage": []}


def edge(parent, kind="given", ambiguous=False, assist=False):
    return {"parent": parent, "kind": kind, "ambiguous": ambiguous, "candidates": 1, "assist": assist}


def test_given_and_inferred_are_scored_apart():
    truth = {"K1": T("K1"), "K2": T("K2", parent="K1"), "K3": T("K3", parent="K1"), "K4": T("K4", parent="K1")}
    res = fake({"K2": edge("K1"), "K3": edge("K1", "inferred"), "K4": edge("K2", "inferred", True)}, {c: node() for c in truth})
    v = validate(res, truth)["lines"]
    assert v["given"]["right"] == 1 and v["inferred"]["right"] == 1 and v["inferred"]["wrong"] == 1
    assert v["inferred_ambiguous"]["wrong"] == 1 and v["inferred_single"]["right"] == 1


def test_line_to_a_removed_manager_is_unanswerable_not_wrong():
    truth = {"K2": T("K2", parent="K99")}
    v = validate(fake({"K2": edge("K2", "inferred")}, {"K2": node()}), truth)
    assert v["lines"]["inferred"]["unanswerable"] == 1 and v["lines"]["inferred"]["wrong"] == 0


def test_assistant_links_are_scored():
    truth = {"K1": T("K1"), "K2": T("K2", "executive_assistant", "admin_support", assistant_of="K1")}
    v = validate(fake({"K2": edge("K1", "inferred", assist=True)}, {c: node() for c in truth}), truth)["lines"]
    assert v["assistant_inferred"] == {"right": 1, "wrong": 0, "accuracy": 1.0, "unanswerable": 0}


def test_never_budget_violation_is_found_against_the_truth():
    truth = {"K1": T("K1", "executive_assistant", "admin_support")}
    res = {"maps": {}, "classifications": [{"contact_id": "K1", "role": "budget_owner"}], "touches": [], "coverage": []}
    assert validate(res, truth)["never_budget_violations"] == ["K1"]


@pytest.fixture(scope="module")
def real():
    return validate(run_pipeline(BUILD, root=repo_root(BUILD), demo=False, write=False), load_truth())


def test_real_run_given_lines_beat_inferred_lines(real):
    g, i = real["lines"]["given"]["accuracy"], real["lines"]["inferred"]["accuracy"]
    assert 0.8 < g < 1.0 and 0.4 < i < g


def test_real_run_ambiguous_lines_are_the_weakest(real):
    assert real["lines"]["inferred_ambiguous"]["accuracy"] < real["lines"]["inferred_single"]["accuracy"]


def test_real_run_hard_titles_hurt_roles(real):
    k = real["role_vs_truth_by_title_kind"]
    assert k["vague"]["accuracy"] < 0.5 and k["inflated"]["accuracy"] < k["normal"]["accuracy"]


def test_real_run_has_no_budget_owner_violation_on_the_generated_directory(real):
    assert real["never_budget_violations"] == []
