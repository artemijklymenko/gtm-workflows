from orgmap.classify import baseline_classify
from orgmap.draft import baseline_draft

from agentkit.model import BaselineClient, ModelResult


def baseline():
    return BaselineClient({"classify_title": baseline_classify, "draft_outreach": baseline_draft})


class FailingClient:
    """A back end whose every call fails the way a timeout does."""
    backend = "stub"

    def __init__(self, failure="unavailable"):
        self.failure, self.calls = failure, 0

    def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
        self.calls += 1
        return ModelResult(None, "", {"input_tokens": 0, "output_tokens": 0, "calls": 1}, "stub", step, "x", self.failure, ["boom"])


class FixedClient:
    """Returns one fixed answer per step, and remembers every request."""
    backend = "stub"

    def __init__(self, answers):
        self.answers, self.requests = answers, []

    def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
        from agentkit.schema import validate
        self.requests.append({"step": step, "system": system, "user": user, "payload": payload})
        data = self.answers[step]
        errors = validate(data, schema)
        if errors:
            return ModelResult(None, "", {"output_tokens": 5}, "stub", step, "x", "invalid_output", errors)
        return ModelResult(data, "", {"output_tokens": 5}, "stub", step, "x")


# ---- a stand-in with the same call shape as the SDK client. No network. -------------------------------------------
from types import SimpleNamespace  # noqa: E402

FAKE_KEY = "sk-ant-test-0123456789abcdef"


def reply(text, in_tokens=10, out_tokens=5, stop="end_turn"):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], usage=SimpleNamespace(input_tokens=in_tokens, output_tokens=out_tokens), stop_reason=stop)


class StubSDK:
    """Scripted: each item is a response or an exception to raise. The last item repeats."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.requests.append(kw)
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, Exception):
            raise item
        return item


def live_cfg(**over):
    cfg = {"model": "test-model", "max_calls": 10, "max_output_tokens_per_run": 1000, "timeout_seconds": 5, "transient_retries": 1, "transient_wait_seconds": 0}
    cfg.update(over)
    return cfg
