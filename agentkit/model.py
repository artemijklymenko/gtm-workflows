"""One contract for any model step, three back ends behind it.

    result = client.run(step="classify_lead", system=..., user=..., schema=..., max_output_tokens=..., payload={...})
    # -> ModelResult(data, text, usage, backend, step, request_hash, failure, errors)

* BaselineClient: plain Python handlers, one per step. The default in tests and CI. Scored like the live model.
* ReplayClient: replays recorded live answers keyed by request hash. No network.
* LiveClient: calls the provider's Messages API. The SDK is imported lazily, inside the class.

Protects against: an unbounded live run (call cap, token cap), a leaked key (scrubbed from every written file and
every exception text), malformed output (validated, one retry, then a typed failure the caller routes to a person).
Does not protect against: a valid-looking answer that is wrong, or a prompt injection that the answer obeyed.
Run the guard and the approval step for those.
"""
import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from .schema import validate

KEY_LIKE = re.compile(r"sk-[A-Za-z0-9_\-]{8,}")
TRANSIENT_NAMES = {"APITimeoutError", "APIConnectionError", "TimeoutError", "ConnectionError", "ReadTimeout", "ConnectTimeout"}
DEFAULT_MODEL_FOR_HASH = "baseline"


class ModelError(Exception):
    """Base class for errors from this module."""


class RunStopped(ModelError):
    """The whole run must end now. `reason` says why. Callers must not catch this and carry on."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class CallCapReached(RunStopped):
    """The call cap or the output token cap was reached."""


class AuthStop(RunStopped):
    """The API refused the key or the permission. Never retried."""


class FatalModelError(RunStopped):
    """A non-transient error that is not an auth error."""


class TransientExhausted(ModelError):
    """Internal: a transient error on every allowed try. The step fails, the run goes on."""


class ReplayError(ModelError):
    """A recording is missing, or has no answer for this request."""


class BaselineError(ModelError):
    """No baseline handler is registered for the step."""


@dataclass
class ModelResult:
    """What every back end returns. `data` is None when the step failed: read `failure` and `errors`."""
    data: dict | None
    text: str
    usage: dict
    backend: str
    step: str
    request_hash: str
    failure: str | None = None
    errors: list = field(default_factory=list)

    @property
    def ok(self):
        return self.data is not None and self.failure is None


def scrub(text, secret=None):
    """Remove the key value, and anything shaped like a key, from text that may be stored or printed."""
    text = str(text)
    if secret:
        text = text.replace(secret, "[redacted]")
    return KEY_LIKE.sub("[redacted]", text)


def canonical(obj):
    """Canonical JSON text: sorted keys, no spaces. The basis of every hash here."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def request_hash(step, system, user, schema, model_id):
    """sha256 over step, system, user, schema and model id."""
    body = canonical({"step": step, "system": system, "user": user, "schema": schema, "model": model_id})
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def extract_json(text):
    """Parse a JSON object from model text. Tolerates a code fence or prose around one object. Returns (obj, error)."""
    raw = (text or "").strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", raw, re.S)
    if fence:
        raw = fence.group(1)
    try:
        obj = json.loads(raw)
    except ValueError:
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            return None, "reply is not JSON"
        try:
            obj = json.loads(raw[start:end + 1])
        except ValueError:
            return None, "reply is not JSON"
    if not isinstance(obj, dict):
        return None, "reply is JSON but not an object"
    return obj, None


class ModelClient:
    """Common shape. Subclasses implement `run`."""
    backend = "abstract"

    def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
        raise NotImplementedError


class BaselineClient(ModelClient):
    """Deterministic rules-based stand-in. `handlers` maps a step name to a function (payload: dict) -> dict.

    The structured `payload` goes in beside the prompt so a handler never parses prompt text. Handler output is
    validated against the schema like any model output.
    """
    backend = "baseline"

    def __init__(self, handlers):
        self.handlers = dict(handlers)
        self.calls = 0

    def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
        rh = request_hash(step, system, user, schema, DEFAULT_MODEL_FOR_HASH)
        if step not in self.handlers:
            raise BaselineError(f"no baseline handler registered for step {step!r}")
        self.calls += 1
        data = self.handlers[step](dict(payload or {}))
        text = canonical(data) if isinstance(data, dict) else str(data)
        usage = {"input_tokens": 0, "output_tokens": 0, "calls": 1}
        if not isinstance(data, dict):
            return ModelResult(None, text, usage, self.backend, step, rh, "invalid_output", ["handler did not return an object"])
        errors = validate(data, schema)
        if errors:
            return ModelResult(None, text, usage, self.backend, step, rh, "invalid_output", errors)
        return ModelResult(data, text, usage, self.backend, step, rh)


class ReplayClient(ModelClient):
    """Replays a recording written by LiveClient. A miss raises ReplayError that names the step.

    `model_id` fixes the model id used in the hash. When None, every model id found in the recording is tried.
    """
    backend = "replay"

    def __init__(self, recording_path, model_id=None):
        self.path = Path(recording_path)
        if not self.path.is_file():
            raise ReplayError(f"recording not found: {self.path}")
        self.entries, self.skipped, models = {}, 0, set()
        for line in self.path.read_text().splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                key = entry["request_hash"]
            except (ValueError, KeyError, TypeError):
                self.skipped += 1
                continue
            models.add(entry.get("model"))
            prev = self.entries.get(key)
            if prev is None or entry.get("valid") or not prev.get("valid"):
                self.entries[key] = entry          # the last valid answer wins; else the last answer
        self.model_ids = [model_id] if model_id else sorted(m for m in models if m)

    def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
        for model in self.model_ids or [DEFAULT_MODEL_FOR_HASH]:
            rh = request_hash(step, system, user, schema, model)
            entry = self.entries.get(rh)
            if entry is not None:
                break
        else:
            raise ReplayError(f"no recorded answer for step {step!r} (request hash {rh[:12]}); "
                              f"{len(self.entries)} recorded, {self.skipped} unreadable lines in {self.path.name}")
        usage = dict(entry.get("usage") or {})
        usage.setdefault("calls", 1)
        text = entry.get("response_text", "")
        data, err = extract_json(text)
        errors = [err] if err else (validate(data, schema) if data is not None else [])
        if err or errors:
            return ModelResult(None, text, usage, self.backend, step, rh, "invalid_output", errors)
        return ModelResult(data, text, usage, self.backend, step, rh)


def status_of(exc):
    s = getattr(exc, "status_code", None)
    if s is None:
        s = getattr(getattr(exc, "response", None), "status_code", None)
    return s if isinstance(s, int) else None


def classify(exc):
    """'auth', 'transient' or 'fatal'."""
    s = status_of(exc)
    if s in (401, 403):
        return "auth"
    if s is not None:
        return "transient" if (s == 429 or s >= 500) else "fatal"
    if isinstance(exc, (TimeoutError, ConnectionError)) or type(exc).__name__ in TRANSIENT_NAMES:
        return "transient"
    return "fatal"


LIVE_KEYS = ("model", "max_calls", "max_output_tokens_per_run", "timeout_seconds", "transient_retries")


class LiveClient(ModelClient):
    """Calls the model provider's Messages API.

    `config` keys: model, max_calls, max_output_tokens_per_run, timeout_seconds, transient_retries,
    optional transient_wait_seconds (default 5), max_output_tokens_per_call, recording_path.
    `client` is anything with client.messages.create(...). When None, the official SDK client is built lazily.
    The key is held only to build the client and to scrub text. It is never printed, logged or written.
    """
    backend = "live"

    def __init__(self, config, api_key, client=None, sleep=time.sleep, recording_path=None):
        missing = [k for k in LIVE_KEYS if k not in config]
        if missing:
            raise ModelError(f"live config is missing: {', '.join(missing)}")
        if not api_key:
            raise AuthStop("no API key given")
        self.cfg = dict(config)
        self._secret = api_key
        self._client = client
        self._sleep = sleep
        rec = recording_path or config.get("recording_path")
        self.recording_path = Path(rec) if rec else None
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.stop_reasons = []

    def __repr__(self):
        return f"LiveClient(model={self.cfg['model']!r}, calls={self.calls})"

    def _sdk(self):
        if self._client is None:
            import anthropic                          # lazy: only a live run needs the package
            # max_retries=0: this class does its own single retry, so the request count is exact.
            self._client = anthropic.Anthropic(api_key=self._secret, max_retries=0, timeout=self.cfg["timeout_seconds"])
        return self._client

    def _scrub(self, text):
        return scrub(text, self._secret)

    def _record(self, entry):
        if self.recording_path is None:
            return
        self.recording_path.parent.mkdir(parents=True, exist_ok=True)
        line = self._scrub(json.dumps(entry, sort_keys=True, ensure_ascii=True))
        with open(self.recording_path, "a") as f:
            f.write(line + "\n")

    def _one_call(self, system, user, max_tokens):
        """One counted HTTP request with at most the configured transient retries. Returns (text, usage, stop_reason)."""
        stop = None                                    # set inside the except block, raised after it
        for attempt in range(int(self.cfg["transient_retries"]) + 1):
            if self.calls >= self.cfg["max_calls"]:
                raise CallCapReached(f"call cap of {self.cfg['max_calls']} requests reached")
            remaining = self.cfg["max_output_tokens_per_run"] - self.output_tokens
            if remaining <= 0:
                raise CallCapReached(f"output token cap of {self.cfg['max_output_tokens_per_run']} reached")
            self.calls += 1
            try:
                resp = self._sdk().messages.create(
                    model=self.cfg["model"], max_tokens=max(1, min(max_tokens, remaining)), system=system,
                    messages=[{"role": "user", "content": user}], timeout=self.cfg["timeout_seconds"])
            except Exception as exc:                  # noqa: BLE001  any SDK or transport error
                kind = classify(exc)
                msg = self._scrub(f"{type(exc).__name__} status={status_of(exc)}")
                if kind == "auth":
                    stop = AuthStop(f"authentication or permission error ({msg}); run stopped")
                elif kind == "fatal":
                    stop = FatalModelError(f"non-transient error ({msg}); run stopped")
                elif attempt >= int(self.cfg["transient_retries"]):
                    stop = TransientExhausted(f"transient error on every try ({msg})")
            else:
                usage_obj = getattr(resp, "usage", None)
                usage = {"input_tokens": int(getattr(usage_obj, "input_tokens", 0) or 0),
                         "output_tokens": int(getattr(usage_obj, "output_tokens", 0) or 0)}
                self.input_tokens += usage["input_tokens"]
                self.output_tokens += usage["output_tokens"]
                stop_reason = str(getattr(resp, "stop_reason", "") or "")
                self.stop_reasons.append(stop_reason)
                text = "".join(getattr(b, "text", "") or "" for b in (getattr(resp, "content", None) or [])
                               if getattr(b, "type", None) == "text")
                return text, usage, stop_reason
            if stop is not None:
                raise stop                              # raised outside the except block: no key in __context__
            self._sleep(self.cfg.get("transient_wait_seconds", 5))
        raise FatalModelError("run stopped")           # unreachable

    def run(self, step, system, user, schema, max_output_tokens=1000, payload=None):
        model = self.cfg["model"]
        rh = request_hash(step, system, user, schema, model)
        sys_full = (f"{system}\n\nReply with one JSON object only, no prose and no code fence, that matches this JSON Schema:\n"
                    f"{canonical(schema)}")
        per_call = self.cfg.get("max_output_tokens_per_call")
        max_tokens = min(max_output_tokens, per_call) if per_call else max_output_tokens
        usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0}
        user_sent, text, errors = user, "", []
        for attempt in (1, 2):
            try:
                text, u, stop_reason = self._one_call(sys_full, user_sent, max_tokens)
            except TransientExhausted as exc:
                usage["calls"] += 1
                return ModelResult(None, "", usage, self.backend, step, rh, "unavailable", [str(exc)])
            usage["input_tokens"] += u["input_tokens"]
            usage["output_tokens"] += u["output_tokens"]
            usage["calls"] += 1
            data, err = extract_json(text)
            errors = [err] if err else (validate(data, schema) if data is not None else [])
            valid = data is not None and not errors
            self._record({"request_hash": rh, "step": step, "model": model, "system": system, "user": user,
                          "user_sent": user_sent, "schema": schema, "attempt": attempt, "response_text": text,
                          "usage": u, "stop_reason": stop_reason, "valid": valid})
            if valid:
                return ModelResult(data, text, usage, self.backend, step, rh)
            user_sent = (f"{user}\n\nYour previous reply was rejected: {'; '.join(errors)[:500]}. "
                         "Reply again with one valid JSON object only.")
        return ModelResult(None, text, usage, self.backend, step, rh, "invalid_output", errors)
