import copy

import pytest
import yaml
from agentkit.manifest import ManifestError, load_manifest, validate_manifest

GOOD = {
    "name": "demo-agent", "purpose": "Classify a support message and propose a CRM note.", "owner_role": "Head of Revenue Operations",
    "status": "shadow",
    "model_steps": [{"step": "classify", "what_it_decides": "the topic", "schema_ref": "schemas.classify", "baseline": "rules.classify"}],
    "tools": [{"name": "read_message", "kind": "read", "target": "inbox", "approval": "none"},
              {"name": "add_note", "kind": "write", "target": "crm", "approval": "required"}],
    "data_read": ["inputs/messages.csv"], "data_never_read": ["answer/"],
    "budget": {"max_calls_per_run": 50, "max_output_tokens_per_run": 20000},
    "evals": {"cases_path": "evals/cases.yaml", "pass_bar": {"overall": 0.9}, "scorecard_path": "reports/scorecard.md"},
    "risk_tier": "medium"}


def mod(**changes):
    m = copy.deepcopy(GOOD)
    for k, v in changes.items():
        if v is None:
            m.pop(k, None)
        else:
            m[k] = v
    return m


def test_good_manifest_has_no_problems():
    assert validate_manifest(GOOD) == []


def test_missing_top_level_keys_all_named():
    problems = validate_manifest({})
    assert len(problems) == 11 and "missing budget" in problems


@pytest.mark.parametrize("bad", ["none", "required-ish", None, ""])
def test_write_tool_approval_must_be_required_or_auto_logged(bad):
    m = mod(tools=[{"name": "w", "kind": "write", "target": "crm", "approval": bad}])
    assert any("write tool needs approval" in p or "approval must be" in p for p in validate_manifest(m))


def test_auto_logged_write_allowed_below_high():
    m = mod(tools=[{"name": "w", "kind": "write", "target": "crm", "approval": "auto-logged"}])
    assert validate_manifest(m) == []


def test_high_risk_needs_required_on_every_write_tool():
    m = mod(risk_tier="high", tools=[{"name": "w", "kind": "write", "target": "email", "approval": "auto-logged"}])
    assert any("high risk agent needs approval 'required'" in p for p in validate_manifest(m))
    m["tools"][0]["approval"] = "required"
    assert validate_manifest(m) == []


def test_low_risk_cannot_have_write_tools():
    assert any("read only" in p for p in validate_manifest(mod(risk_tier="low")))
    m = mod(risk_tier="low", tools=[{"name": "r", "kind": "read", "target": "x", "approval": "none"}])
    assert validate_manifest(m) == []


def test_read_tool_approval_may_be_none():
    assert validate_manifest(GOOD) == []


def test_bad_enums():
    for key, val in (("status", "autonomous"), ("risk_tier", "extreme")):
        assert any(key in p for p in validate_manifest(mod(**{key: val})))
    m = mod(tools=[{"name": "t", "kind": "delete", "target": "x", "approval": "none"}])
    assert any("kind must be" in p for p in validate_manifest(m))


def test_budget_required_and_positive():
    for bad in ({}, {"max_calls_per_run": 0, "max_output_tokens_per_run": 10}, {"max_calls_per_run": 5},
                {"max_calls_per_run": True, "max_output_tokens_per_run": 10}, {"max_calls_per_run": "5", "max_output_tokens_per_run": 10}, "x"):
        assert validate_manifest(mod(budget=bad)), bad


def test_evals_need_cases_bar_and_scorecard():
    for bad in ({}, {"cases_path": "c.yaml", "scorecard_path": "s.md"}, {"cases_path": "c.yaml", "pass_bar": {}, "scorecard_path": "s.md"},
                {"cases_path": "c.yaml", "pass_bar": {"overall": 1.5}, "scorecard_path": "s.md"},
                {"cases_path": "c.yaml", "pass_bar": {"overall": 0.9}}, {"pass_bar": {"overall": 0.9}, "scorecard_path": "s.md"}):
        assert validate_manifest(mod(evals=bad)), bad


def test_model_steps_validated():
    assert validate_manifest(mod(model_steps=[]))
    assert validate_manifest(mod(model_steps=[{"step": "a"}]))
    s = GOOD["model_steps"][0]
    assert any("duplicate" in p for p in validate_manifest(mod(model_steps=[s, s])))


def test_duplicate_tool_names_and_overlapping_paths():
    t = GOOD["tools"][0]
    assert any("duplicate tool" in p for p in validate_manifest(mod(tools=[t, t])))
    assert any("both data_read and data_never_read" in p for p in validate_manifest(mod(data_never_read=["inputs/messages.csv"])))


def test_data_lists_must_be_lists_of_strings():
    assert validate_manifest(mod(data_read="inputs/"))
    assert validate_manifest(mod(data_read=[1]))


def test_purpose_must_be_one_sentence():
    assert any("one sentence" in p for p in validate_manifest(mod(purpose="First. Second sentence.")))


def test_not_a_mapping():
    assert validate_manifest([]) == ["manifest must be a mapping"]


def test_load_manifest_ok_and_cases_path_checked(tmp_path):
    (tmp_path / "agent.yaml").write_text(yaml.safe_dump(GOOD))
    with pytest.raises(ManifestError, match="cases_path not found"):
        load_manifest(tmp_path / "agent.yaml")
    (tmp_path / "evals").mkdir()
    (tmp_path / "evals" / "cases.yaml").write_text("[]")
    assert load_manifest(tmp_path / "agent.yaml")["name"] == "demo-agent"


def test_load_manifest_lists_every_problem(tmp_path):
    (tmp_path / "agent.yaml").write_text(yaml.safe_dump(mod(status="x", risk_tier="y", budget=None)))
    with pytest.raises(ManifestError) as info:
        load_manifest(tmp_path / "agent.yaml")
    assert len(info.value.problems) >= 3


def test_load_manifest_missing_and_bad_yaml(tmp_path):
    with pytest.raises(ManifestError, match="not found"):
        load_manifest(tmp_path / "none.yaml")
    (tmp_path / "a.yaml").write_text("a: [")
    with pytest.raises(ManifestError, match="not valid YAML"):
        load_manifest(tmp_path / "a.yaml")
