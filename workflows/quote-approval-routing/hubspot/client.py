"""A small HubSpot API client with the safety checks built in.

Every script that talks to HubSpot goes through `connect()`. It reads the token
from HUBSPOT_TOKEN and the expected account ID from HUBSPOT_PORTAL_ID (both are
repository secrets in the workflow). If either is missing or empty it stops before
any request. It then asks HubSpot which account the token belongs to and refuses
to continue unless BOTH hold: the account ID equals HUBSPOT_PORTAL_ID, and the
account reports accountType DEVELOPER_TEST. The second condition is fixed in this
file and does not depend on any setting. The token and the account ID are never
printed, logged or written to a file.
"""

import os
import sys
import time

import requests

API_BASE = "https://api.hubapi.com"
REQUIRED_ACCOUNT_TYPE = "DEVELOPER_TEST"     # fixed on purpose: no setting, argument or variable changes it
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

    def __init__(self, token, session=None):
        self._session = session if session is not None else requests.Session()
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


def account_is_sandbox(details, expected_portal_id):
    """True only when the account ID equals the expected one AND the account type is exactly DEVELOPER_TEST.

    Both conditions are always evaluated; neither can stand in for the other. An empty expected ID never matches.
    """
    expected = str(expected_portal_id or "").strip()
    id_matches = bool(expected) and str(details.get("portalId", "")).strip() == expected
    type_matches = details.get("accountType") == REQUIRED_ACCOUNT_TYPE
    return id_matches and type_matches


def connect(session=None):
    """Return a verified client, or raise Abort. This is the first call of every script.

    `session` is for tests only: an object with the requests.Session interface (a fake transport).
    """
    token = os.environ.get("HUBSPOT_TOKEN", "").strip()
    if not token:
        raise Abort("HUBSPOT_TOKEN is not set", EXIT_NO_TOKEN)
    expected_id = os.environ.get("HUBSPOT_PORTAL_ID", "").strip()
    if not expected_id:
        raise Abort("HUBSPOT_PORTAL_ID is not set or is empty. Nothing was contacted.", EXIT_NO_TOKEN)
    client = HubSpot(token, session=session)
    try:
        details = client.get("/account-info/v3/details")
    except HubSpotError as error:
        raise Abort(f"Account check failed, nothing was changed: {error}", EXIT_WRONG_ACCOUNT)
    print(f"Account check: accountType={details.get('accountType')} dataHostingLocation={details.get('dataHostingLocation')}")
    if str(details.get("portalId", "")).strip() != expected_id:
        raise Abort("The account ID does not match HUBSPOT_PORTAL_ID. Nothing was changed.", EXIT_WRONG_ACCOUNT)
    if details.get("accountType") != REQUIRED_ACCOUNT_TYPE:
        raise Abort(f"The account type is not {REQUIRED_ACCOUNT_TYPE}. Nothing was changed.", EXIT_WRONG_ACCOUNT)
    if not account_is_sandbox(details, expected_id):          # unreachable unless the two checks above are edited
        raise Abort("The account check failed. Nothing was changed.", EXIT_WRONG_ACCOUNT)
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
