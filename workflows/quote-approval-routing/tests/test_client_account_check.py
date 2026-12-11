"""Offline tests for the account check in hubspot/client.py, with a fake transport. No network.

Every abort path must stop before anything is written, and the missing-variable paths before any request at all.
"""

import re
from pathlib import Path

import pytest

import client
from client import Abort, EXIT_NO_TOKEN, EXIT_WRONG_ACCOUNT

EXPECTED_ID = "424242"                      # a made-up value for the tests only
TOKEN = "test-token-value"


class FakeReply:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.content = b"x"
        self.text = str(body)

    def json(self):
        return self._body


class FakeSession:
    """Stands in for requests.Session. Records every request and answers the account details call."""

    def __init__(self, details):
        self.headers = {}
        self.details = details
        self.requests = []

    def request(self, method, url, params=None, json=None, timeout=None):
        self.requests.append((method, url))
        if method == "GET" and url.endswith("/account-info/v3/details"):
            return FakeReply(200, self.details)
        raise AssertionError(f"unexpected request {method} {url}")


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("HUBSPOT_TOKEN", TOKEN)
    monkeypatch.setenv("HUBSPOT_PORTAL_ID", EXPECTED_ID)
    return monkeypatch


def details(portal=int(EXPECTED_ID), kind="DEVELOPER_TEST"):
    return {"portalId": portal, "accountType": kind, "dataHostingLocation": "eu1"}


def test_both_conditions_hold_gives_a_verified_client(env, capsys):
    session = FakeSession(details())
    api = client.connect(session=session)
    assert api.verified is True
    assert session.requests == [("GET", "https://api.hubapi.com/account-info/v3/details")]
    printed = capsys.readouterr().out
    assert EXPECTED_ID not in printed and TOKEN not in printed


@pytest.mark.parametrize("value", [None, "", "   "])
def test_a_missing_or_empty_portal_id_variable_aborts_before_any_request(env, value):
    if value is None:
        env.delenv("HUBSPOT_PORTAL_ID")
    else:
        env.setenv("HUBSPOT_PORTAL_ID", value)
    session = FakeSession(details())
    with pytest.raises(Abort) as stop:
        client.connect(session=session)
    assert stop.value.code == EXIT_NO_TOKEN
    assert session.requests == []


@pytest.mark.parametrize("value", [None, "", "  "])
def test_a_missing_or_empty_token_aborts_before_any_request(env, value):
    if value is None:
        env.delenv("HUBSPOT_TOKEN")
    else:
        env.setenv("HUBSPOT_TOKEN", value)
    session = FakeSession(details())
    with pytest.raises(Abort) as stop:
        client.connect(session=session)
    assert stop.value.code == EXIT_NO_TOKEN
    assert session.requests == []


@pytest.mark.parametrize("portal", [999, "999", None, 0, ""])
def test_a_different_account_id_aborts_even_for_a_developer_test_account(env, portal):
    session = FakeSession(details(portal=portal))
    with pytest.raises(Abort) as stop:
        client.connect(session=session)
    assert stop.value.code == EXIT_WRONG_ACCOUNT
    assert len(session.requests) == 1                      # only the account read; nothing else was sent


@pytest.mark.parametrize("kind", ["STANDARD", "SANDBOX", "developer_test", "DEVELOPER_TEST_2", "DEVELOPER", "TEST", "", None])
def test_a_matching_id_with_another_account_type_aborts(env, kind):
    session = FakeSession(details(kind=kind))
    with pytest.raises(Abort) as stop:
        client.connect(session=session)
    assert stop.value.code == EXIT_WRONG_ACCOUNT
    assert len(session.requests) == 1


def test_no_setting_changes_the_account_type_rule(env):
    for name in ("HUBSPOT_ACCOUNT_TYPE", "REQUIRED_ACCOUNT_TYPE", "HUBSPOT_ALLOW_ANY_ACCOUNT"):
        env.setenv(name, "STANDARD")
    with pytest.raises(Abort):
        client.connect(session=FakeSession(details(kind="STANDARD")))
    source = Path(client.__file__).read_text(encoding="utf-8")
    assert sorted(set(re.findall(r'environ\.get\("([A-Z_]+)"', source))) == ["HUBSPOT_PORTAL_ID", "HUBSPOT_TOKEN"]


def test_the_helper_needs_both_conditions_and_never_matches_an_empty_expected_id():
    assert client.account_is_sandbox(details(), EXPECTED_ID) is True
    assert client.account_is_sandbox(details(kind="STANDARD"), EXPECTED_ID) is False
    assert client.account_is_sandbox(details(portal=1), EXPECTED_ID) is False
    assert client.account_is_sandbox(details(portal=""), "") is False
    assert client.account_is_sandbox(details(), None) is False


def test_a_failed_account_read_aborts_and_writes_stay_refused(env):
    class Failing(FakeSession):
        def request(self, method, url, params=None, json=None, timeout=None):
            self.requests.append((method, url))
            return FakeReply(401, {"message": "bad token"})

    session = Failing(details())
    with pytest.raises(Abort) as stop:
        client.connect(session=session)
    assert stop.value.code == EXIT_WRONG_ACCOUNT
    api = client.HubSpot(TOKEN, session=FakeSession(details()))
    with pytest.raises(Abort):
        api.post("/crm/v3/properties/quotes", {"name": "nb_x"})


def test_the_files_do_not_hold_an_account_id():
    source = Path(client.__file__).read_text(encoding="utf-8")
    assert not re.search(r"\b14[89]\d{6}\b", source)
