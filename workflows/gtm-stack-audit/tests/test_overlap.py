import pytest

from oracle import all_pairs
from stackaudit import overlap, usage
from stackaudit.usage import classify_seats


@pytest.fixture(scope="module")
def pairs(data, cfg):
    tc = usage.tool_costs(data, cfg, classify_seats(data, cfg))
    return overlap.pair_table(data, cfg, {r["tool_id"]: r["seats_active"] for r in tc}, {r["tool_id"]: r["cost_per_active_user"] for r in tc})


def test_231_pairs(pairs):
    assert len(pairs) == 231


def test_identical_tools_cover_one():
    x = {"a": (2, 0.6), "b": (1, 0.4)}
    assert overlap.weighted_cover(x, dict(x)) == pytest.approx(1.0)
    assert overlap.plain_cover(x, dict(x)) == 1.0


def test_disjoint_tools_cover_zero():
    assert overlap.weighted_cover({"a": (2, 1.0)}, {"b": (2, 1.0)}) == 0.0
    assert overlap.plain_cover({"a": (2, 1.0)}, {"b": (2, 1.0)}) == 0.0


def test_partial_cover_of_a_full_capability_counts_half():
    assert overlap.weighted_cover({"a": (2, 1.0)}, {"a": (1, 1.0)}) == pytest.approx(0.5)
    assert overlap.weighted_cover({"a": (1, 1.0)}, {"a": (2, 1.0)}) == pytest.approx(1.0)


def test_a_capability_held_but_never_used_adds_nothing():
    x = {"a": (2, 1.0), "z": (2, 0.0)}
    assert overlap.weighted_cover(x, {"a": (2, 1.0)}) == pytest.approx(1.0)
    assert overlap.plain_cover(x, {"a": (2, 1.0)}) == 0.5


def test_second_implementation_agrees_on_every_pair(pairs):
    oracle = all_pairs()
    assert set(oracle) == {(p["tool_a"], p["tool_b"]) for p in pairs}
    for p in pairs:
        w_ab, w_ba, p_ab, p_ba = oracle[(p["tool_a"], p["tool_b"])]
        assert p["cover_a_by_b"] == pytest.approx(float(w_ab), abs=1e-9)
        assert p["cover_b_by_a"] == pytest.approx(float(w_ba), abs=1e-9)
        assert p["plain_a_by_b"] == pytest.approx(float(p_ab), abs=1e-9)
        assert p["plain_b_by_a"] == pytest.approx(float(p_ba), abs=1e-9)
        assert p["flag_weighted"] == (max(w_ab, w_ba) >= overlap_threshold())


def overlap_threshold():
    from fractions import Fraction
    return Fraction(7, 10)


def test_exactly_two_pairs_are_flagged_on_the_weighted_score(pairs):
    assert {(p["tool_a"], p["tool_b"]) for p in pairs if p["flag_weighted"]} == {("T03", "T04"), ("T06", "T15")}


def test_enrichment_pair_retires_the_less_used_tool(pairs):
    p = next(p for p in pairs if (p["tool_a"], p["tool_b"]) == ("T03", "T04"))
    assert p["retire_weighted"] == "T04" and p["keep_weighted"] == "T03" and p["active_b"] < p["active_a"] and not p["usage_similar"]


def test_signature_pair_goes_by_direction_with_similar_use(pairs):
    p = next(p for p in pairs if (p["tool_a"], p["tool_b"]) == ("T06", "T15"))
    assert p["retire_weighted"] == "T06" and p["usage_similar"] and p["how"] == "only one direction is covered"


def test_decoy_just_under_the_threshold_is_not_flagged(pairs):
    p = next(p for p in pairs if (p["tool_a"], p["tool_b"]) == ("T05", "T11"))
    assert 0.65 < p["weighted_score"] < 0.70 and not p["flag_weighted"]


def test_plain_count_flags_a_pair_the_weighting_does_not(pairs):
    p = next(p for p in pairs if (p["tool_a"], p["tool_b"]) == ("T12", "T13"))
    assert p["flag_plain"] and not p["flag_weighted"]


def test_protected_tool_is_never_the_retire_candidate(pairs, data):
    crm = [t for t, v in data.tools.items() if v["category"] == "CRM"]
    for p in pairs:
        assert p["retire_weighted"] not in crm and p["retire_plain"] not in crm


def test_a_tool_is_only_retired_when_its_own_cover_reaches_the_threshold(pairs):
    for p in pairs:
        if p["retire_weighted"]:
            own = p["cover_a_by_b"] if p["retire_weighted"] == p["tool_a"] else p["cover_b_by_a"]
            assert own >= 0.70


def test_retiring_a_tool_lists_what_is_lost(pairs):
    p = next(p for p in pairs if (p["tool_a"], p["tool_b"]) == ("T06", "T15"))
    assert p["lost"] == [] or all(share > 0 for _, _, share in p["lost"])
    q = next(p for p in pairs if (p["tool_a"], p["tool_b"]) == ("T03", "T04"))
    assert q["lost"] == []  # B is fully covered by A
    r = overlap.lost_when_retired({"a": (2, 0.7), "b": (1, 0.3)}, {"a": (1, 1.0)})
    assert r[0] == [("a", "partial", pytest.approx(0.35)), ("b", "none", pytest.approx(0.3))]


def test_compare_methods_reports_the_difference(pairs):
    c = overlap.compare_methods(pairs)
    assert c["only_weighted"] == [] and len(c["only_plain"]) > 0
    assert set(c["retire_weighted"]) == {"T04", "T06"}


def test_the_weights_move_the_score():
    heavy_a = {"a": (2, 0.9), "b": (2, 0.1)}
    heavy_b = {"a": (2, 0.1), "b": (2, 0.9)}
    only_a = {"a": (2, 1.0)}
    assert overlap.weighted_cover(heavy_a, only_a) > overlap.weighted_cover(heavy_b, only_a)
    assert overlap.plain_cover(heavy_a, only_a) == overlap.plain_cover(heavy_b, only_a) == 0.5


def test_a_protected_tool_is_never_the_one_to_retire_even_when_fully_covered():
    # a is fully covered by b and would be retired, but it is protected
    r, k, how = overlap.pick_retire("a", "b", 1.0, 0.2, {"a": 1, "b": 9}, {}, {"a"}, 0.7)
    assert r is None and how == "none can go"
    r, k, _ = overlap.pick_retire("a", "b", 1.0, 1.0, {"a": 1, "b": 9}, {}, {"a"}, 0.7)
    assert (r, k) == ("b", "a")
