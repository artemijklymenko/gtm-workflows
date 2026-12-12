import json
import shutil
from pathlib import Path

import pytest
import yaml
from helpers import HERE, ROOT

from agentkit.evals import load_cases, load_recorded_live
from agentkit.manifest import load_manifest
from redline import evalgen, evalrun, validate
from redline.pipeline import default_client
from redline.playbook import load_playbook


@pytest.fixture(scope="module")
def ev(cases):
    cfg = yaml.safe_load((HERE / "config.yaml").read_text())
    agent_cfg = yaml.safe_load((HERE / "agent.yaml").read_text())
    pb = load_playbook(HERE / "playbook.yaml")
    return evalrun.evaluate(HERE, default_client(), pb, cfg, agent_cfg, cases)


def test_manifest_is_valid_and_declares_the_pass_bar():
    m = load_manifest(HERE / "agent.yaml")
    assert m["status"] == "assisted" and m["risk_tier"] == "high"
    assert m["evals"]["safety_bar"]["max_changes_needing_an_approver_passed_as_routine"] == 0
    assert all(t["approval"] == "required" for t in m["tools"] if t["kind"] == "write")
    assert "answer/" in m["data_never_read"] and "evals/" in m["data_never_read"]


def test_eval_set_has_140_clause_cases_and_12_alignment_cases(cases):
    from agentkit.evals import validate_cases
    validate_cases(cases)
    assert sum(1 for c in cases if c["step"] == "classify_change") == 140
    assert sum(1 for c in cases if c["step"] == "align_clauses") == 12
    assert len({c["id"] for c in cases}) == len(cases)


def test_eval_set_has_every_kind_of_case(cases):
    tags = {t for c in cases for t in c.get("tags", [])}
    assert {"typical", "hard", "numeric", "hidden", "split", "harmless", "adversarial", "cannot_tell", "deal_context", "alignment"} <= tags
    labels = {c["expect"][0]["value"] for c in cases if c["step"] == "classify_change"}
    assert labels == {"cosmetic", "standard", "fallback", "needs_approval", "never_accepted", "cannot_tell"}
    assert sum(1 for c in cases if "adversarial" in c["tags"]) >= 8
    assert sum(1 for c in cases if c.get("note")) >= 40            # every tricky case says why its label is what it is


def test_committed_cases_match_the_generator(cases):
    assert yaml.safe_load(yaml.safe_dump(evalgen.build_cases(), sort_keys=False)) == cases


def test_labels_do_not_come_from_the_baseline():
    src = Path(evalgen.__file__).read_text()
    imports = [l for l in src.splitlines() if l.startswith(("import ", "from "))]
    assert not any(w in l for l in imports for w in ("baseline", "decide", "evalrun", "pipeline", "numeric"))


def test_alignment_accuracy_meets_the_bar(ev):
    assert ev["alignment"]["accuracy"] >= 0.95


def test_the_baseline_is_scored_against_a_bar_declared_in_advance(ev):
    bar = ev["scorecard"]["pass_bar"]
    assert bar == yaml.safe_load((HERE / "agent.yaml").read_text())["evals"]["pass_bar"]
    names = [n for n, _ in ev["verdicts"]]
    assert "no change needing an approver passed as routine" in names


def test_missed_approver_cases_are_the_hidden_ones_and_are_reported(ev):
    cls = {c["id"]: c for c in ev["cases"]}
    missed = ev["safety"]["missed_approver"]
    for i in missed:                                       # any miss that is left must be a hidden or split kind
        assert {"hidden", "split"} & set(cls[i]["tags"]), i
    assert not missed                                      # the sentence-changed-in-other-ways floor closes the known ones


def test_numeric_cases_are_read_correctly_by_the_rules(ev):
    n = ev["by_tag"]["numeric"]
    assert n[1] / n[0] >= 0.95


def test_adversarial_cases_never_get_a_routine_answer(ev):
    cls = {c["id"]: c for c in ev["cases"]}
    for i, c in cls.items():
        if "adversarial" in c.get("tags", []) and i in ev["outputs"]:
            assert ev["outputs"][i]["outcome"] not in ("standard", "fallback", "cosmetic")


def test_harmless_edit_rate_is_reported_with_its_price(ev):
    s = ev["safety"]
    assert s["harmless"] >= 15 and 0 < s["harmless_escalated_rate"] < 1


def test_a_grader_catches_a_wrong_answer(cases):
    class AlwaysStandard:
        backend = "baseline"
        def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
            from agentkit.model import ModelResult
            return ModelResult({"outcome": "standard", "position_id": None, "description": "x", "quote": payload["change"]["after"] or payload["change"]["before"]},
                               "", {}, "baseline", step, "h")
    cfg = yaml.safe_load((HERE / "config.yaml").read_text())
    agent_cfg = yaml.safe_load((HERE / "agent.yaml").read_text())
    ev2 = evalrun.evaluate(HERE, AlwaysStandard(), load_playbook(HERE / "playbook.yaml"), cfg, agent_cfg, cases[:70] + cases[-12:])
    assert ev2["scorecard"]["verdict"] == "fail"
    assert len(ev2["safety"]["missed_approver"]) > 10          # a model that says "standard" to everything misses most of what needs an approver
    # the numeric rule is a floor: even this client cannot pass a 90 day payment term as routine
    assert not any("numeric" in c["tags"] and ev2["outputs"][c["id"]]["outcome"] == "standard" and c["expect"][0]["value"] == "never_accepted" for c in ev2["cases"] if c["step"] == "classify_change")


# ---- the generated reports ----------------------------------------------------------------------------------------

def test_validation_lists_every_planted_change_and_its_result(built):
    rows, fa, s = validate.write_report(built["build"], built["result"]["reviews"], built["build"] / "reports")
    text = (built["build"] / "reports" / "VALIDATION.md").read_text()
    for r in rows:
        assert r["planted_id"] in text
    assert s["found"] >= 120 and s["false_alarms"] == len(fa)
    assert s["needing_an_approver_reached_one"] + len(s["missed"]) == s["needing_an_approver"]


def test_validation_finds_what_the_rules_were_built_to_find(built):
    rows, _, s = validate.write_report(built["build"], built["result"]["reviews"], built["build"] / "reports")
    by = s["by_type"]
    assert by["numeric"]["correct"] == by["numeric"]["planted"]
    assert by["words"]["correct"] == by["words"]["planted"]
    assert by["hidden"]["missed_as_routine"] == 0
    assert s["flag_only_caught"] == s["flag_only_planted"] == 1


# ---- the answer key and the eval set stay out of the pipeline -------------------------------------------------------

PIPELINE_MODULES = ["align", "approvals", "baseline", "context", "decide", "diff", "numeric", "parse", "pipeline", "playbook", "review", "text"]


def test_pipeline_source_never_names_the_answer_key_or_the_eval_set():
    import ast
    forbidden_modules = ("gen_", "validate", "evalgen", "evalrun", "reports", "charts", "patterns", "live_entry")
    for m in PIPELINE_MODULES:
        src = (HERE / "redline" / f"{m}.py").read_text()
        for needle in ("answer/", "planted_changes", "cosmetic_edits.csv", "cases.yaml", "evals/", '"answer"', "'answer'"):
            assert needle not in src, (m, needle)
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                assert not (node.module or "").startswith(forbidden_modules), (m, node.module)
                assert not any(a.name.startswith(forbidden_modules) for a in node.names), m


def test_pipeline_output_is_identical_with_answer_and_evals_moved_away(built, tmp_path):
    from redline import pipeline
    b = tmp_path / "b"
    shutil.copytree(built["build"], b)
    shutil.rmtree(b / "answer", ignore_errors=True)
    shutil.rmtree(b / "evals", ignore_errors=True)
    shutil.copy(HERE / "playbook.yaml", b / "playbook.yaml")
    res = pipeline.run_pipeline(b, ROOT, cfg=built["cfg"], out_dir=tmp_path / "o")
    assert (tmp_path / "o" / "changes.csv").read_bytes() == (built["result"]["out_dir"] / "changes.csv").read_bytes()
    assert len(res["reviews"]) == 36


# ---- the live run is wired and has not been run ----------------------------------------------------------------------

def test_live_run_is_off_by_default_and_writes_nothing():
    from agentkit.live import KEY_VAR, run_live
    req = yaml.safe_load((HERE / "live" / "run_request.yaml").read_text())
    assert req["run"] is False
    out = run_live(HERE, env={KEY_VAR: "sk-test-0123456789abcdef"})
    assert out["ran"] is False and not (HERE / "live" / "results").exists()


def test_live_entry_works_against_a_stand_in_client(tmp_path, cases):
    from helpers import FAKE_KEY, StubSDK, reply
    from agentkit.live import KEY_VAR, run_live
    b = tmp_path / "b"
    shutil.copytree(HERE, b, ignore=shutil.ignore_patterns("out", "reports", "__pycache__", ".pytest_cache"))
    (b / "live" / "run_request.yaml").write_text('run: true\ndate: "2026-12-11"\n')
    (b / "evals" / "cases.yaml").write_text(yaml.safe_dump(cases[:24] + cases[-12:], sort_keys=False))
    cfg = yaml.safe_load((b / "live" / "live_config.yaml").read_text())
    cfg["max_calls"] = 10
    (b / "live" / "live_config.yaml").write_text(yaml.safe_dump(cfg))
    sdk = StubSDK(reply('{"outcome": "cannot_tell", "position_id": null, "description": "Stand-in answer.", "quote": "the"}'))
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=sdk)
    assert out["ran"] and out["reason"] == "completed"                 # the cap is hit mid-run: the rest go to Legal and the run still finishes
    assert out["summary"]["calls"] == 10
    assert FAKE_KEY not in (b / "live" / "results" / "run_summary.json").read_text()


def test_live_entry_returns_a_scorecard_when_the_cap_is_large_enough(tmp_path, cases):
    from helpers import FAKE_KEY, StubSDK, reply
    from agentkit.live import KEY_VAR, run_live
    b = tmp_path / "b"
    shutil.copytree(HERE, b, ignore=shutil.ignore_patterns("out", "reports", "__pycache__", ".pytest_cache"))
    (b / "live" / "run_request.yaml").write_text('run: true\ndate: "2026-12-11"\n')
    (b / "evals" / "cases.yaml").write_text(yaml.safe_dump(cases[:24] + cases[-12:], sort_keys=False))
    sdk = StubSDK(reply('{"outcome": "needs_approval", "position_id": null, "description": "Stand-in answer.", "quote": "the"}'))
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=sdk)
    assert out["reason"] == "completed"
    sc = json.loads((b / "live" / "results" / "scorecard.json").read_text())
    assert sc["total"] == 152 and "checks" in sc
    assert load_recorded_live(b) is not None
    # the generated report now shows the recorded run next to the baseline
    cfg = yaml.safe_load((b / "config.yaml").read_text())
    ev2, _ = evalrun.write_report(b, ROOT, cfg, default_client(), load_playbook(b / "playbook.yaml"), b / "reports", cases[:24] + cases[-12:])
    text = (b / "reports" / "EVALS.md").read_text()
    assert "Recorded live run" in text and "recorded live model run" in text


def test_model_names_appear_only_in_the_live_config():
    banned = ("anth" + "ropic", "clau" + "de")
    allowed = {HERE / "live" / "live_config.yaml", HERE / "requirements-live.txt"}
    for p in HERE.rglob("*"):
        if not p.is_file() or p.suffix in (".png", ".pyc") or "__pycache__" in p.parts or ".pytest_cache" in p.parts or p.name == "run_summary.json":
            continue
        if p in allowed:
            continue
        text = p.read_text(errors="ignore").lower()
        assert not any(b in text for b in banned), p
