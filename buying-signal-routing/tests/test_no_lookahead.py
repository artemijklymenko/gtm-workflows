"""Changing anything dated after a cut-off must not move a decision made before it."""
from datetime import date

import pytest

from routing import lookahead, suppress
from routing.context import Context

CUTS = [date(2026, 3, 15), date(2026, 6, 30), date(2026, 9, 15)]


@pytest.mark.parametrize("cut", CUTS)
def test_nothing_before_the_cut_moves(cfg, full_run, cut):
    bad, compared = lookahead.check(full_run["ctx"], full_run["raw"], cfg, cut)
    assert compared > 500
    assert bad == []


@pytest.mark.parametrize("cut", CUTS)
def test_the_mutation_really_changes_the_future(full_run, cut):
    assert lookahead.mutated_future_differs(full_run["ctx"], full_run["raw"], cut) > 100


def test_the_check_has_teeth_when_a_customer_flag_leaks(cfg, full_run, monkeypatch):
    """A suppression rule that uses end-of-data deal outcomes must fail the same test."""
    def leaky_is_customer(ctx, acct, day):
        return any(d["outcome"] == "won" for d in ctx.deals_by_account.get(acct, []))
    monkeypatch.setattr(suppress, "is_customer", leaky_is_customer)
    bad, _ = lookahead.check(full_run["ctx"], full_run["raw"], cfg, CUTS[0])
    assert len(bad) > 0


def test_the_check_has_teeth_when_future_accounts_can_be_matched(cfg, full_run, monkeypatch):
    monkeypatch.setattr(Context, "known", lambda self, acct, day: True)
    bad, _ = lookahead.check(full_run["ctx"], full_run["raw"], cfg, CUTS[0])
    assert len(bad) > 0


def test_the_check_has_teeth_when_the_do_not_contact_date_is_ignored(cfg, full_run, monkeypatch):
    monkeypatch.setattr(suppress, "is_dnc", lambda ctx, acct, day: acct in ctx.dnc)
    bad, _ = lookahead.check(full_run["ctx"], full_run["raw"], cfg, CUTS[0])
    assert len(bad) > 0
