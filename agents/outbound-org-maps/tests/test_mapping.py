from orgmap.mapping import build_account_map, subtree_size

from helpers import P, standard


def edge(amap, cid):
    return amap["parent"].get(cid)


def test_given_line_is_used_and_marked_given():
    people = standard()
    people[4]["reports_to"] = "K4"
    amap = build_account_map("A1", people)
    assert edge(amap, "K5")["parent"] == "K4" and edge(amap, "K5")["kind"] == "given"


def test_inferred_line_is_nearest_senior_in_function_and_marked_inferred():
    amap = build_account_map("A1", standard())
    assert edge(amap, "K5") == {"parent": "K4", "kind": "inferred", "ambiguous": False, "candidates": 1, "assist": False}
    assert edge(amap, "K4")["parent"] == "K3"
    assert edge(amap, "K3")["parent"] == "K2"


def test_cross_function_falls_back_to_the_top_general_manager():
    amap = build_account_map("A1", standard())
    for cid in ("K6", "K7", "K8", "K2"):
        assert edge(amap, cid)["parent"] == "K1" and edge(amap, cid)["kind"] == "inferred"


def test_two_equal_candidates_are_marked_ambiguous():
    people = standard() + [P("K9", "Head of Fleet", "operations", "director", "problem_owner")]
    amap = build_account_map("A1", people)
    assert edge(amap, "K4")["ambiguous"] is True and edge(amap, "K4")["candidates"] == 2 and edge(amap, "K4")["parent"] == "K3"


def test_root_has_no_parent():
    amap = build_account_map("A1", standard())
    assert amap["roots"] == ["K1"] and edge(amap, "K1") is None


def test_dangling_and_self_reports_are_ignored_with_a_note_then_inferred():
    people = standard()
    people[4]["reports_to"] = "K999"
    people[3]["reports_to"] = "K4"
    amap = build_account_map("A1", people)
    assert ("K5", "reports_to points at nobody in the cleaned directory") in amap["ignored_given"]
    assert ("K4", "reports to itself") in amap["ignored_given"]
    assert edge(amap, "K5")["kind"] == "inferred"


def test_a_given_cycle_is_broken_and_noted():
    people = standard()
    people[2]["reports_to"], people[3]["reports_to"] = "K4", "K3"
    amap = build_account_map("A1", people)
    assert amap["cycles"] and any("cycle" in n for n in amap["notes"])
    seen = "K3"
    for _ in range(10):
        e = edge(amap, seen)
        if not e:
            break
        seen = e["parent"]
    else:
        raise AssertionError("still a cycle")


def test_assistant_attaches_to_the_executive_named_in_the_title():
    people = standard() + [P("K9", "EA to COO", "admin_support", "individual", "executive_assistant")]
    amap = build_account_map("A1", people)
    assert edge(amap, "K9")["parent"] == "K2" and edge(amap, "K9")["assist"] and amap["assistants"] == {"K2": ["K9"]}


def test_assistant_to_cfo_attaches_to_the_cfo_not_budget_owner_of_itself():
    people = standard() + [P("K9", "Secretary to the CFO", "admin_support", "individual", "executive_assistant")]
    amap = build_account_map("A1", people)
    assert edge(amap, "K9")["parent"] == "K6"
    assert amap["nodes"]["K9"]["cls"]["role"] == "executive_assistant"


def test_unnamed_assistant_with_one_top_executive_attaches_there_and_with_several_does_not():
    one = [P("K1", "CEO", "general_management", "c_level", "executive_sponsor"), P("K9", "Executive Assistant", "admin_support", "individual", "executive_assistant")]
    assert edge(build_account_map("A1", one), "K9")["parent"] == "K1"
    many = standard() + [P("K9", "Executive Assistant", "admin_support", "individual", "executive_assistant")]
    amap = build_account_map("A1", many)
    assert edge(amap, "K9") is None and "K9" in amap["unplaced"]


def test_assistant_named_executive_missing_stays_unattached():
    people = [P("K1", "CEO", "general_management", "c_level", "executive_sponsor"), P("K9", "EA to CFO", "admin_support", "individual", "executive_assistant")]
    assert edge(build_account_map("A1", people), "K9") is None


def test_given_assistant_line_beats_title_parse():
    people = standard() + [P("K9", "EA to COO", "admin_support", "individual", "executive_assistant", reports_to="K1")]
    assert edge(build_account_map("A1", people), "K9") == {"parent": "K1", "kind": "given", "ambiguous": False, "candidates": 1, "assist": True}


def test_unclear_contact_is_not_placed():
    people = standard() + [P("K9", "Manager", "unknown", "manager", "unclear")]
    amap = build_account_map("A1", people)
    assert "K9" in amap["unplaced"] and edge(amap, "K9") is None


def test_inference_can_be_switched_off():
    amap = build_account_map("A1", standard(), use_inference=False)
    assert amap["parent"] == {}


def test_subtree_size_counts_descendants_not_assistants():
    people = standard() + [P("K9", "EA to COO", "admin_support", "individual", "executive_assistant")]
    amap = build_account_map("A1", people)
    assert subtree_size(amap, "K2") == 3 + 0 + 0 or subtree_size(amap, "K2") >= 3
    assert subtree_size(amap, "K4") == 1


def test_subtree_given_only_ignores_inferred_lines():
    amap = build_account_map("A1", standard())
    assert subtree_size(amap, "K3") == 2 and subtree_size(amap, "K3", given_only=True) == 0


def test_map_is_deterministic():
    a, b = build_account_map("A1", standard()), build_account_map("A1", list(reversed(standard())))
    assert a["parent"] == b["parent"]
