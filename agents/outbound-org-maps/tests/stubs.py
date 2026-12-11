from agentkit.model import BaselineClient, ModelResult
from orgmap.classify import baseline_classify
from orgmap.draft import baseline_draft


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
