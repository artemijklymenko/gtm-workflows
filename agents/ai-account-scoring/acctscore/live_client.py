"""A real brief writer behind the same contract as the stand-in: writer(facts, cfg, retry_note) -> brief.

Used only when asked for explicitly, by live/run_live.py. Nothing else imports it, and it does not import the
`anthropic` package at module level, so tests and CI do not need that package. Tests pass a stub in place of the client.

Limits (all from live/live_config.yaml): a hard cap on requests, a max output token setting, a timeout, one retry on
a transient error, and a stop on the first authentication or other non-transient error.

The API key is passed in by the caller only so error text can be scrubbed. It is never printed, logged or written,
and request headers are never read or logged.
"""
import json
import re
import time

from .model_interface import render_prompts

TRANSIENT_NAMES = {"APITimeoutError", "APIConnectionError", "TimeoutError", "ConnectionError", "ReadTimeout", "ConnectTimeout"}
KEY_LIKE = re.compile(r"sk-[A-Za-z0-9_\-]{8,}")


class RunStopped(Exception):
    """The run must end now. `reason` says why."""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class AuthStop(RunStopped):
    pass


class CallCapReached(RunStopped):
    pass


def scrub(text, secret=None):
    """Remove the key value, and anything shaped like a key, from text that may be stored or printed."""
    text = str(text)
    if secret:
        text = text.replace(secret, "[redacted]")
    return KEY_LIKE.sub("[redacted]", text)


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


def make_client(api_key, live_cfg):
    """Build the official Anthropic client. Imports the package here, so only a live run needs it."""
    import anthropic
    # max_retries=0: this module does its own single retry, so the request count is exact.
    return anthropic.Anthropic(api_key=api_key, max_retries=0, timeout=live_cfg["timeout_seconds"])


class AnthropicWriter:
    """Callable brief writer. `client` is anything with client.messages.create(...), so tests can pass a stub."""

    def __init__(self, client, live_cfg, secret=None, sleep=time.sleep, clock=time.monotonic):
        self.client, self.cfg, self.secret = client, live_cfg, secret
        self.sleep, self.clock = sleep, clock
        self.calls = []            # one record per request
        self.account_id = None
        self.attempt = 0

    def set_account(self, account_id):
        self.account_id, self.attempt = account_id, 0

    def _request(self, system, user):
        """One request, counted before it is sent. Returns the response or raises."""
        if len(self.calls) >= self.cfg["max_calls"]:
            raise CallCapReached(f"call cap of {self.cfg['max_calls']} requests reached")
        rec = {"account_id": self.account_id, "attempt": self.attempt, "request_no": len(self.calls) + 1,
               "input_tokens": 0, "output_tokens": 0, "latency_s": 0.0, "stop_reason": "", "error": ""}
        self.calls.append(rec)
        start = self.clock()
        try:
            resp = self.client.messages.create(
                model=self.cfg["model"], max_tokens=self.cfg["max_output_tokens"], system=system,
                messages=[{"role": "user", "content": user}], timeout=self.cfg["timeout_seconds"])
        except Exception as exc:                      # noqa: BLE001  any SDK or transport error
            rec["latency_s"] = round(self.clock() - start, 3)
            kind = classify(exc)
            msg = scrub(f"{type(exc).__name__} status={status_of(exc)}: {exc}", self.secret)[:200]
            rec["error"] = f"{kind}: {msg}"
            raise
        rec["latency_s"] = round(self.clock() - start, 3)
        usage = getattr(resp, "usage", None)
        rec["input_tokens"] = int(getattr(usage, "input_tokens", 0) or 0)
        rec["output_tokens"] = int(getattr(usage, "output_tokens", 0) or 0)
        rec["stop_reason"] = str(getattr(resp, "stop_reason", "") or "")
        return resp

    def __call__(self, facts, cfg=None, retry_note=""):
        self.attempt += 1
        system, user = render_prompts(facts, cfg, retry_note)
        resp = None
        for tries in range(self.cfg["transient_retries"] + 1):
            try:
                resp = self._request(system, user)
                break
            except RunStopped:
                raise
            except Exception as exc:                  # noqa: BLE001
                kind = classify(exc)
                if kind == "auth":
                    raise AuthStop(f"authentication or permission error (status {status_of(exc)}); run stopped") from None
                if kind == "fatal":
                    raise RunStopped(f"non-transient error ({type(exc).__name__}, status {status_of(exc)}); run stopped") from None
                if tries < self.cfg["transient_retries"]:
                    self.sleep(self.cfg["transient_wait_seconds"])
        if resp is None:                               # transient errors on every try: this attempt gives no output
            return ""
        text = "".join(getattr(b, "text", "") or "" for b in (getattr(resp, "content", None) or [])
                       if getattr(b, "type", None) == "text")
        try:
            parsed = json.loads(text)
        except ValueError:
            return text                                # not JSON: the schema check reports it
        if not isinstance(parsed, dict):
            return parsed
        parsed["_meta"] = {"writer": "anthropic_messages_api", "is_standin": False, "model": self.cfg["model"],
                           "prompt_version": (cfg or {}).get("review", {}).get("prompt_version")}
        return parsed
