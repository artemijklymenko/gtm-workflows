import pytest

from dqmon import fixes
from dqmon.scan import scan_fields
from helpers import CFG, DAY, RULES, account, contact, deal, state


def run(st):
    return fixes.apply_auto_fixes(st, scan_fields(st, CFG, RULES, DAY), DAY, RULES)


def test_country_industry_city_email_are_fixed_and_logged_with_before_and_after():
    st = state([account(country="deutschland", industry="facilities maintenance", city=" BERLIN")], [contact(email=" MIRA.K@Northfold.Example ", country="Holland")])
    log = run(st)
    got = {(r["record"], r["field"]): (r["before"], r["after"]) for r in log}
    assert got[("A1", "country")] == ("deutschland", "Germany")
    assert got[("A1", "industry")] == ("facilities maintenance", "Facilities Maintenance")
    assert got[("A1", "city")] == (" BERLIN", "Berlin")
    assert got[("K1", "email")] == (" MIRA.K@Northfold.Example ", "mira.k@northfold.example")
    assert got[("K1", "country")] == ("Holland", "Netherlands")
    assert st.accounts["A1"]["country"] == "Germany"


def test_unmapped_value_is_left_alone():
    st = state([account(country="Germny")])
    assert run(st) == []
    assert st.accounts["A1"]["country"] == "Germny"


def test_malformed_email_is_not_touched():
    st = state([account()], [contact(email="MIRA@@X.EXAMPLE")])
    assert run(st) == []
    assert st.contacts["K1"]["email"] == "MIRA@@X.EXAMPLE"


def test_a_second_pass_changes_nothing():
    st = state([account(country="DE")])
    run(st)
    assert run(st) == []


def test_only_the_five_allowed_fields_can_be_written():
    assert {(o, f) for o, f, _ in fixes.ALLOWED.values()} == {("account", "country"), ("account", "industry"), ("account", "city"),
                                                               ("contact", "country"), ("contact", "email")}
    assert not ({f for _, f, _ in fixes.ALLOWED.values()} & fixes.PROTECTED)


def test_names_amounts_owners_and_dates_survive_every_fix():
    a = account(name="NORTHFOLD  MAINTENANCE", country="DE", city="berlin", owner_id="R09", last_activity_date="2020-01-01")
    d = deal(amount_eur="0", close_date="2020-01-01", owner_id="R09")
    st = state([a], [contact(email="X@Y.EXAMPLE")], [d])
    before = {t: {k: dict(v) for k, v in getattr(st, t).items()} for t in ("accounts", "deals")}
    run(st)
    for f in ("name", "owner_id", "last_activity_date", "created_date", "lifecycle", "do_not_contact"):
        assert st.accounts["A1"][f] == before["accounts"]["A1"][f]
    assert st.deals["D1"] == before["deals"]["D1"]


def test_rule_with_auto_fix_off_is_never_applied(monkeypatch):
    rules = {k: dict(v) for k, v in RULES.items()}
    rules["ACC-COUNTRY-VARIANT"]["auto_fix"] = False
    st = state([account(country="DE")])
    assert fixes.apply_auto_fixes(st, scan_fields(st, CFG, rules, DAY), DAY, rules) == []
