"""A wrapper that counts every model call and stops the run at the cap in config."""
from agentkit.model import CallCapReached


class BudgetedClient:
    """Wraps any agentkit client. Raises CallCapReached before a call that would pass the cap."""
    def __init__(self, inner, max_calls, max_output_tokens):
        self.inner, self.max_calls, self.max_output_tokens = inner, int(max_calls), int(max_output_tokens)
        self.calls, self.output_tokens, self.failures = 0, 0, 0

    @property
    def backend(self):
        return getattr(self.inner, "backend", "unknown")

    def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
        if self.calls >= self.max_calls:
            raise CallCapReached(f"model call cap of {self.max_calls} reached")
        if self.output_tokens >= self.max_output_tokens:
            raise CallCapReached(f"output token cap of {self.max_output_tokens} reached")
        result = self.inner.run(step=step, system=system, user=user, schema=schema, max_output_tokens=max_output_tokens, payload=payload)
        self.calls += 1
        self.output_tokens += int((result.usage or {}).get("output_tokens", 0))
        if not result.ok:
            self.failures += 1
        return result
