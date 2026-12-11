"""A stand-in with the same call shape as the SDK client: client.messages.create(...). No network."""
from types import SimpleNamespace

FAKE_KEY = "sk-ant-test-0123456789abcdef"


class FakeStatusError(Exception):
    def __init__(self, status, text="boom"):
        super().__init__(text)
        self.status_code = status


class APITimeoutError(Exception):
    """Same class name as the SDK's timeout error, which is how the client recognises it."""


def reply(text, in_tokens=10, out_tokens=5, stop="end_turn"):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)],
                           usage=SimpleNamespace(input_tokens=in_tokens, output_tokens=out_tokens), stop_reason=stop)


class StubSDK:
    """Scripted: each item is a response object or an exception to raise. The last item repeats."""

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


SCHEMA = {"type": "object", "required": ["label"], "properties": {"label": {"type": "string", "enum": ["a", "b"]}}}


def live_cfg(**over):
    cfg = {"model": "test-model", "max_calls": 10, "max_output_tokens_per_run": 1000, "timeout_seconds": 5,
           "transient_retries": 1, "transient_wait_seconds": 0}
    cfg.update(over)
    return cfg
