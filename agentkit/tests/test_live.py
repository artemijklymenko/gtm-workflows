import json
import subprocess
import sys

import conftest
import pytest
import yaml
from conftest import sub
from stubs import FAKE_KEY, FakeStatusError, StubSDK, live_cfg, reply

from agentkit.live import KEY_VAR, NO_KEY, NOT_REQUESTED, LiveSetupError, main, run_live

ENTRY = '''
from agentkit.evals import run_evals, scorecard

SCHEMA = {"type": "object", "required": ["label"], "properties": {"label": {"type": "string"}}}
CASES = [{"id": "c1", "step": "classify", "input": {"t": "a"}, "expect": {"grader": "exact", "field": "label", "value": "a"}},
         {"id": "c2", "step": "classify", "input": {"t": "b"}, "expect": {"grader": "exact", "field": "label", "value": "b"}}]


def live_entry(client):
    def step(name, inp):
        return client.run(step=name, system="s", user=inp["t"], schema=SCHEMA, max_output_tokens=50).data
    return {"scorecard": scorecard(run_evals(CASES, step), {"overall": 0.5}), "notes": "Demo notes."}
'''


def make_build(tmp_path, run=True, date="2026-12-11", cfg_over=None, entry=ENTRY, module="entry_mod", request=True):
    b = tmp_path / "agents" / "demo"
    (b / "live").mkdir(parents=True)
    if request:
        req = {"run": run}
        if date:
            req["date"] = date
        (b / "live" / "run_request.yaml").write_text(yaml.safe_dump(req))
    cfg = live_cfg(entry_module=module, max_output_tokens_per_run=500)
    cfg.update(cfg_over or {})
    (b / "live" / "live_config.yaml").write_text(yaml.safe_dump(cfg))
    if entry is not None:
        (b / f"{module}.py").write_text(entry)
    return b


@pytest.fixture(autouse=True)
def fresh_modules():
    before = set(sys.modules)
    yield
    for name in set(sys.modules) - before:
        if name.startswith("entry_mod"):
            del sys.modules[name]


def files(b):
    r = b / "live" / "results"
    return sorted(p.name for p in r.iterdir()) if r.is_dir() else []


def ok_sdk():
    return StubSDK([reply('{"label": "a"}', 7, 3), reply('{"label": "b"}', 7, 3)])


# ---- does nothing -------------------------------------------------------------------------------------------------

def check_nothing_without_run_flag_even_with_key(tmp_path):
    b = make_build(tmp_path, run=False)
    sdk = ok_sdk()
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=sdk)
    assert out == {"ran": False, "reason": NOT_REQUESTED} and sdk.requests == [] and files(b) == []


def check_nothing_without_key_even_with_flag(tmp_path):
    b = make_build(tmp_path)
    sdk = ok_sdk()
    for env in ({}, {KEY_VAR: ""}):
        assert run_live(b, env=env, sdk=sdk) == {"ran": False, "reason": NO_KEY}
    assert sdk.requests == [] and files(b) == []


def check_flag_must_be_boolean_true(tmp_path):
    for value in ("true", "yes", 1, None):
        b = make_build(tmp_path / str(value), run=value)
        assert run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())["ran"] is False


def check_missing_request_file_is_not_a_run(tmp_path):
    b = make_build(tmp_path, request=False)
    assert run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())["ran"] is False and files(b) == []


def check_no_entry_module_is_imported_when_not_requested(tmp_path):
    b = make_build(tmp_path, run=False, entry="raise RuntimeError('imported')")
    assert run_live(b, env={KEY_VAR: FAKE_KEY})["ran"] is False


def test_main_prints_one_line_and_exits_zero_without_flag(tmp_path, capsys):
    b = conftest.ROOT / "agentkit" / "tests" / "_tmp_build_for_main"
    try:
        (b / "live").mkdir(parents=True)
        (b / "live" / "run_request.yaml").write_text("run: false\n")
        assert main(["agentkit/tests/_tmp_build_for_main"]) == 0
        assert capsys.readouterr().out.strip() == NOT_REQUESTED
        assert list(b.rglob("results")) == []
    finally:
        for p in sorted(b.rglob("*"), reverse=True):
            p.rmdir() if p.is_dir() else p.unlink()
        b.rmdir()


def test_main_rejects_paths_outside_the_repo_and_bad_usage(capsys):
    assert main(["../../etc"]) == 2 and main([]) == 2 and main(["no/such/folder"]) == 2


# ---- a real (stubbed) run -----------------------------------------------------------------------------------------

def test_run_writes_the_four_files(tmp_path):
    b = make_build(tmp_path)
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
    assert out["ran"] and out["reason"] == "completed"
    assert files(b) == ["recording.jsonl", "run_summary.json", "scorecard.json", "scorecard.md"]
    s = json.loads((b / "live" / "results" / "run_summary.json").read_text())
    assert s == {"build": "demo", "model": "test-model", "date": "2026-12-11", "calls": 2, "input_tokens": 14, "output_tokens": 6,
                 "stop_reason": "completed", "detail": "", "last_model_stop_reason": "end_turn"}
    md = (b / "live" / "results" / "scorecard.md").read_text()
    assert "Live scorecard" in md and "2 of 2 cases passed" in md and "Demo notes." in md
    assert len((b / "live" / "results" / "recording.jsonl").read_text().splitlines()) == 2


def test_no_result_file_contains_the_key(tmp_path):
    b = make_build(tmp_path)
    sdk = StubSDK([reply('{"label": "a", "echo": "%s"}' % FAKE_KEY), reply('{"label": "b"}')])
    run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=sdk)
    for p in (b / "live" / "results").iterdir():
        assert FAKE_KEY not in p.read_text() and "sk-ant" not in p.read_text()


def check_date_comes_from_the_request_file(tmp_path):
    b = make_build(tmp_path, date="2031-01-02")
    run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
    assert json.loads((b / "live" / "results" / "run_summary.json").read_text())["date"] == "2031-01-02"


def check_missing_or_bad_date_refuses_to_start(tmp_path):
    for date in (None, "yesterday", "11/12/2026"):
        b = make_build(tmp_path / str(date).replace("/", "_"), date=date)
        with pytest.raises(LiveSetupError, match="date"):
            run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
        assert files(b) == []


def check_results_are_replayable_by_the_replay_client(tmp_path):
    from agentkit.model import ReplayClient
    b = make_build(tmp_path)
    run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
    rc = ReplayClient(b / "live" / "results" / "recording.jsonl")
    schema = {"type": "object", "required": ["label"], "properties": {"label": {"type": "string"}}}
    assert rc.run(step="classify", system="s", user="b", schema=schema).data == {"label": "b"}


def check_second_run_replaces_the_first(tmp_path):
    b = make_build(tmp_path)
    run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
    run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
    assert len((b / "live" / "results" / "recording.jsonl").read_text().splitlines()) == 2


# ---- stops --------------------------------------------------------------------------------------------------------

def test_call_cap_stop_is_recorded(tmp_path):
    b = make_build(tmp_path, cfg_over={"max_calls": 1})
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
    assert out["reason"] == "call_cap_reached"
    s = json.loads((b / "live" / "results" / "run_summary.json").read_text())
    assert s["calls"] == 1 and s["stop_reason"] == "call_cap_reached"
    assert "stopped before it finished" in (b / "live" / "results" / "scorecard.md").read_text()
    assert "scorecard.json" not in files(b)


def check_auth_stop_is_recorded_and_key_absent(tmp_path):
    b = make_build(tmp_path)
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=StubSDK([FakeStatusError(401, FAKE_KEY)]))
    assert out["reason"] == "auth_stop"
    for p in (b / "live" / "results").iterdir():
        assert FAKE_KEY not in p.read_text()


def check_fatal_error_stop(tmp_path):
    out = run_live(make_build(tmp_path), env={KEY_VAR: FAKE_KEY}, sdk=StubSDK([FakeStatusError(400)]))
    assert out["reason"] == "fatal_error"


def check_entry_exception_is_recorded_without_its_text(tmp_path):
    b = make_build(tmp_path, entry="def live_entry(client):\n    raise ValueError('secret detail')\n")
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
    assert out["reason"] == "entry_error" and "secret detail" not in json.dumps(out)


def check_entry_returning_junk_is_flagged(tmp_path):
    b = make_build(tmp_path, entry="def live_entry(client):\n    return {'x': 1}\n")
    assert run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())["reason"] == "entry_returned_no_scorecard"


def check_setup_errors_are_clear_and_write_nothing(tmp_path):
    cases = [(dict(entry=None), "cannot be imported"), (dict(entry="x = 1\n"), "no function"),
             (dict(cfg_over={"entry_module": ""}), "entry_module"), (dict(cfg_over={"max_calls": None}), "max_calls")]
    for i, (kw, msg) in enumerate(cases):
        b = make_build(tmp_path / str(i), module=f"entry_mod_{i}", **kw)
        if kw.get("cfg_over") == {"max_calls": None}:
            cfg = yaml.safe_load((b / "live" / "live_config.yaml").read_text())
            del cfg["max_calls"]
            (b / "live" / "live_config.yaml").write_text(yaml.safe_dump(cfg))
        with pytest.raises(LiveSetupError, match=msg):
            run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
        assert files(b) == []


def check_bad_request_or_config_yaml(tmp_path):
    b = make_build(tmp_path)
    (b / "live" / "run_request.yaml").write_text("run: [")
    with pytest.raises(LiveSetupError, match="not valid YAML"):
        run_live(b, env={KEY_VAR: FAKE_KEY})
    (b / "live" / "run_request.yaml").write_text("run: true\ndate: 2026-12-11\n")
    (b / "live" / "live_config.yaml").unlink()
    with pytest.raises(LiveSetupError, match="not found"):
        run_live(b, env={KEY_VAR: FAKE_KEY})


def check_package_imports_without_the_sdk_installed():
    code = ("import sys\nsys.modules['anthropic'] = None\n"
            "import agentkit.model, agentkit.live, agentkit.evals, agentkit.approval, agentkit.audit, agentkit.guard, agentkit.manifest\n"
            "print('ok')")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=str(conftest.ROOT))
    assert out.stdout.strip() == "ok", out.stderr


def check_sdk_not_imported_by_importing_or_by_stubbed_run():
    code = ("import sys, agentkit.live, agentkit.model\nprint('anthropic' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=str(conftest.ROOT))
    assert out.stdout.strip() == "False", out.stderr


def check_python_module_entry_runs_from_the_repo_root():
    out = subprocess.run([sys.executable, "-m", "agentkit.live"], capture_output=True, text=True, cwd=str(conftest.ROOT))
    assert out.returncode == 2 and "usage" in out.stdout


def test_live_run_does_nothing_unless_asked(tmp_path):
    """Live run does nothing unless asked."""
    for check in (
            check_nothing_without_run_flag_even_with_key,
            check_nothing_without_key_even_with_flag,
            check_flag_must_be_boolean_true,
            check_missing_request_file_is_not_a_run,
            check_no_entry_module_is_imported_when_not_requested,
    ):
        check(sub(tmp_path, check))


def test_live_run_results_are_dated_replayable_and_replaced(tmp_path):
    """Live run results are dated replayable and replaced."""
    for check in (
            check_date_comes_from_the_request_file,
            check_results_are_replayable_by_the_replay_client,
            check_second_run_replaces_the_first,
    ):
        check(sub(tmp_path, check))


def test_live_run_setup_errors_write_nothing(tmp_path):
    """Live run setup errors write nothing."""
    for check in (
            check_missing_or_bad_date_refuses_to_start,
            check_setup_errors_are_clear_and_write_nothing,
            check_bad_request_or_config_yaml,
    ):
        check(sub(tmp_path, check))


def test_live_run_records_auth_and_fatal_stops(tmp_path):
    """Live run records auth and fatal stops."""
    for check in (
            check_auth_stop_is_recorded_and_key_absent,
            check_fatal_error_stop,
    ):
        check(sub(tmp_path, check))


def test_live_run_records_entry_problems(tmp_path):
    """Live run records entry problems."""
    for check in (
            check_entry_exception_is_recorded_without_its_text,
            check_entry_returning_junk_is_flagged,
    ):
        check(sub(tmp_path, check))


def test_package_imports_cleanly_and_has_an_entry_point(tmp_path):
    """Package imports cleanly and has an entry point."""
    for check in (
            check_package_imports_without_the_sdk_installed,
            check_sdk_not_imported_by_importing_or_by_stubbed_run,
            check_python_module_entry_runs_from_the_repo_root,
    ):
        check()


# ---- review fixes: the build path, and a key that an entry module lets slip into its own text ----------------------

LEAKY_ENTRY = '''
from agentkit.evals import EvalResult, scorecard

def live_entry(client):
    key = "%s"
    return {"scorecard": scorecard([EvalResult("case-" + key, "s", ["t-" + key], False, 0.0)], {"overall": 0.5}), "notes": "n " + key}
''' % FAKE_KEY

RAISING_ENTRY = '''
from agentkit.model import FatalModelError

def live_entry(client):
    raise FatalModelError("provider said: bad request for %s")
''' % FAKE_KEY


def test_main_refuses_an_existing_folder_outside_the_repo_even_when_asked_to_run(tmp_path, monkeypatch, capsys):
    b = make_build(tmp_path)
    monkeypatch.setenv(KEY_VAR, FAKE_KEY)
    assert main([str(b)]) == 2
    assert "inside the repository" in capsys.readouterr().out and files(b) == []


def test_main_refuses_a_link_inside_the_repo_that_points_outside(tmp_path, monkeypatch, capsys):
    b = make_build(tmp_path)
    link = conftest.ROOT / "agentkit" / "tests" / "_tmp_link_for_main"
    monkeypatch.setenv(KEY_VAR, FAKE_KEY)
    try:
        link.symlink_to(b, target_is_directory=True)
        assert main(["agentkit/tests/_tmp_link_for_main"]) == 2
    finally:
        link.unlink()
    assert "inside the repository" in capsys.readouterr().out and files(b) == []


def test_a_key_inside_text_from_the_entry_module_never_reaches_a_result_file(tmp_path):
    b = make_build(tmp_path, entry=LEAKY_ENTRY)
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
    assert out["ran"] and out["reason"] == "completed"
    for p in (b / "live" / "results").iterdir():
        assert FAKE_KEY not in p.read_text(), p.name
    assert "case-[redacted]" in (b / "live" / "results" / "scorecard.md").read_text()


def test_a_key_inside_a_stop_reason_never_reaches_the_run_summary(tmp_path):
    b = make_build(tmp_path, entry=RAISING_ENTRY)
    out = run_live(b, env={KEY_VAR: FAKE_KEY}, sdk=ok_sdk())
    assert out["reason"] == "fatal_error"
    for p in (b / "live" / "results").iterdir():
        assert FAKE_KEY not in p.read_text(), p.name
    assert "[redacted]" in (b / "live" / "results" / "run_summary.json").read_text()
