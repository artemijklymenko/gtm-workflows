"""A small HubSpot API client with the safety checks built in.

Every script that talks to HubSpot goes through `connect()`. It reads the token
from the HUBSPOT_TOKEN environment variable, asks HubSpot which account the
token belongs to, and refuses to continue unless that is the sandbox account.
The token is never printed, logged or written to a file.
"""

import os
import sys
import time

import requests

API_BASE = "https://api.hubapi.com"
SANDBOX_PORTAL_ID = 000000000          # "developer test account", the only account these scripts may touch
EXIT_NO_TOKEN = 2
EXIT_WRONG_ACCOUNT = 3
EXIT_API_ERROR = 4


class HubSpotError(Exception):
    """A HubSpot call failed. The message holds the status and HubSpot's own error text."""


class Abort(Exception):
    """Stop everything without changing anything. `code` becomes the exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


class HubSpot:
    """Thin wrapper around requests. Writes are refused until the account check has passed."""

    def __init__(self, token):
        self._session = requests.Session()
        self._session.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        self.verified = False
        self.account = {}

    def request(self, method, path, params=None, body=None, ok_statuses=(), attempts=4):
        """Call HubSpot and return the parsed JSON (or None for an empty reply).

        Retries on 429 and 5xx. Raises HubSpotError on any other failure unless the
        status is listed in ok_statuses (then the JSON error body is returned).
        """
        if method != "GET" and not self.verified:
            raise Abort("Refusing to write before the account check has passed", EXIT_WRONG_ACCOUNT)
        for attempt in range(1, attempts + 1):
            reply = self._session.request(method, API_BASE + path, params=params, json=body, timeout=60)
            if reply.status_code in (429, 500, 502, 503, 504) and attempt < attempts:
                time.sleep(min(10, 2 * attempt))
                continue
            break
        data = reply.json() if reply.content else None
        if reply.status_code >= 400 and reply.status_code not in ok_statuses:
            raise HubSpotError(f"{method} {path} -> {reply.status_code}: {str(data)[:800]}")
        return data

    def attempt(self, method, path, body=None, params=None):
        """One call, no retry on 4xx, no raise. Returns (status code, parsed JSON or None).

        Used by the probe and create steps to record exact error texts. Writes still need the account check.
        """
        if method != "GET" and not self.verified:
            raise Abort("Refusing to write before the account check has passed", EXIT_WRONG_ACCOUNT)
        for attempt in range(1, 5):
            reply = self._session.request(method, API_BASE + path, params=params, json=body, timeout=60)
            if reply.status_code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(min(10, 2 * attempt))
                continue
            break
        try:
            data = reply.json() if reply.content else None
        except ValueError:
            data = {"non_json_body": reply.text[:300]}
        return reply.status_code, data

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, body, **kwargs):
        return self.request("POST", path, body=body, **kwargs)

    def patch(self, path, body, **kwargs):
        return self.request("PATCH", path, body=body, **kwargs)


def account_is_sandbox(details):
    """True only for the sandbox portal AND a developer test account type."""
    kind = str(details.get("accountType", "")).upper()
    return details.get("portalId") == SANDBOX_PORTAL_ID and "DEVELOPER" in kind and "TEST" in kind


def connect():
    """Return a verified client, or raise Abort. This is the first call of every script."""
    token = os.environ.get("HUBSPOT_TOKEN", "").strip()
    if not token:
        raise Abort("HUBSPOT_TOKEN is not set", EXIT_NO_TOKEN)
    client = HubSpot(token)
    try:
        details = client.get("/account-info/v3/details")
    except HubSpotError as error:
        raise Abort(f"Account check failed, nothing was changed: {error}", EXIT_WRONG_ACCOUNT)
    print(f"Account check: portalId={details.get('portalId')} accountType={details.get('accountType')} "
          f"dataHostingLocation={details.get('dataHostingLocation')}")
    if not account_is_sandbox(details):
        raise Abort(f"This is not the sandbox account (expected portal {SANDBOX_PORTAL_ID}, developer test). "
                    "Nothing was changed.", EXIT_WRONG_ACCOUNT)
    client.verified = True
    client.account = details
    return client


def run_main(function):
    """Run function(client); turn Abort and HubSpotError into clean exit codes."""
    try:
        function(connect())
    except Abort as stop:
        print(f"STOP: {stop}")
        sys.exit(stop.code)
    except HubSpotError as error:
        print(f"HubSpot error: {error}")
        sys.exit(EXIT_API_ERROR)
