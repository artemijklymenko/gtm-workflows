"""One fixture per policy rule: a build that breaks that rule alone, and the gate's message."""
import json

import pytest
from conftest import GOOD_CODE, make_agent, rules, scorecard_dict, violations_for, write_audit


def test_the_valid_fixture_passes_every_rule(repo, policy):
    make_agent(repo)
    assert violations_for(repo, policy) == []


def test_manifest_missing_owner_is_rejected(repo, policy):
    make_agent(repo, manifest={"owner_role": None})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["manifest-valid"]
    assert "missing owner_role" in vs[0].message


def test_manifest_missing_entirely_is_rejected(repo, policy):
    d = make_agent(repo)
    (d / "agent.yaml").unlink()
    vs = violations_for(repo, policy)
    assert "manifest-valid" in rules(vs) and "manifest not found" in vs[0].message


def test_manifest_with_two_sentence_purpose_is_rejected(repo, policy):
    make_agent(repo, manifest={"purpose": "Does a thing. Then another thing."})
    assert "purpose must be one sentence" in violations_for(repo, policy)[0].message


def test_missing_pass_bar_breaks_eval_declared(repo, policy):
    make_agent(repo, manifest={"evals": {"cases_path": "evals/cases.yaml", "scorecard_path": "reports/scorecard.md"}})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["eval-declared"] and "pass_bar" in vs[0].message


def test_missing_cases_file_breaks_eval_declared(repo, policy):
    d = make_agent(repo)
    (d / "evals" / "cases.yaml").unlink()
    assert rules(violations_for(repo, policy)) == ["eval-declared"]


def test_scorecard_scored_against_another_bar_is_rejected(repo, policy):
    d = make_agent(repo)
    moved = scorecard_dict(bar={"overall": 0.5, "by_step": {"classify": 0.8}})
    (d / "reports" / "scorecard.json").write_text(json.dumps({"baseline": moved, "live": None}))
    vs = violations_for(repo, policy)
    assert rules(vs) == ["eval-declared"] and "different bar" in vs[0].message


def test_write_tool_with_no_approval_is_rejected_with_the_exact_message(repo, policy):
    tools = [{"name": "read_message", "kind": "read", "target": "message files", "approval": "none"},
             {"name": "add_note", "kind": "write", "target": "CRM note", "approval": "none"}]
    make_agent(repo, manifest={"tools": tools})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["write-approval"]
    assert vs[0].line() == ("fixture-agent: write-approval: tool add_note: a write tool needs approval 'required' or 'auto-logged'. "
                            "Fix: Set approval to 'required' or 'auto-logged' on the write tool.")


def test_high_tier_agent_with_auto_logged_write_is_rejected(repo, policy):
    tools = [{"name": "add_note", "kind": "write", "target": "CRM note", "approval": "auto-logged"}]
    make_agent(repo, manifest={"tools": tools, "risk_tier": "high"})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["high-tier-approval"] and "needs approval 'required' on every write tool" in vs[0].message


def test_low_tier_agent_with_a_write_tool_is_rejected(repo, policy):
    make_agent(repo, manifest={"risk_tier": "low"})
    assert "risk_tier low means read only" in violations_for(repo, policy)[0].message


def test_missing_budget_is_rejected(repo, policy):
    make_agent(repo, manifest={"budget": None})
    assert rules(violations_for(repo, policy)) == ["budget-set"]


def test_zero_budget_is_rejected(repo, policy):
    make_agent(repo, manifest={"budget": {"max_calls_per_run": 0, "max_output_tokens_per_run": 10}})
    assert rules(violations_for(repo, policy)) == ["budget-set"]


def test_live_cap_above_the_manifest_budget_is_rejected(repo, policy):
    make_agent(repo, extra_files={"live/live_config.yaml": "model: some-model\nmax_calls: 101\nmax_output_tokens_per_run: 50000\n"})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["budget-set"] and "101 calls" in vs[0].message


def test_live_cap_at_the_budget_is_accepted(repo, policy):
    make_agent(repo, extra_files={"live/live_config.yaml": "model: some-model\nmax_calls: 100\nmax_output_tokens_per_run: 50000\n"})
    assert violations_for(repo, policy) == []


def test_never_read_must_name_the_eval_folder(repo, policy):
    make_agent(repo, manifest={"data_never_read": ["answer/"]})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["never-read-declared"] and "evals/" in vs[0].message


def test_never_read_must_name_the_answer_folder_when_there_is_one(repo, policy):
    make_agent(repo, manifest={"data_never_read": ["evals/"]}, extra_files={"answer/key.csv": "a\n"})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["never-read-declared"] and "answer/" in vs[0].message


@pytest.mark.parametrize("snippet", [
    'KEY = Path(__file__).parent / "answer" / "key.csv"\n',
    'rows = open("answer/key.csv")\n',
    'cases = Path("evals/cases.yaml").read_text()\n',
    'x = os.path.join(base, "evals", "cases.yaml")\n',
])
def test_runtime_code_that_reads_an_answer_or_eval_folder_is_rejected(repo, policy, snippet):
    make_agent(repo, code=GOOD_CODE + "from pathlib import Path\nimport os\nbase = '.'\n" + snippet)
    vs = violations_for(repo, policy)
    assert rules(vs) == ["no-forbidden-reads"]
    assert "run-time code names a folder it must not read" in vs[0].message


def test_a_path_that_goes_through_a_forbidden_folder_is_rejected(repo, policy):
    make_agent(repo, code=GOOD_CODE + "from pathlib import Path\nP = Path('data/answer/key.csv')\nQ = Path('x').joinpath('data/evals/cases.yaml')\n")
    vs = violations_for(repo, policy)
    assert rules(vs) == ["no-forbidden-reads"] and len(vs) == 2


@pytest.mark.parametrize("snippet", [
    "# answer/key.csv is never read here\n",
    'STEP = "answer"\n',
    'def note():\n    """Reads nothing from answer/ or evals/."""\n',
    'LABEL = {"answer": 1, "evals": 2}\n',
])
def test_a_comment_a_step_name_or_a_docstring_is_not_a_read(repo, policy, snippet):
    make_agent(repo, code=GOOD_CODE + snippet)
    assert violations_for(repo, policy) == []


def test_a_key_reader_module_may_read_the_answer_folder(repo, policy):
    make_agent(repo, extra_files={"fixpkg/gen_inputs.py": 'from pathlib import Path\nK = Path(".") / "answer"\n',
                                  "fixpkg/validation.py": 'from pathlib import Path\nK = Path(".") / "answer"\n'})
    assert violations_for(repo, policy) == []


READ_ANSWER = 'from pathlib import Path\nK = Path(".") / "answer"\n\n\ndef validate(x):\n    return K\n'


def test_a_pipeline_module_that_imports_an_exempt_module_that_reads_the_answer_folder_is_rejected(repo, policy):
    make_agent(repo, code="from .validate import validate\n" + GOOD_CODE, extra_files={"fixpkg/validate.py": READ_ANSWER})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["no-forbidden-reads"] and "validate.py" in vs[0].message


def test_the_import_is_followed_through_a_second_exempt_module(repo, policy):
    make_agent(repo, code="from .gen_inputs import make\n" + GOOD_CODE,
               extra_files={"fixpkg/gen_inputs.py": "from . import validate\n\n\ndef make():\n    return validate\n", "fixpkg/validate.py": READ_ANSWER})
    assert rules(violations_for(repo, policy)) == ["no-forbidden-reads"]


def test_a_read_planted_in_a_pipeline_module_is_rejected_even_when_run_py_reads_the_key(repo, policy):
    make_agent(repo, code=GOOD_CODE + 'import yaml\nCASES = yaml.safe_load(open("evals/cases.yaml"))\n', extra_files={"run.py": READ_ANSWER})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["no-forbidden-reads"] and "pipeline.py" in vs[0].message


def test_an_exempt_module_nothing_imports_may_still_read_the_answer_folder(repo, policy):
    make_agent(repo, extra_files={"fixpkg/validate.py": READ_ANSWER, "run.py": "from fixpkg.validate import validate\n"})
    assert violations_for(repo, policy) == []


def test_the_declared_cases_folder_is_forbidden_even_with_another_name(repo, policy):
    m = {"evals": {"cases_path": "cases_dir/cases.yaml", "pass_bar": {"overall": 0.8}, "scorecard_path": "reports/scorecard.md"}, "data_never_read": ["cases_dir/"]}
    d = make_agent(repo, manifest=m, code=GOOD_CODE + 'from pathlib import Path\nP = Path(".") / "cases_dir"\n')
    (d / "cases_dir").mkdir()
    (d / "cases_dir" / "cases.yaml").write_text("[]\n")
    assert "no-forbidden-reads" in rules(violations_for(repo, policy))


def test_a_source_file_that_does_not_parse_is_a_violation_not_a_pass(repo, policy):
    make_agent(repo, extra_files={"fixpkg/broken.py": "def x(:\n"})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["no-forbidden-reads"] and "could not be scanned" in vs[0].message


def test_live_status_with_no_live_scorecard_is_rejected(repo, policy):
    make_agent(repo, manifest={"status": "live-with-approval"})
    vs = violations_for(repo, policy)
    assert rules(vs) == ["status-live"] and "no recorded live scorecard" in vs[0].message


def test_live_status_with_a_live_scorecard_below_its_bar_is_rejected(repo, policy):
    make_agent(repo, manifest={"status": "live-with-approval"}, live_scorecard=scorecard_dict("fail", 0.6))
    vs = violations_for(repo, policy)
    assert rules(vs) == ["status-live"] and "verdict is fail" in vs[0].message


def test_live_status_with_a_passing_live_scorecard_is_accepted(repo, policy):
    make_agent(repo, manifest={"status": "live-with-approval"}, live_scorecard=scorecard_dict("pass", 0.95))
    assert violations_for(repo, policy) == []


def test_live_scorecard_with_one_failed_check_does_not_earn_the_status(repo, policy):
    sc = scorecard_dict("pass", 0.95)
    sc["checks"][1]["ok"] = False
    make_agent(repo, manifest={"status": "live-with-approval"}, live_scorecard=sc)
    assert rules(violations_for(repo, policy)) == ["status-live"]


def test_a_hand_written_live_scorecard_with_no_run_record_does_not_earn_the_status(repo, policy):
    make_agent(repo, manifest={"status": "live-with-approval"}, live_scorecard=scorecard_dict("pass", 0.95), live_record=False)
    vs = violations_for(repo, policy)
    assert rules(vs) == ["status-live"] and "no record of a completed run" in vs[0].message


def test_a_live_run_that_stopped_early_does_not_earn_the_status(repo, policy):
    d = make_agent(repo, manifest={"status": "live-with-approval"}, live_scorecard=scorecard_dict("pass", 0.95))
    (d / "live" / "results" / "run_summary.json").write_text(json.dumps({"stop_reason": "call_cap_reached", "calls": 10}))
    assert rules(violations_for(repo, policy)) == ["status-live"]


def test_a_live_scorecard_scored_against_a_lower_bar_does_not_earn_the_status(repo, policy):
    sc = scorecard_dict("pass", 0.95, bar={"overall": 0.5, "by_step": {"classify": 0.8}})
    make_agent(repo, manifest={"status": "live-with-approval"}, live_scorecard=sc)
    vs = violations_for(repo, policy)
    assert rules(vs) == ["status-live"] and "different bar" in vs[0].message


def test_a_live_scorecard_with_a_failing_verdict_and_passing_checks_is_rejected(repo, policy):
    sc = scorecard_dict("pass", 0.95)
    sc["verdict"] = "fail"
    make_agent(repo, manifest={"status": "live-with-approval"}, live_scorecard=sc)
    assert "verdict is fail" in violations_for(repo, policy)[0].message


def test_a_scorecard_that_moved_only_a_step_bar_or_a_tag_bar_is_rejected(repo, policy):
    d = make_agent(repo, manifest={"evals": {"cases_path": "evals/cases.yaml", "scorecard_path": "reports/scorecard.md",
                                             "pass_bar": {"overall": 0.8, "by_step": {"classify": 0.8}, "by_tag": {"adversarial": 1.0}}}})
    for bar in ({"overall": 0.8, "by_step": {"classify": 0.5}, "by_tag": {"adversarial": 1.0}},
                {"overall": 0.8, "by_step": {"classify": 0.8}, "by_tag": {"adversarial": 0.5}}):
        (d / "reports" / "scorecard.json").write_text(json.dumps({"baseline": scorecard_dict(bar=bar), "live": None}))
        assert rules(violations_for(repo, policy)) == ["eval-declared"]


def test_assisted_status_counts_a_queue_decided_by_a_named_person_when_the_log_has_none(repo, policy):
    d = make_agent(repo, with_run=False)
    write_audit(d / "out" / "audit.jsonl", [("proposed", "P-0001"), ("executed", "P-0001")])
    assert rules(violations_for(repo, policy)) == ["status-assisted"]
    (d / "out" / "queue").mkdir()
    (d / "out" / "queue" / "P-0001.json").write_text(json.dumps({"id": "P-0001", "status": "approved", "action": "add_note", "decided_by": "reviewer", "edits": []}))
    assert violations_for(repo, policy) == []


def test_assisted_status_with_no_run_is_rejected(repo, policy):
    make_agent(repo, with_run=False)
    vs = violations_for(repo, policy)
    assert rules(vs) == ["status-assisted"] and "no run shows a person deciding" in vs[0].message


def test_assisted_status_with_only_auto_approvals_is_rejected(repo, policy):
    d = make_agent(repo, with_run=False)
    write_audit(d / "out" / "audit.jsonl", [("proposed", "P-0001"), ("auto_approved", "P-0001"), ("executed", "P-0001")])
    assert rules(violations_for(repo, policy)) == ["status-assisted"]


def test_shadow_status_needs_no_queue(repo, policy):
    make_agent(repo, manifest={"status": "shadow"}, with_run=False)
    assert violations_for(repo, policy) == []


def test_a_declared_status_with_no_scorecard_is_rejected(repo, policy):
    make_agent(repo, manifest={"status": "shadow"}, scorecard=None)
    vs = violations_for(repo, policy)
    assert "status-evidence" in rules(vs) and "condition S2 is not met" in vs[0].message


def test_assisted_status_with_no_adversarial_case_in_the_scorecard_is_rejected(repo, policy):
    d = make_agent(repo)
    card = scorecard_dict()
    card["by_tag"] = {"typical": {"n": 10, "passed": 9, "pass_rate": 0.9}}
    (d / "reports" / "scorecard.json").write_text(json.dumps({"baseline": card, "live": None}))
    vs = violations_for(repo, policy)
    assert rules(vs) == ["status-evidence"] and "condition A3" in vs[0].message


def test_a_model_step_without_a_prompt_file_is_rejected(repo, policy):
    d = make_agent(repo)
    (d / "prompts" / "classify.txt").unlink()
    vs = violations_for(repo, policy)
    assert rules(vs) == ["prompts-fenced"] and "no prompt file" in vs[0].message


def test_code_that_never_fences_is_rejected(repo, policy):
    code = '"""x"""\n\n\ndef run(client, text):\n    return client.run(step="classify", system="s", user=text)\n'
    make_agent(repo, code=code)
    vs = violations_for(repo, policy)
    assert rules(vs) == ["prompts-fenced"] and "never uses a fence" in vs[0].message


def test_a_request_built_from_an_f_string_is_rejected(repo, policy):
    code = GOOD_CODE + '\n\ndef bad(client, text):\n    return client.run(step="classify", system="s", user=f"Classify: {text}")\n'
    make_agent(repo, code=code)
    vs = violations_for(repo, policy)
    assert rules(vs) == ["prompts-fenced"] and "joined string" in vs[0].message


def test_a_request_built_with_percent_formatting_is_rejected(repo, policy):
    code = GOOD_CODE + '\n\ndef bad(client, text):\n    return client.run(step="classify", system="s", user="Classify: %s" % text)\n'
    make_agent(repo, code=code)
    assert "joined string" in violations_for(repo, policy)[0].message


def test_a_request_built_with_plus_is_rejected(repo, policy):
    code = GOOD_CODE + '\n\ndef bad(client, text):\n    return client.run(step="classify", system="s", user="Classify: " + text)\n'
    make_agent(repo, code=code)
    assert "joined string" in violations_for(repo, policy)[0].message


def test_an_edited_audit_line_is_rejected(repo, policy):
    d = make_agent(repo)
    log = d / "out" / "audit.jsonl"
    lines = log.read_text().splitlines()
    lines[1] = lines[1].replace("approved", "rejected")
    log.write_text("\n".join(lines) + "\n")
    vs = violations_for(repo, policy)
    assert rules(vs) == ["audit-chain"] and "does not verify" in vs[0].message


def test_an_audit_line_that_is_not_json_is_rejected(repo, policy):
    d = make_agent(repo)
    with open(d / "out" / "audit.jsonl", "a") as f:
        f.write("not json\n")
    vs = violations_for(repo, policy)
    assert "audit-chain" in rules(vs)


def test_every_rule_in_the_policy_has_a_fixture_above(policy):
    import inspect

    import test_gate_rules as this_module
    text = inspect.getsource(this_module)
    for rule in policy["rules"]:
        assert f'"{rule}"' in text, rule
