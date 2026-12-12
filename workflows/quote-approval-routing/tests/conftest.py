"""Shared pytest setup: load the real policy file once for all tests."""

import pytest

from routing import load_policy


@pytest.fixture(scope="session")
def policy():
    return load_policy()
