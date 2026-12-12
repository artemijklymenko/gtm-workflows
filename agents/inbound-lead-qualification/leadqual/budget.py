"""A call and token cap around any model client. The run stops cleanly at the cap: the caller sends what is left to a person."""
from agentkit.model import CallCapReached


class CappedClient:
    def __init__(self, inner, max_calls, max_output_tokens, tokens_per_baseline_call=0):
        self.inner, self.max_calls, self.max_tokens = inner, int(max_calls), int(max_output_tokens)
        self.per_call = int(tokens_per_baseline_call)
        self.calls = 0
        self.output_tokens = 0
        self.backend = getattr(inner, "backend", "unknown")

    @property
    def stopped(self):
        return self.calls >= self.max_calls or self.output_tokens >= self.max_tokens

    def run(self, **kw):
        if self.calls >= self.max_calls:
            raise CallCapReached(f"call cap of {self.max_calls} reached")
        if self.output_tokens >= self.max_tokens:
            raise CallCapReached(f"output token cap of {self.max_tokens} reached")
        res = self.inner.run(**kw)
        self.calls += int((res.usage or {}).get("calls", 1) or 1)
        self.output_tokens += int((res.usage or {}).get("output_tokens", 0) or 0) or (self.per_call if self.backend == "baseline" else 0)
        return res
