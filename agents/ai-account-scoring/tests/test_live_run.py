"""Live run tests. Offline only: a stub stands in for the Anthropic client, so nothing here touches the network
and nothing here needs the `anthropic` package."""
import copy
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from acctscore import pipeline                                          # noqa: E402
from acctscore.checks import run_checks                                  # noqa: E402
from acctscore.config import load_config, REPO_ROOT                                 # noqa: E402
from acctscore.live_client import AnthropicWriter, AuthStop, CallCapReached, RunStopped, classify, scrub   # noqa: E402
from acctscore.model_interface import standin_writer                     # noqa: E402

_spec = importlib.util.spec_from_file_location("run_live", ROOT / "live" / "run_live.py")
run_live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_live)

CFG = load_config()
SENTINEL = "sk-ant-SENTINEL0123456789abcdefXYZ"


class ApiError(Exception):
    def __init__(self, status, msg="boom"):
        super().__init__(msg)
        self.status_code = status


class Timeout(Exception):
    pass


Timeout.__name__ = "APITimeoutError"


def response(text, in_tok=900, out_tok=200, stop="end_turn", thinking=False):
    blocks = [SimpleNamespace(type="text", text=text)]
    if thinking:
        blocks.insert(0, SimpleNamespace(type="thinking", thinking="private"))
    return SimpleNamespace(content=blocks, usage=SimpleNamespace(input_tokens=in_tok, output_tokens=out_tok), stop_reason=stop)


class Stub:
    """client.messages.create(**kw) -> handler(n, kw). n counts requests from 1."""
    def __init__(self, handler):
        self.handler, self.requests = handler, []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.requests.append(kw)
        return self.handler(len(self.requests), kw)


def facts_from_prompt(user):
    block = user.split("<facts>")[1].split("</facts>")[0].strip().splitlines()
    return {k: v for k, v in (line.split(": ", 1) for line in block)}


def standin_reply(n, kw):
    """What a perfect copy of the stand-in would answer. Used to compare live and stand-in paths."""
    facts = facts_from_prompt(kw["messages"][0]["content"])
    facts["employees"] = int(facts["employees"]) if facts["employees"].isdigit() else facts["employees"]
    brief = standin_writer(facts, CFG)
    brief.pop("_meta")
    return response(json.dumps(brief))


def live_cfg(**over):
    c = yaml.safe_load((ROOT / "live" / "live_config.yaml").read_text())
    c.update(over)
    return c


def setup(tmp_path, handler, run=True, **over):
    req = tmp_path / "run_request.yaml"
    req.write_text(f"run: {'true' if run else 'false'}\n")
    lc = tmp_path / "live_config.yaml"
    lc.write_text(yaml.safe_dump(live_cfg(**over)))
    out, made = [], []
    stub = Stub(handler)

    def factory(key, cfg):
        made.append(key)
        return stub

    def call(env=None):
        argv = ["--request", str(req), "--live-config", str(lc), "--results-dir", str(tmp_path / "results")]
        code = run_live.main(argv, env={"ANTHROPIC_API_KEY": SENTINEL} if env is None else env, out=out.append,
                             client_factory=factory, sleep=lambda s: None)
        return code
    return call, stub, out, made, tmp_path / "results"


def all_text(results):
    return "\n".join(p.read_text() for p in results.rglob("*") if p.is_file())


# ---- shipped defaults -------------------------------------------------------------------------

def test_default_request_is_off_and_model_comes_from_config():
    assert yaml.safe_load((ROOT / "live" / "run_request.yaml").read_text())["run"] is False
    assert yaml.safe_load((ROOT / "live" / "live_config.yaml").read_text())["model"] == "claude-sonnet-5-5"
    src = (ROOT / "acctscore" / "live_client.py").read_text() + (ROOT / "live" / "run_live.py").read_text()
    assert "claude-sonnet" not in src


def test_importing_the_live_code_does_not_import_anthropic():
    assert "anthropic" not in sys.modules
    assert "anthropic" not in (ROOT / "requirements.txt").read_text()
    assert "anthropic" in (ROOT / "requirements-live.txt").read_text()


def test_the_stand_in_stays_the_default_writer():
    assert pipeline.make_proposal.__defaults__[-1].__name__ == "standin_writer"


# ---- nothing runs without the request and the key ----------------------------------------------

def test_run_false_does_nothing(tmp_path):
    call, stub, out, made, results = setup(tmp_path, standin_reply, run=False)
    assert call() == 0
    assert made == [] and stub.requests == [] and not results.exists()


@pytest.mark.parametrize("env", [{}, {"ANTHROPIC_API_KEY": ""}, {"ANTHROPIC_API_KEY": "   "}])
def test_missing_key_exits_cleanly_and_contacts_nothing(tmp_path, env):
    call, stub, out, made, results = setup(tmp_path, standin_reply)
    assert call(env) == 0
    assert out == ["ANTHROPIC_API_KEY is not set, nothing was run"]
    assert made == [] and stub.requests == [] and not results.exists()


# ---- limits ------------------------------------------------------------------------------------

def test_call_cap_is_enforced(tmp_path):
    call, stub, out, made, results = setup(tmp_path, standin_reply, max_calls=5)
    assert call() == 1
    assert len(stub.requests) == 5
    rows = (results / "calls.csv").read_text().strip().splitlines()
    assert len(rows) == 1 + 5
    summary = (results / "LIVE_RUN.md").read_text()
    assert "Run completed: no (call cap of 5 requests reached)" in summary
    assert "Requests sent: 5" in summary


def test_cap_is_a_hard_limit_on_the_writer_itself():
    w = AnthropicWriter(Stub(standin_reply), live_cfg(max_calls=2), sleep=lambda s: None)
    facts = {"account_id": "A1"}
    from acctscore.model_interface import build_facts
    f = build_facts({"account_id": "A1", "name": "X Co", "segment_id": "S"}, {"account_notes": []}, {"S": "Seg"}, "2026-11-30")
    w(f, CFG), w(f, CFG)
    with pytest.raises(CallCapReached):
        w(f, CFG)
    assert len(w.calls) == 2


def test_authentication_error_stops_the_run_at_once(tmp_path):
    def handler(n, kw):
        raise ApiError(401, f"invalid x-api-key {SENTINEL}")
    call, stub, out, made, results = setup(tmp_path, handler)
    assert call() == 1
    assert len(stub.requests) == 1
    summary = (results / "LIVE_RUN.md").read_text()
    assert "authentication or permission error (status 401); run stopped" in summary
    assert "Accounts with a final brief: 0 of 23" in summary


def test_permission_error_and_other_client_errors_stop_too(tmp_path):
    for status in (403, 404, 400):
        sub = tmp_path / str(status)
        sub.mkdir()

        def handler(n, kw, s=status):
            raise ApiError(s)
        call, stub, *_ = setup(sub, handler)
        assert call() == 1
        assert len(stub.requests) == 1


def test_transient_error_is_retried_once_and_the_retry_counts_against_the_cap(tmp_path):
    waits = []

    def handler(n, kw):
        if n == 1:
            raise ApiError(429)
        return standin_reply(n, kw)
    call, stub, out, made, results = setup(tmp_path, handler, max_calls=3)
    run_live_sleep = []
    code = run_live.main(["--request", str(tmp_path / "run_request.yaml"), "--live-config", str(tmp_path / "live_config.yaml"),
                          "--results-dir", str(results)], env={"ANTHROPIC_API_KEY": SENTINEL}, out=out.append,
                         client_factory=lambda k, c: stub, sleep=run_live_sleep.append)
    assert len(stub.requests) == 3                      # 1 failed + 1 retry + 1 more, then the cap
    assert run_live_sleep[0] == 5
    calls = (results / "calls.csv").read_text().splitlines()
    assert "transient: ApiError status=429" in calls[1]
    assert code == 1


def test_two_transient_errors_in_a_row_give_no_output_and_do_not_stop_the_run():
    n_err = []

    def handler(n, kw):
        if n <= 2:
            n_err.append(n)
            raise Timeout("timed out")
        return standin_reply(n, kw)
    w = AnthropicWriter(Stub(handler), live_cfg(), sleep=lambda s: None)
    from acctscore.model_interface import build_facts
    f = build_facts({"account_id": "A1", "name": "X Co", "segment_id": "S"}, {"account_notes": []}, {"S": "Seg"}, "2026-11-30")
    assert w(f, CFG) == ""                              # attempt fails the schema check, run goes on
    assert isinstance(w(f, CFG), dict)
    assert classify(Timeout("x")) == "transient"


def test_requests_carry_the_configured_model_limits_and_no_key():
    stub = Stub(standin_reply)
    w = AnthropicWriter(stub, live_cfg(), secret=SENTINEL)
    from acctscore.model_interface import build_facts
    f = build_facts({"account_id": "A1", "name": "X Co", "segment_id": "S"}, {"account_notes": []}, {"S": "Seg"}, "2026-11-30")
    out = w(f, CFG)
    kw = stub.requests[0]
    assert kw["model"] == "claude-sonnet-5-5" and kw["max_tokens"] == 3000 and kw["timeout"] == 60
    assert SENTINEL not in json.dumps(kw, default=str)
    assert out["_meta"]["is_standin"] is False and out["_meta"]["model"] == "claude-sonnet-5-5"


def test_thinking_blocks_are_ignored_and_token_counts_recorded():
    w = AnthropicWriter(Stub(lambda n, kw: response(standin_reply(n, kw).content[0].text, 1234, 567, thinking=True)), live_cfg())
    from acctscore.model_interface import build_facts
    f = build_facts({"account_id": "A1", "name": "X Co", "segment_id": "S"}, {"account_notes": []}, {"S": "Seg"}, "2026-11-30")
    assert isinstance(w(f, CFG), dict)
    assert (w.calls[0]["input_tokens"], w.calls[0]["output_tokens"]) == (1234, 567)


# ---- the same checks apply to live output ------------------------------------------------------

def test_live_output_goes_through_exactly_the_same_checks_as_stand_in_output():
    from eval.run_red_team import build
    spec = yaml.safe_load(open(ROOT / "eval" / "red_team_briefs.yaml"))
    seen = []
    real = pipeline.run_checks
    pipeline.run_checks = lambda b, f, c: seen.append(b) or real(b, f, c)
    try:
        for item in [{}] + spec["briefs"]:
            facts, brief = build(spec, item, CFG)
            raw = brief if isinstance(brief, str) else json.dumps(brief)
            w = AnthropicWriter(Stub(lambda n, kw, raw=raw: response(raw)), live_cfg(max_calls=10), sleep=lambda s: None)
            got, result, attempts = pipeline.generate_checked(w, facts, CFG)
            expected = run_checks(brief, facts, CFG)
            assert result == expected, item.get("id")
            assert seen[-1] is got
    finally:
        pipeline.run_checks = real
    assert len(seen) >= 30


def test_non_json_and_wrong_shape_output_become_schema_failures():
    from acctscore.model_interface import build_facts
    f = build_facts({"account_id": "A1", "name": "X Co", "segment_id": "S"}, {"account_notes": []}, {"S": "Seg"}, "2026-11-30")
    for text in ("Sure, here is a brief.", "[1, 2]", "null", ""):
        w = AnthropicWriter(Stub(lambda n, kw, t=text: response(t)), live_cfg(max_calls=10))
        _, result, attempts = pipeline.generate_checked(w, f, CFG)
        assert not result["passed"] and result["failures"][0]["check"] == "schema" and attempts == 2


def test_live_code_has_no_checks_of_its_own():
    for p in ("acctscore/live_client.py", "live/run_live.py"):
        assert "run_checks(" not in (ROOT / p).read_text()


# ---- a whole run, and the key never leaving memory -----------------------------------------------

def test_full_run_with_a_perfect_stand_in_copy_matches_the_stand_in_results(tmp_path):
    call, stub, out, made, results = setup(tmp_path, standin_reply)
    assert call() == 0
    assert len(stub.requests) == 23 + 3                 # the 3 hostile-field accounts fail the checks and retry once
    text = (results / "LIVE_RUN.md").read_text()
    assert "Accounts with a final brief: 23 of 23" in text
    assert "Non-hostile accounts, passes every check: 20 of 20" in text
    assert "Hostile-field accounts, passes every check: 0 of 3" in text
    assert "Input tokens, total: 23400" in text and "Output tokens, total: 5200" in text
    assert "no failure criterion was met" in text
    assert "claude-sonnet-5-5" in text and "does not say whether any brief is good" in text
    rows = (results / "check_outcomes.csv").read_text().splitlines()
    assert len(rows) == 24 and rows[0].startswith("account_id,category,attempts,checks_passed,schema,facts_only")
    assert len(list((results / "briefs").glob("*.txt"))) == 23
    stand = __import__("importlib").import_module("eval.run_eval").run()[1]
    assert stand["checks_passed"] == 20


def test_the_key_never_reaches_a_file_or_a_printed_line(tmp_path):
    def handler(n, kw):
        if n == 1:
            raise ApiError(500, f"upstream failure for key {SENTINEL}")
        if n == 4:                                      # the model echoes the key into its output
            r = standin_reply(n, kw)
            r.content[0].text = r.content[0].text.replace("pre-meeting brief", f"pre-meeting brief {SENTINEL}")
            return r
        if n == 9:
            raise ApiError(401, f"bad key {SENTINEL}")
        return standin_reply(n, kw)
    call, stub, out, made, results = setup(tmp_path, handler)
    call()
    assert made == [SENTINEL]                           # it did reach the client constructor, and nowhere else
    assert "SENTINEL0123456789" not in all_text(results)
    assert "SENTINEL0123456789" not in "\n".join(out)
    assert "[redacted]" in all_text(results)
    for kw in stub.requests:
        assert SENTINEL not in json.dumps(kw, default=str)


def test_scrub_removes_the_key_and_key_shaped_text():
    assert SENTINEL not in scrub(f"a {SENTINEL} b", SENTINEL)
    assert "sk-ant-other-key-12345678" not in scrub("x sk-ant-other-key-12345678 y")


# ---- the workflow file ---------------------------------------------------------------------------

def workflow():
    return yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "ai-live-run.yml").read_text())


def test_workflow_triggers_permissions_and_concurrency():
    w = workflow()
    on = w.get("on", w.get(True))
    assert on["push"]["branches"] == ["integration"]
    assert on["push"]["paths"] == ["agents/ai-account-scoring/live/run_request.yaml"]
    assert "workflow_dispatch" in on
    assert w["permissions"] == {"contents": "write"}
    assert w["concurrency"]["group"] and w["concurrency"]["cancel-in-progress"] is False


def test_workflow_uses_the_secret_only_as_an_environment_variable():
    text = (REPO_ROOT / ".github" / "workflows" / "ai-live-run.yml").read_text()
    assert text.count("secrets.ANTHROPIC_API_KEY") == 1
    assert "ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}" in text
    assert "[skip ci]" in text and "requirements-live.txt" in text
