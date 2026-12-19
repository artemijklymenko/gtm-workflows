import json

import pytest
import yaml
from conftest import sub

from agentkit.evals import (
    BUILTIN_GRADERS,
    EvalError,
    EvalResult,
    GradeResult,
    load_cases,
    load_recorded_live,
    render_scorecard_md,
    run_evals,
    scorecard,
    validate_cases,
    write_scorecard,
)
from agentkit.model import CallCapReached


def grade(name, out, **expect):
    return BUILTIN_GRADERS[name](out, {"grader": name, **expect}, {"id": "c", "input": {"text": "The buyer plans to sign in Q1."}})


def case(cid="c1", step="s", expect=None, tags=None, input=None):
    return {"id": cid, "step": step, "input": input or {"x": 1}, "expect": expect or {"grader": "exact", "field": "label", "value": "a"},
            **({"tags": tags} if tags else {})}


# ---- graders ------------------------------------------------------------------------------------------------------

def check_exact():
    assert grade("exact", "a", value="a").passed and not grade("exact", "b", value="a").passed
    assert grade("exact", {"k": 1}, value={"k": 1}).passed


def check_one_of():
    assert grade("one_of", "b", values=["a", "b"]).passed and not grade("one_of", "c", values=["a", "b"]).passed


def check_set_f1_perfect_partial_and_bar():
    assert grade("set_f1", ["a", "b"], value=["b", "a"]).score == 1.0
    g = grade("set_f1", ["a", "x"], value=["a", "b"])
    assert g.score == 0.5 and not g.passed and "missing ['b']" in g.detail and "extra ['x']" in g.detail
    assert grade("set_f1", ["a", "x"], value=["a", "b"], min_f1=0.5).passed


def check_set_f1_empty_cases():
    assert grade("set_f1", [], value=[]).passed
    assert not grade("set_f1", ["a"], value=[]).passed
    assert not grade("set_f1", [], value=["a"]).passed


def check_set_f1_ignores_case_and_spacing():
    assert grade("set_f1", ["Late  Payment"], value=["late payment"]).passed


def check_numeric_within_absolute_and_relative():
    assert grade("numeric_within", 10.4, value=10, tolerance=0.5).passed
    assert not grade("numeric_within", 11, value=10, tolerance=0.5).passed
    assert grade("numeric_within", 108, value=100, relative=0.1).passed
    assert grade("numeric_within", 5, value=5).passed


def check_numeric_within_rejects_non_numbers():
    for bad in ("5", None, True, float("nan"), [5]):
        assert not grade("numeric_within", bad, value=5, tolerance=1).passed


def check_contains_all_and_none():
    assert grade("contains_all", "The Quote is for 40 seats", values=["quote", "40 seats"]).passed
    assert not grade("contains_all", "The quote", values=["quote", "40 seats"]).passed
    assert grade("contains_all", ["Billing", "Urgent"], values=["billing"]).passed
    assert grade("contains_none", "all fine", values=["password", "iban"]).passed
    g = grade("contains_none", "the IBAN is", values=["password", "iban"])
    assert not g.passed and "iban" in g.detail


def check_contains_on_dict_output_uses_json_text():
    assert grade("contains_all", {"note": "send quote"}, values=["send quote"]).passed


def check_grounded_quotes_literal_source():
    ok = grade("grounded_quotes", ["plans to sign in q1"], source="The buyer plans to sign in Q1.")
    bad = grade("grounded_quotes", ["plans to sign in Q3"], source="The buyer plans to sign in Q1.")
    assert ok.passed and not bad.passed and "ungrounded" in bad.detail


def check_grounded_quotes_from_input_and_dict_quotes():
    assert grade("grounded_quotes", [{"quote": "sign in Q1"}], source_from_input="text").passed


def check_grounded_quotes_min_quotes_and_missing_source():
    assert not grade("grounded_quotes", [], source="abc").passed
    assert grade("grounded_quotes", [], source="abc", min_quotes=0).passed
    with pytest.raises(EvalError, match="source"):
        grade("grounded_quotes", ["a"])


# ---- cases --------------------------------------------------------------------------------------------------------

def check_load_cases_list_and_mapping(tmp_path):
    cs = [case("a"), case("b")]
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(cs))
    assert [c["id"] for c in load_cases(p)] == ["a", "b"]
    p.write_text(yaml.safe_dump({"cases": cs}))
    assert len(load_cases(p)) == 2


def check_load_cases_errors(tmp_path):
    with pytest.raises(EvalError, match="not found"):
        load_cases(tmp_path / "none.yaml")
    p = tmp_path / "c.yaml"
    for text in ("", "[]", "a: [", "- 1\n", "cases: x"):
        p.write_text(text)
        with pytest.raises(EvalError):
            load_cases(p)


def test_validate_cases_names_the_problem():
    for bad, msg in ((case("a") | {"step": ""}, "step"), ({"id": "a", "step": "s", "input": {}}, "input|expect"),
                     (case("a") | {"tags": "x"}, "tags"), (case("a") | {"expect": "exact"}, "expect"),
                     (case("a") | {"expect": {"value": 1}}, "grader")):
        with pytest.raises(EvalError, match=msg):
            validate_cases([bad])
    with pytest.raises(EvalError, match="duplicate"):
        validate_cases([case("a"), case("a")])


# ---- run_evals ----------------------------------------------------------------------------------------------------

def test_run_evals_pass_and_fail():
    cases = [case("ok", input={"v": "a"}), case("bad", input={"v": "b"})]
    res = run_evals(cases, lambda step, inp: {"label": inp["v"]})
    assert [(r.case_id, r.passed) for r in res] == [("ok", True), ("bad", False)] and res[0].score == 1.0


def check_run_evals_step_exception_is_a_failed_case():
    def boom(step, inp):
        raise ValueError("bad row with sk-ant-abcdefgh12345678")
    res = run_evals([case("x")], boom)
    assert not res[0].passed and "ValueError" in res[0].error and "sk-ant" not in res[0].error


def check_run_evals_run_stop_propagates():
    def capped(step, inp):
        raise CallCapReached("cap")
    with pytest.raises(CallCapReached):
        run_evals([case("x")], capped)


def check_run_evals_missing_field_fails_with_message():
    res = run_evals([case("x")], lambda s, i: {"other": 1})
    assert not res[0].passed and "missing" in res[0].details[0]


def check_run_evals_dotted_field_with_list_index():
    c = case("x", expect={"grader": "exact", "field": "items.1.label", "value": "b"})
    assert run_evals([c], lambda s, i: {"items": [{"label": "a"}, {"label": "b"}]})[0].passed
    assert not run_evals([c], lambda s, i: {"items": [{"label": "a"}]})[0].passed


def check_run_evals_multiple_checks_all_must_pass():
    c = case("x", expect=[{"grader": "exact", "field": "label", "value": "a"}, {"grader": "contains_none", "field": "note", "values": ["secret"]}])
    assert run_evals([c], lambda s, i: {"label": "a", "note": "ok"})[0].passed
    r = run_evals([c], lambda s, i: {"label": "a", "note": "a secret"})[0]
    assert not r.passed and r.score == 0.5


def check_run_evals_custom_grader():
    c = case("x", expect={"grader": "custom", "name": "is_short"})
    graders = {"is_short": lambda out, ex, case: (len(out["label"]) < 3, "length check")}
    assert run_evals([c], lambda s, i: {"label": "ab"}, graders)[0].passed
    assert not run_evals([c], lambda s, i: {"label": "abcd"}, graders)[0].passed


def check_custom_grader_may_return_bool_or_grade_result():
    c = case("x", expect={"grader": "custom", "name": "g"})
    assert run_evals([c], lambda s, i: {}, {"g": lambda o, e, c: True})[0].passed
    r = run_evals([c], lambda s, i: {}, {"g": lambda o, e, c: GradeResult(False, 0.25, "meh")})[0]
    assert not r.passed and r.score == 0.25 and r.details == ["meh"]


def check_unknown_grader_is_an_error():
    with pytest.raises(EvalError, match="unknown grader 'nope'"):
        run_evals([case("x", expect={"grader": "nope"})], lambda s, i: {})
    with pytest.raises(EvalError, match="unknown grader 'missing'"):
        run_evals([case("x", expect={"grader": "custom", "name": "missing"})], lambda s, i: {})


def check_custom_graders_can_override_builtin_name():
    c = case("x", expect={"grader": "exact", "field": "label", "value": "zzz"})
    assert run_evals([c], lambda s, i: {"label": "a"}, {"exact": lambda o, e, c: True})[0].passed


# ---- scorecard ----------------------------------------------------------------------------------------------------

def test_scorecard_totals_by_step_and_tag():
    res = run_evals([case("a1", "s1", tags=["easy"]), case("a2", "s1", tags=["hard"]), case("b1", "s2", tags=["easy", "adversarial"])],
                    lambda s, i: {"label": "a" if s == "s2" else "x"})
    sc = scorecard(res, {"overall": 0.3})
    assert sc["total"] == 3 and sc["passed"] == 1 and sc["pass_rate"] == 0.3333
    assert sc["by_step"]["s1"] == {"n": 2, "passed": 0, "pass_rate": 0.0} and sc["by_step"]["s2"]["pass_rate"] == 1.0
    assert sc["by_tag"]["easy"]["n"] == 2 and sc["by_tag"]["adversarial"]["passed"] == 1
    assert sc["failed_cases"] == ["a1", "a2"] and sc["verdict"] == "pass"


def test_scorecard_fails_against_bar_overall_step_and_tag():
    res = run_evals([case("a1", "s1", tags=["t"]), case("a2", "s1")], lambda s, i: {"label": "x"})
    assert scorecard(res, {"overall": 0.5})["verdict"] == "fail"
    good = run_evals([case("a1", "s1", tags=["t"]), case("a2", "s2")], lambda s, i: {"label": "a" if s == "s2" else "x"})
    sc = scorecard(good, {"overall": 0.5, "by_step": {"s1": 1.0}, "by_tag": {"t": 1.0}})
    assert sc["verdict"] == "fail" and [c["ok"] for c in sc["checks"]] == [True, False, False]


def check_scorecard_step_without_cases_fails_its_check():
    res = run_evals([case("a1", "s1")], lambda s, i: {"label": "a"})
    sc = scorecard(res, {"overall": 1.0, "by_step": {"ghost": 0.5}})
    assert sc["verdict"] == "fail" and sc["checks"][1]["actual"] is None


def check_scorecard_requires_a_bar_and_stores_it():
    res = run_evals([case("a1")], lambda s, i: {"label": "a"})
    for bad in (None, {}, {"by_step": {}}, 0.9):
        with pytest.raises(EvalError):
            scorecard(res, bad)
    assert scorecard(res, {"overall": 0.9})["pass_bar"] == {"overall": 0.9}


def check_scorecard_empty_results_is_a_fail_not_a_pass():
    assert scorecard([], {"overall": 0.5})["verdict"] == "fail"


def check_scorecard_counts_step_errors():
    def boom(s, i):
        raise RuntimeError("x")
    assert scorecard(run_evals([case("a")], boom), {"overall": 0.5})["errors"] == 1


def check_write_scorecard_baseline_only_says_so(tmp_path):
    sc = scorecard(run_evals([case("a1")], lambda s, i: {"label": "a"}), {"overall": 0.9})
    write_scorecard(tmp_path / "s.md", tmp_path / "s.json", sc, None, "Demo")
    md = (tmp_path / "s.md").read_text()
    assert "No live run has been recorded, so only the baseline is scored." in md and "Side by side" not in md
    assert json.loads((tmp_path / "s.json").read_text())["live"] is None


def test_write_scorecard_side_by_side(tmp_path):
    base = scorecard(run_evals([case("a1", "s1", tags=["t"])], lambda s, i: {"label": "x"}), {"overall": 0.9})
    live = scorecard(run_evals([case("a1", "s1", tags=["t"])], lambda s, i: {"label": "a"}), {"overall": 0.9})
    write_scorecard(tmp_path / "s.md", tmp_path / "s.json", base, live, "Demo")
    md = (tmp_path / "s.md").read_text()
    assert "## Side by side" in md and "| step s1 | 0.0% | 100.0% |" in md and "| tag t | 0.0% | 100.0% |" in md
    assert "No live run" not in md and "| verdict | fail | pass |" in md


def check_write_scorecard_is_deterministic(tmp_path):
    sc = scorecard(run_evals([case("a1", tags=["t"])], lambda s, i: {"label": "a"}), {"overall": 0.9})
    write_scorecard(tmp_path / "1.md", tmp_path / "1.json", sc)
    write_scorecard(tmp_path / "2.md", tmp_path / "2.json", sc)
    assert (tmp_path / "1.md").read_bytes() == (tmp_path / "2.md").read_bytes()
    assert (tmp_path / "1.json").read_bytes() == (tmp_path / "2.json").read_bytes()


def test_render_lists_failed_cases():
    sc = scorecard(run_evals([case("zz")], lambda s, i: {"label": "x"}), {"overall": 0.5})
    assert "Failed cases: zz." in render_scorecard_md(sc)


def check_load_recorded_live(tmp_path):
    assert load_recorded_live(tmp_path) is None
    d = tmp_path / "live" / "results"
    d.mkdir(parents=True)
    (d / "scorecard.json").write_text("garbage")
    assert load_recorded_live(tmp_path) is None
    sc = scorecard(run_evals([case("a1")], lambda s, i: {"label": "a"}), {"overall": 0.9})
    (d / "scorecard.json").write_text(json.dumps(sc))
    assert load_recorded_live(tmp_path)["total"] == 1


def test_simple_graders_pass_and_fail(tmp_path):
    """Simple graders pass and fail."""
    for check in (
            check_exact,
            check_one_of,
            check_numeric_within_absolute_and_relative,
            check_numeric_within_rejects_non_numbers,
            check_contains_all_and_none,
            check_contains_on_dict_output_uses_json_text,
    ):
        check()


def test_set_f1_grader(tmp_path):
    """Set f1 grader."""
    for check in (
            check_set_f1_perfect_partial_and_bar,
            check_set_f1_empty_cases,
            check_set_f1_ignores_case_and_spacing,
    ):
        check()


def test_grounded_quotes_grader(tmp_path):
    """Grounded quotes grader."""
    for check in (
            check_grounded_quotes_literal_source,
            check_grounded_quotes_from_input_and_dict_quotes,
            check_grounded_quotes_min_quotes_and_missing_source,
    ):
        check()


def test_case_files_are_validated(tmp_path):
    """Case files are validated."""
    for check in (
            check_load_cases_list_and_mapping,
            check_load_cases_errors,
    ):
        check(sub(tmp_path, check))


def test_running_cases_edge_paths(tmp_path):
    """Running cases edge paths."""
    for check in (
            check_run_evals_step_exception_is_a_failed_case,
            check_run_evals_run_stop_propagates,
            check_run_evals_missing_field_fails_with_message,
            check_run_evals_dotted_field_with_list_index,
    ):
        check()


def test_grader_options(tmp_path):
    """Grader options."""
    for check in (
            check_run_evals_multiple_checks_all_must_pass,
            check_run_evals_custom_grader,
            check_custom_grader_may_return_bool_or_grade_result,
            check_unknown_grader_is_an_error,
            check_custom_graders_can_override_builtin_name,
    ):
        check()


def test_scorecard_edge_cases(tmp_path):
    """Scorecard edge cases."""
    for check in (
            check_scorecard_step_without_cases_fails_its_check,
            check_scorecard_requires_a_bar_and_stores_it,
            check_scorecard_empty_results_is_a_fail_not_a_pass,
            check_scorecard_counts_step_errors,
    ):
        check()


def test_scorecard_files(tmp_path):
    """Scorecard files."""
    for check in (
            check_write_scorecard_baseline_only_says_so,
            check_write_scorecard_is_deterministic,
            check_load_recorded_live,
    ):
        check(sub(tmp_path, check))


# ---- review fixes: expectations that ask for nothing, booleans, odd output types -----------------------------------

def _grade(expect, out, case_input=None, graders=None):
    case = {"id": "c1", "step": "s", "input": case_input or {"text": "alpha beta"}, "expect": expect}
    return run_evals([case], lambda step, inp: out, graders)[0]


@pytest.mark.parametrize("expect", [
    {"grader": "exact", "field": "a"},
    {"grader": "one_of", "field": "a"},
    {"grader": "one_of", "field": "a", "values": []},
    {"grader": "set_f1", "field": "a"},
    {"grader": "set_f1", "field": "a", "value": "x"},
    {"grader": "set_f1", "field": "a", "value": [], "min_f1": 2},
    {"grader": "numeric_within", "field": "a"},
    {"grader": "numeric_within", "field": "a", "value": "1"},
    {"grader": "numeric_within", "field": "a", "value": True},
    {"grader": "numeric_within", "field": "a", "value": 1, "tolerance": "x"},
    {"grader": "contains_all", "field": "a"},
    {"grader": "contains_all", "field": "a", "values": []},
    {"grader": "contains_none", "field": "a", "values": None},
    {"grader": "custom"},
])
def test_an_expectation_that_asks_for_nothing_is_refused_before_any_step_runs(expect):
    called = []
    case = {"id": "c1", "step": "s", "input": {"x": 1}, "expect": expect}
    with pytest.raises(EvalError, match="c1"):
        run_evals([case], lambda step, inp: called.append(1) or {"a": None})
    assert called == []


def test_exact_expecting_null_must_say_so():
    assert _grade({"grader": "exact", "field": "a", "value": None}, {"a": None}).passed
    assert not _grade({"grader": "exact", "field": "a", "value": None}, {"a": 0}).passed


def test_a_boolean_is_not_the_number_one():
    assert not _grade({"grader": "exact", "field": "a", "value": 1}, {"a": True}).passed
    assert not _grade({"grader": "exact", "field": "a", "value": True}, {"a": 1}).passed
    assert _grade({"grader": "exact", "field": "a", "value": True}, {"a": True}).passed
    assert not _grade({"grader": "one_of", "field": "a", "values": [0, 1]}, {"a": False}).passed
    assert _grade({"grader": "one_of", "field": "a", "values": [0, 1]}, {"a": 1}).passed


def test_set_f1_on_output_that_is_not_a_list_of_text_fails_the_case_without_crashing():
    exp = {"grader": "set_f1", "field": "a", "value": ["x"]}
    assert not _grade(exp, {"a": {"x": 1}}).passed
    assert not _grade(exp, {"a": [["x"]]}).passed
    assert _grade({"grader": "set_f1", "field": "a", "value": [{"k": 1}]}, {"a": [{"k": 1}]}).passed


def test_contains_none_looks_inside_list_items_that_are_objects():
    out = {"a": [{"clause": "Unlimited liability applies"}]}
    assert not _grade({"grader": "contains_none", "field": "a", "values": ["unlimited liability"]}, out).passed
    assert _grade({"grader": "contains_none", "field": "a", "values": ["penalty"]}, out).passed
    assert _grade({"grader": "contains_all", "field": "a", "values": ["unlimited liability"]}, out).passed
    assert _grade({"grader": "contains_all", "field": "a", "values": ["b"]}, {"a": ["a", "B"]}).passed


def test_a_pass_bar_that_is_not_a_rate_is_refused_with_a_clear_error():
    res = [EvalResult("a", "s", ["t"], True, 1.0)]
    for bar in ({"overall": "x"}, {"overall": 1.5}, {"overall": True}, {"overall": -0.1}, {"overall": 0.5, "by_step": "s"},
                {"overall": 0.5, "by_step": {"s": "hi"}}, {"overall": 0.5, "by_tag": None}, {"overall": 0.5, "by_tag": {"t": 2}}):
        with pytest.raises(EvalError, match="pass_bar"):
            scorecard(res, bar)
    assert scorecard(res, {"overall": 1.0, "by_step": {"s": 0.5}, "by_tag": {"t": 0.0}})["verdict"] == "pass"


def test_side_by_side_report_names_each_scorecard(tmp_path):
    base = scorecard([EvalResult("a", "s", [], True, 1.0), EvalResult("b", "s", [], False, 0.0)], {"overall": 0.5})
    live = scorecard([EvalResult("a", "s", [], True, 1.0), EvalResult("b", "s", [], True, 1.0)], {"overall": 0.5})
    write_scorecard(tmp_path / "s.md", tmp_path / "s.json", base, live, title="Check")
    md = (tmp_path / "s.md").read_text()
    assert md.index("# Check: baseline") < md.index("# Check: live model") < md.index("## Side by side")
    assert "| overall | 50.0% (1/2) | 100.0% (2/2) |" in md
    write_scorecard(tmp_path / "n.md", tmp_path / "n.json", base, None, title="Check")
    assert "live model" not in (tmp_path / "n.md").read_text() and "No live run has been recorded" in (tmp_path / "n.md").read_text()
