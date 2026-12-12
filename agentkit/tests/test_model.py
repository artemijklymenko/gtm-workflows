import json
import sys

import pytest
from conftest import sub
from stubs import FAKE_KEY, SCHEMA, APITimeoutError, FakeStatusError, StubSDK, live_cfg, reply

from agentkit.model import (
    AuthStop,
    BaselineClient,
    BaselineError,
    CallCapReached,
    FatalModelError,
    LiveClient,
    ModelError,
    ReplayClient,
    ReplayError,
    classify,
    extract_json,
    request_hash,
    scrub,
)

ARGS = dict(step="classify", system="sys", user="usr", schema=SCHEMA, max_output_tokens=100)


# ---- request hash -------------------------------------------------------------------------------------------------

def check_request_hash_is_stable_and_sensitive():
    base = request_hash("s", "a", "b", SCHEMA, "m")
    assert base == request_hash("s", "a", "b", dict(SCHEMA), "m")
    for changed in (("t", "a", "b", SCHEMA, "m"), ("s", "x", "b", SCHEMA, "m"), ("s", "a", "x", SCHEMA, "m"),
                    ("s", "a", "b", {"type": "object"}, "m"), ("s", "a", "b", SCHEMA, "n")):
        assert request_hash(*changed) != base


def check_request_hash_ignores_dict_key_order():
    a = request_hash("s", "a", "b", {"x": 1, "y": 2}, "m")
    assert a == request_hash("s", "a", "b", {"y": 2, "x": 1}, "m")


# ---- baseline -----------------------------------------------------------------------------------------------------

def check_baseline_returns_handler_output():
    c = BaselineClient({"classify": lambda p: {"label": p["want"]}})
    r = c.run(payload={"want": "a"}, **ARGS)
    assert r.data == {"label": "a"} and r.backend == "baseline" and r.step == "classify" and r.ok
    assert r.usage["output_tokens"] == 0 and len(r.request_hash) == 64


def check_baseline_unknown_step_names_the_step():
    with pytest.raises(BaselineError, match="classify"):
        BaselineClient({}).run(**ARGS)


def check_baseline_schema_violation_is_typed_failure():
    r = BaselineClient({"classify": lambda p: {"label": "zzz"}}).run(**ARGS)
    assert r.data is None and r.failure == "invalid_output" and "not one of" in r.errors[0] and not r.ok


def check_baseline_non_dict_is_typed_failure():
    r = BaselineClient({"classify": lambda p: "a"}).run(**ARGS)
    assert r.data is None and r.failure == "invalid_output"


def check_baseline_passes_a_copy_of_payload():
    seen = {}

    def handler(p):
        p["x"] = 1
        seen.update(p)
        return {"label": "a"}
    payload = {}
    BaselineClient({"classify": handler}).run(payload=payload, **ARGS)
    assert payload == {} and seen == {"x": 1}


def check_baseline_without_payload_gets_empty_dict():
    r = BaselineClient({"classify": lambda p: {"label": "a" if p == {} else "b"}}).run(**ARGS)
    assert r.data["label"] == "a"


# ---- extract_json -------------------------------------------------------------------------------------------------

def check_extract_json():
    for text, ok in [
    ('{"a": 1}', True), ('```json\n{"a": 1}\n```', True), ('Here you go: {"a": 1} done', True),
    ("not json", False), ("[1, 2]", False), ("", False), ("{broken", False), ("{a: 1}", False)]:
        obj, err = extract_json(text)
        assert (obj is not None) == ok and (err is None) == ok


# ---- live client against the stub ---------------------------------------------------------------------------------

def make(script, tmp_path, **cfg):
    sdk = StubSDK(script)
    rec = tmp_path / "rec.jsonl"
    return LiveClient(live_cfg(**cfg), FAKE_KEY, client=sdk, sleep=lambda s: None, recording_path=rec), sdk, rec


def test_live_happy_path(tmp_path):
    c, sdk, rec = make([reply('{"label": "a"}')], tmp_path)
    r = c.run(**ARGS)
    assert r.data == {"label": "a"} and r.backend == "live" and r.usage == {"input_tokens": 10, "output_tokens": 5, "calls": 1}
    req = sdk.requests[0]
    assert req["model"] == "test-model" and req["messages"] == [{"role": "user", "content": "usr"}]
    assert "JSON" in req["system"] and req["max_tokens"] == 100 and req["timeout"] == 5


def check_live_model_id_comes_from_config(tmp_path):
    c, sdk, _ = make([reply('{"label": "a"}')], tmp_path, model="another-model")
    c.run(**ARGS)
    assert sdk.requests[0]["model"] == "another-model"


def test_live_call_cap_is_hard(tmp_path):
    c, sdk, _ = make([reply('{"label": "a"}')], tmp_path, max_calls=2)
    c.run(**ARGS)
    c.run(**ARGS)
    with pytest.raises(CallCapReached):
        c.run(**ARGS)
    assert len(sdk.requests) == 2 and c.calls == 2


def check_live_cap_counts_retries(tmp_path):
    c, sdk, _ = make([FakeStatusError(500), FakeStatusError(500), reply('{"label": "a"}')], tmp_path, max_calls=2)
    r = c.run(**ARGS)
    assert r.failure == "unavailable" and len(sdk.requests) == 2
    with pytest.raises(CallCapReached):
        c.run(**ARGS)


def check_live_output_token_cap_stops_before_overspend(tmp_path):
    c, sdk, _ = make([reply('{"label": "a"}', out_tokens=60)], tmp_path, max_output_tokens_per_run=100)
    c.run(**ARGS)
    c.run(**ARGS)
    assert sdk.requests[1]["max_tokens"] == 40                 # only what is left may be asked for
    with pytest.raises(CallCapReached, match="output token cap"):
        c.run(**ARGS)
    assert len(sdk.requests) == 2


def check_live_per_call_token_ceiling(tmp_path):
    c, sdk, _ = make([reply('{"label": "a"}')], tmp_path, max_output_tokens_per_call=30)
    c.run(**ARGS)
    assert sdk.requests[0]["max_tokens"] == 30


def check_live_one_retry_on_transient(tmp_path):
    for err in [FakeStatusError(429), FakeStatusError(503), APITimeoutError("t"), ConnectionError("c")]:
        c, sdk, _ = make([err, reply('{"label": "b"}')], tmp_path)
        r = c.run(**ARGS)
        assert r.data == {"label": "b"} and len(sdk.requests) == 2


def check_live_retry_waits_with_injected_sleep(tmp_path):
    waits = []
    sdk = StubSDK([FakeStatusError(500), reply('{"label": "a"}')])
    c = LiveClient(live_cfg(transient_wait_seconds=7), FAKE_KEY, client=sdk, sleep=waits.append)
    c.run(**ARGS)
    assert waits == [7]


def check_live_transient_twice_is_a_typed_failure_not_a_crash(tmp_path):
    c, sdk, _ = make([FakeStatusError(500)], tmp_path)
    r = c.run(**ARGS)
    assert r.data is None and r.failure == "unavailable" and len(sdk.requests) == 2


def test_live_auth_error_stops_at_once(tmp_path):
    for status in [401, 403]:
        c, sdk, _ = make([FakeStatusError(status)], tmp_path)
        with pytest.raises(AuthStop):
            c.run(**ARGS)
        assert len(sdk.requests) == 1


def check_live_other_errors_stop_at_once(tmp_path):
    for err in [FakeStatusError(400), FakeStatusError(404), ValueError("odd")]:
        c, sdk, _ = make([err], tmp_path)
        with pytest.raises(FatalModelError):
            c.run(**ARGS)
        assert len(sdk.requests) == 1


def test_live_invalid_json_then_valid(tmp_path):
    c, sdk, rec = make([reply("sorry, no"), reply('{"label": "a"}')], tmp_path)
    r = c.run(**ARGS)
    assert r.data == {"label": "a"} and r.usage["calls"] == 2 and r.usage["output_tokens"] == 10
    assert "rejected" in sdk.requests[1]["messages"][0]["content"] and "not JSON" in sdk.requests[1]["messages"][0]["content"]
    assert sdk.requests[1]["messages"][0]["content"].startswith("usr")


def check_live_schema_error_appended_on_retry(tmp_path):
    c, sdk, _ = make([reply('{"label": "zzz"}'), reply('{"label": "b"}')], tmp_path)
    r = c.run(**ARGS)
    assert r.data == {"label": "b"} and "not one of" in sdk.requests[1]["messages"][0]["content"]


def check_live_invalid_twice_gives_typed_failure(tmp_path):
    c, sdk, _ = make([reply("nope")], tmp_path)
    r = c.run(**ARGS)
    assert r.data is None and r.failure == "invalid_output" and r.errors and len(sdk.requests) == 2 and not r.ok


def check_live_reads_only_text_blocks(tmp_path):
    from types import SimpleNamespace
    resp = reply('{"label": "a"}')
    resp.content.insert(0, SimpleNamespace(type="thinking", thinking="hmm"))
    c, _, _ = make([resp], tmp_path)
    assert c.run(**ARGS).data == {"label": "a"}


def check_live_requires_key_and_config(tmp_path):
    with pytest.raises(AuthStop):
        LiveClient(live_cfg(), "", client=StubSDK([reply("{}")]))
    cfg = live_cfg()
    del cfg["max_calls"]
    with pytest.raises(ModelError, match="max_calls"):
        LiveClient(cfg, FAKE_KEY, client=StubSDK([reply("{}")]))


def check_live_does_not_import_sdk_when_client_given(tmp_path):
    sys.modules.pop("anthropic", None)
    c, _, _ = make([reply('{"label": "a"}')], tmp_path)
    c.run(**ARGS)
    assert "anthropic" not in sys.modules


# ---- key hygiene --------------------------------------------------------------------------------------------------

def check_key_never_in_recording_even_if_model_echoes_it(tmp_path):
    c, _, rec = make([reply('{"label": "a", "note": "key %s"}' % FAKE_KEY)], tmp_path)
    c.run(**ARGS)
    assert FAKE_KEY not in rec.read_text() and "sk-ant" not in rec.read_text()


def check_key_never_in_exception_text_or_context(tmp_path):
    for exc in (FakeStatusError(401, f"bad key {FAKE_KEY}"), FakeStatusError(400, f"bad {FAKE_KEY}"), ValueError(FAKE_KEY)):
        c, _, _ = make([exc], tmp_path)
        with pytest.raises(Exception) as info:
            c.run(**ARGS)
        e = info.value
        assert FAKE_KEY not in str(e) and FAKE_KEY not in repr(e)
        assert e.__context__ is None and e.__cause__ is None


def check_key_not_in_repr_or_transient_failure(tmp_path):
    c, _, _ = make([FakeStatusError(500, FAKE_KEY)], tmp_path)
    r = c.run(**ARGS)
    assert FAKE_KEY not in repr(c) and FAKE_KEY not in json.dumps(r.errors)


def check_scrub():
    assert scrub(f"a {FAKE_KEY} b") == "a [redacted] b"
    assert scrub("token abc", secret="abc") == "token [redacted]"
    assert scrub("sk-short") == "sk-short"


def check_classify():
    assert classify(FakeStatusError(401)) == "auth" and classify(FakeStatusError(429)) == "transient"
    assert classify(FakeStatusError(422)) == "fatal" and classify(APITimeoutError()) == "transient"
    assert classify(RuntimeError()) == "fatal"


# ---- recording and replay -----------------------------------------------------------------------------------------

def check_recording_lines_are_complete(tmp_path):
    c, _, rec = make([reply("bad"), reply('{"label": "a"}')], tmp_path)
    c.run(**ARGS)
    lines = [json.loads(x) for x in rec.read_text().splitlines()]
    assert [x["attempt"] for x in lines] == [1, 2] and [x["valid"] for x in lines] == [False, True]
    assert lines[0]["request_hash"] == lines[1]["request_hash"] == request_hash("classify", "sys", "usr", SCHEMA, "test-model")
    assert {"step", "model", "system", "user", "schema", "response_text", "usage", "stop_reason"} <= set(lines[0])


def check_replay_returns_recorded_answer(tmp_path):
    c, _, rec = make([reply("bad"), reply('{"label": "a"}')], tmp_path)
    live = c.run(**ARGS)
    r = ReplayClient(rec).run(**ARGS)
    assert r.data == live.data and r.backend == "replay" and r.request_hash == live.request_hash


def check_replay_with_explicit_model_id(tmp_path):
    c, _, rec = make([reply('{"label": "a"}')], tmp_path)
    c.run(**ARGS)
    assert ReplayClient(rec, model_id="test-model").run(**ARGS).data == {"label": "a"}
    with pytest.raises(ReplayError):
        ReplayClient(rec, model_id="other").run(**ARGS)


def test_replay_miss_names_the_step(tmp_path):
    c, _, rec = make([reply('{"label": "a"}')], tmp_path)
    c.run(**ARGS)
    with pytest.raises(ReplayError, match="step 'other_step'"):
        ReplayClient(rec).run(**{**ARGS, "step": "other_step"})
    with pytest.raises(ReplayError, match="classify"):
        ReplayClient(rec).run(**{**ARGS, "user": "changed"})


def check_replay_missing_file(tmp_path):
    with pytest.raises(ReplayError, match="not found"):
        ReplayClient(tmp_path / "none.jsonl")


def check_replay_empty_file_misses(tmp_path):
    p = tmp_path / "r.jsonl"
    p.write_text("")
    with pytest.raises(ReplayError, match="0 recorded"):
        ReplayClient(p).run(**ARGS)


def check_replay_skips_malformed_lines_and_counts_them(tmp_path):
    c, _, rec = make([reply('{"label": "a"}')], tmp_path)
    c.run(**ARGS)
    rec.write_text("garbage\n" + rec.read_text() + "[1]\n")
    rc = ReplayClient(rec)
    assert rc.skipped == 2 and rc.run(**ARGS).data == {"label": "a"}
    with pytest.raises(ReplayError, match="2 unreadable"):
        rc.run(**{**ARGS, "step": "zzz"})


def check_replay_of_recorded_failure_is_typed_failure(tmp_path):
    c, _, rec = make([reply("nope")], tmp_path)
    c.run(**ARGS)
    r = ReplayClient(rec).run(**ARGS)
    assert r.data is None and r.failure == "invalid_output"


def check_replay_duplicate_lines_last_valid_wins(tmp_path):
    c, _, rec = make([reply('{"label": "a"}')], tmp_path)
    c.run(**ARGS)
    c2 = LiveClient(live_cfg(), FAKE_KEY, client=StubSDK([reply("bad")]), sleep=lambda s: None, recording_path=rec)
    c2.run(**ARGS)                                               # appends two invalid lines for the same hash
    assert ReplayClient(rec).run(**ARGS).data == {"label": "a"}


def check_replay_revalidates_against_current_schema(tmp_path):
    c, _, rec = make([reply('{"label": "a"}')], tmp_path)
    c.run(**ARGS)
    # a different schema is a different hash, so this is a miss and not a silent pass
    with pytest.raises(ReplayError):
        ReplayClient(rec).run(**{**ARGS, "schema": {"type": "object"}})


def test_hashing_scrubbing_and_json_extraction(tmp_path):
    """Hashing scrubbing and json extraction."""
    for check in (
            check_request_hash_is_stable_and_sensitive,
            check_request_hash_ignores_dict_key_order,
            check_scrub,
            check_classify,
            check_extract_json,
    ):
        check()


def test_baseline_back_end(tmp_path):
    """Baseline back end."""
    for check in (
            check_baseline_returns_handler_output,
            check_baseline_unknown_step_names_the_step,
            check_baseline_schema_violation_is_typed_failure,
            check_baseline_non_dict_is_typed_failure,
            check_baseline_passes_a_copy_of_payload,
            check_baseline_without_payload_gets_empty_dict,
    ):
        check()


def test_live_client_config_and_content_blocks(tmp_path):
    """Live client config and content blocks."""
    for check in (
            check_live_model_id_comes_from_config,
            check_live_reads_only_text_blocks,
            check_live_requires_key_and_config,
            check_live_does_not_import_sdk_when_client_given,
    ):
        check(sub(tmp_path, check))


def test_live_client_caps_are_hard(tmp_path):
    """Live client caps are hard."""
    for check in (
            check_live_cap_counts_retries,
            check_live_output_token_cap_stops_before_overspend,
            check_live_per_call_token_ceiling,
    ):
        check(sub(tmp_path, check))


def test_live_client_retries_transient_errors_once(tmp_path):
    """Live client retries transient errors once."""
    for check in (
            check_live_one_retry_on_transient,
            check_live_retry_waits_with_injected_sleep,
            check_live_transient_twice_is_a_typed_failure_not_a_crash,
    ):
        check(sub(tmp_path, check))


def test_live_client_stops_on_fatal_errors(tmp_path):
    """Live client stops on fatal errors."""
    for check in (
            check_live_other_errors_stop_at_once,
    ):
        check(sub(tmp_path, check))


def test_live_client_retries_invalid_output_once(tmp_path):
    """Live client retries invalid output once."""
    for check in (
            check_live_schema_error_appended_on_retry,
            check_live_invalid_twice_gives_typed_failure,
    ):
        check(sub(tmp_path, check))


def test_api_key_never_leaks(tmp_path):
    """Api key never leaks."""
    for check in (
            check_key_never_in_recording_even_if_model_echoes_it,
            check_key_never_in_exception_text_or_context,
            check_key_not_in_repr_or_transient_failure,
    ):
        check(sub(tmp_path, check))


def test_recording_round_trips_through_replay(tmp_path):
    """Recording round trips through replay."""
    for check in (
            check_recording_lines_are_complete,
            check_replay_returns_recorded_answer,
            check_replay_with_explicit_model_id,
            check_replay_of_recorded_failure_is_typed_failure,
            check_replay_duplicate_lines_last_valid_wins,
            check_replay_revalidates_against_current_schema,
    ):
        check(sub(tmp_path, check))


def test_replay_errors_are_clear(tmp_path):
    """Replay errors are clear."""
    for check in (
            check_replay_missing_file,
            check_replay_empty_file_misses,
            check_replay_skips_malformed_lines_and_counts_them,
    ):
        check(sub(tmp_path, check))
