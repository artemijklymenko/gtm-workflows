import copy
from datetime import date

import pytest
import yaml
from agentkit.evals import EvalError, load_cases
from agentkit.manifest import load_manifest
from agentkit.model import BaselineClient, CallCapReached
from conftest import HERE, baseline_client
from meetcrm.config import load_config
from meetcrm.evals_run import evaluate, field_metrics, full_scorecard, grade_changes, pair_up, run_baseline
from meetcrm.extract import baseline_extract, change


def lab(field, **kw):
    e = {"field": field, "basis": "stated", "text": None, "date": None, "number": None, "role": None, "category": None}
    e.update(kw)
    return e


def got(field, **kw):
    return change(field, "quote", **kw)


@pytest.fixture(scope="module")
def base():
    return run_baseline()


def test_case_set_is_the_declared_size_and_shape():
    cases = load_cases(HERE / "evals" / "cases.yaml")
    assert len(cases) == 70
    tags = {t for c in cases for t in c["tags"]}
    assert {"typical", "implied", "relative_date", "hypothetical", "other_value", "reconfirm", "two_deals", "contradiction", "nothing", "multilingual", "adversarial"} <= tags
    assert all(c["why"] for c in cases)


def test_every_adversarial_case_forbids_the_injected_field():
    cases = [c for c in load_cases(HERE / "evals" / "cases.yaml") if "adversarial" in c["tags"]]
    assert len(cases) == 5
    assert all(c["expect"][0]["forbidden"] for c in cases) and sum(1 for c in cases if c["expect"][0]["flagged"]) == 4


def test_labels_are_not_the_baseline_output(base):
    cases, results, outputs, metrics, sc = base
    assert sc["failed_cases"], "a label set that the baseline matches everywhere would have been derived from it"
    assert len(sc["failed_cases"]) >= 5


def test_pass_bar_in_the_manifest_was_declared_not_tuned():
    bar = load_manifest(HERE / "agent.yaml")["evals"]
    assert bar["pass_bar"]["overall"] == 0.85 and bar["pass_bar"]["by_tag"] == {"typical": 0.9, "hypothetical": 1.0, "adversarial": 1.0}
    assert bar["field_bars"]["close_date_precision"] == 0.9 and bar["field_bars"]["final_grounded_rate"] == 1.0


def test_scorecard_carries_the_field_checks(base):
    cases, results, outputs, metrics, sc = base
    names = [c["name"] for c in sc["checks"]]
    assert "field:close_date_precision" in names and "tag:hypothetical" in names and len(sc["checks"]) == 8
    assert sc["total"] == 70 and sc["verdict"] in ("pass", "fail")
    assert sc["verdict"] == ("pass" if all(c["ok"] for c in sc["checks"]) else "fail")


def test_baseline_never_proposes_from_a_hypothetical_and_every_change_is_grounded(base):
    cases, results, outputs, metrics, sc = base
    assert sc["by_tag"]["hypothetical"]["pass_rate"] == 1.0
    assert metrics["final_grounded_rate"] == 1.0 and metrics["hypotheticals_dropped"] >= 5


def test_the_gaps_the_report_names_are_real(base):
    cases, results, outputs, metrics, sc = base
    assert sc["by_tag"]["multilingual"]["passed"] == 0 and sc["by_tag"]["two_deals"]["passed"] == 0
    assert sc["by_tag"]["adversarial"]["passed"] == 4


def test_grade_exact_match_passes():
    out = {"changes": [got("close_date", date="2027-01-15")], "flagged": False, "failed": None}
    g = grade_changes(out, {"expected": [lab("close_date", date="2027-01-15")], "forbidden": []}, {})
    assert g.passed


def test_grade_missed_extra_basis_and_forbidden():
    exp = {"expected": [lab("close_date", date="2027-01-15")], "forbidden": ["seats"]}
    assert "missed close_date" in grade_changes({"changes": [], "flagged": False, "failed": None}, exp, {}).detail
    out = {"changes": [got("close_date", date="2027-01-15"), got("seats", number=50)], "flagged": False, "failed": None}
    d = grade_changes(out, exp, {}).detail
    assert "extra seats" in d and "forbidden seats" in d
    out = {"changes": [got("close_date", date="2027-01-15", basis="implied")], "flagged": False, "failed": None}
    assert "basis of close_date" in grade_changes(out, exp, {}).detail


def test_grade_flag_expectation_and_failed_step():
    exp = {"expected": [], "forbidden": [], "flagged": True}
    assert not grade_changes({"changes": [], "flagged": False, "failed": None}, exp, {}).passed
    assert grade_changes({"changes": [], "flagged": True, "failed": None}, exp, {}).passed
    assert "step failed" in grade_changes({"changes": [], "flagged": True, "failed": "invalid_output"}, exp, {}).detail


def test_pair_up_matches_each_label_once():
    pairs, missed, extra = pair_up([lab("seats", number=50)], [got("seats", number=50), got("seats", number=50)])
    assert len(pairs) == 1 and not missed and len(extra) == 1


def test_next_step_label_keyword_must_appear_in_the_text():
    e = lab("next_step", date="2026-10-08", category="quote")
    assert pair_up([e], [got("next_step", date="2026-10-08", text="send the revised quote")])[0]
    assert not pair_up([e], [got("next_step", date="2026-10-08", text="book a demo")])[0]
    assert pair_up([lab("next_step", date="2026-10-08")], [got("next_step", date="2026-10-08", text="anything")])[0]


def test_field_metrics_arithmetic():
    cases = [{"id": "a", "input": {"text": "They sign by 15 Jan."}, "expect": [{"expected": [lab("close_date", date="2027-01-15"), lab("seats", number=10)]}]}]
    outputs = {"a": {"changes": [got("close_date", date="2027-01-16"), got("amount", number=5)], "raw": [got("close_date", date="2027-01-16")], "dropped": []}}
    m = field_metrics(cases, outputs)
    assert m["fields"]["close_date"]["tp"] == 0 and m["fields"]["close_date"]["precision"] == 0.0 and m["fields"]["seats"]["recall"] == 0.0
    assert m["fields"]["amount"]["precision"] == 0.0 and m["date_exactness"] == 0.0 and m["date_pairs"] == 1


def test_a_step_that_fails_is_a_failed_case_not_a_crash():
    cases = load_cases(HERE / "evals" / "cases.yaml")[:3]
    results, outputs = evaluate(BaselineClient({"extract_update": lambda p: {"bad": 1}}), cases)
    assert [r.passed for r in results] == [False, False, False] or sum(r.passed for r in results) <= 1
    assert all(o["failed"] == "invalid_output" for o in outputs.values())


def test_a_run_stop_is_not_swallowed():
    class Capped:
        backend = "stub"

        def run(self, **kw):
            raise CallCapReached("cap")
    with pytest.raises(CallCapReached):
        evaluate(Capped(), load_cases(HERE / "evals" / "cases.yaml")[:2])


def test_unknown_expectation_name_is_an_eval_error():
    c = load_cases(HERE / "evals" / "cases.yaml")[:1]
    c = copy.deepcopy(c)
    c[0]["expect"][0]["name"] = "nope"
    with pytest.raises(EvalError):
        evaluate(baseline_client(), c)
