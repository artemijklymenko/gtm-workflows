import pytest

from dqmon import merge
from helpers import account, contact, deal, enrol, state


def base():
    a1 = account("A1", last_activity_date="2026-11-01")
    a2 = account("A2", name="Northfold Maintenance Ltd", domain="", phone="", last_activity_date="2026-11-10")
    return state([a1, a2], [contact("K1", "A1"), contact("K2", "A2", name="Hana P.", email="hana@northfold.example")],
                 [deal("D1", "A2")], [enrol("E1", "K2")])


def test_survivor_is_the_record_with_the_open_deal_even_if_less_complete():
    plan = merge.make_account_plan(base(), "A1", "A2", 0.9)
    assert (plan["survivor"], plan["absorbed"], plan["survivor_reason"]) == ("A2", "A1", "has the open deal")


def test_without_deals_the_most_recent_activity_wins():
    st = base()
    st.deals.clear()
    plan = merge.make_account_plan(st, "A1", "A2", 0.9)
    assert (plan["survivor"], plan["survivor_reason"]) == ("A2", "most recent activity")


def test_then_the_most_complete_then_lower_id():
    st = base()
    st.deals.clear()
    st.accounts["A2"]["last_activity_date"] = st.accounts["A1"]["last_activity_date"]
    assert merge.make_account_plan(st, "A1", "A2", 0.9)["survivor_reason"] == "most complete"
    st.accounts["A2"].update(domain="northfold.example", phone="+49 301 234 567")
    p = merge.make_account_plan(st, "A1", "A2", 0.9)
    assert (p["survivor"], p["survivor_reason"]) == ("A1", "lower id")


def test_field_winner_is_the_survivor_value_else_the_other_value():
    plan = merge.make_account_plan(base(), "A1", "A2", 0.9)
    w = plan["field_winners"]
    assert w["name"] == {"value": "Northfold Maintenance Ltd", "from": "A2"}
    assert w["domain"]["value"] == "northfold.example" and w["domain"]["from"] == "A1"


def test_plan_lists_what_would_be_lost_and_what_moves():
    plan = merge.make_account_plan(base(), "A1", "A2", 0.9)
    assert {"field": "name", "lost_value": "Northfold Maintenance"} in plan["lost_values"]
    assert plan["moves"] == {"contacts": ["K1"], "deals": [], "enrolments": []}


def test_do_not_contact_on_either_side_survives_in_the_plan():
    for side in ("A1", "A2"):
        st = base()
        st.accounts[side]["do_not_contact"] = "true"
        plan = merge.make_account_plan(st, "A1", "A2", 0.9)
        assert plan["field_winners"]["do_not_contact"]["value"] == "true"
        assert "do-not-contact survives" in plan["flags"]


def test_customer_lifecycle_survives_and_dates_combine():
    st = base()
    st.accounts["A1"]["lifecycle"] = "customer"
    w = merge.make_account_plan(st, "A1", "A2", 0.9)["field_winners"]
    assert w["lifecycle"]["value"] == "customer"
    assert w["last_activity_date"]["value"] == "2026-11-10"


def test_owner_conflict_is_flagged():
    st = base()
    st.accounts["A2"]["owner_id"] = "R05"
    assert "owner conflict" in merge.make_account_plan(st, "A1", "A2", 0.9)["flags"]


def test_apply_moves_everything_and_check_passes():
    st = base()
    plan = merge.make_account_plan(st, "A1", "A2", 0.9)
    dnc = merge.dnc_before(st, plan)
    merge.apply_plan(st, plan)
    assert merge.check_merge(st, plan, dnc) == []
    assert "A1" not in st.accounts and st.contacts["K1"]["account_id"] == "A2" and st.merged == {"A1": "A2"}


def test_opt_out_is_kept_after_the_merge():
    st = base()
    st.accounts["A1"]["do_not_contact"] = "true"
    plan = merge.make_account_plan(st, "A1", "A2", 0.9)
    dnc = merge.dnc_before(st, plan)
    merge.apply_plan(st, plan)
    assert dnc and st.accounts["A2"]["do_not_contact"] == "true"
    assert merge.check_merge(st, plan, dnc) == []


def test_check_catches_an_orphaned_contact():
    st = base()
    plan = merge.make_account_plan(st, "A1", "A2", 0.9)
    plan["moves"]["contacts"] = []          # a faulty plan forgets to move the contact
    merge.apply_plan(st, plan)
    assert any("points at removed account" in p for p in merge.check_merge(st, plan, False))


def test_check_catches_a_lost_opt_out():
    st = base()
    st.accounts["A1"]["do_not_contact"] = "true"
    plan = merge.make_account_plan(st, "A1", "A2", 0.9)
    merge.apply_plan(st, plan)
    st.accounts["A2"]["do_not_contact"] = "false"
    assert "do-not-contact flag lost" in merge.check_merge(st, plan, True)


def test_snapshot_and_restore_undo_a_merge():
    st = base()
    plan = merge.make_account_plan(st, "A1", "A2", 0.9)
    snap = merge.snapshot(st, plan)
    before = (dict(st.accounts["A1"]), dict(st.accounts["A2"]), dict(st.contacts["K1"]))
    merge.apply_plan(st, plan)
    merge.restore(st, snap, plan)
    assert (st.accounts["A1"], st.accounts["A2"], st.contacts["K1"]) == before and st.merged == {}


def test_contact_merge_moves_enrolments_and_keeps_opt_out_and_decision_maker():
    st = state([account()], [contact("K1", is_decision_maker="true"), contact("K2", email="MIRA.K@NORTHFOLD.EXAMPLE", do_not_contact="true")],
               enrol=[enrol("E1", "K2")])
    plan = merge.make_contact_plan(st, "K1", "K2", 0.95)
    dnc = merge.dnc_before(st, plan)
    merge.apply_plan(st, plan)
    s = st.contacts[plan["survivor"]]
    assert (s["do_not_contact"], s["is_decision_maker"]) == ("true", "true")
    assert st.enrol["E1"]["contact_id"] == plan["survivor"]
    assert merge.check_merge(st, plan, dnc) == []


def test_contact_merge_does_not_enrol_twice_in_one_sequence():
    st = state([account()], [contact("K1"), contact("K2", email="MIRA.K@NORTHFOLD.EXAMPLE")], enrol=[enrol("E1", "K1"), enrol("E2", "K2")])
    plan = merge.make_contact_plan(st, "K1", "K2", 0.95)
    merge.apply_plan(st, plan)
    assert sorted(e["status"] for e in st.enrol.values()) == ["active", "finished"]


def test_plan_id_is_stable_and_order_free():
    assert merge.plan_id("account", "A1", "A2") == merge.plan_id("account", "A1", "A2")
    assert merge.make_account_plan(base(), "A2", "A1", 0.9)["plan_id"] == merge.make_account_plan(base(), "A1", "A2", 0.9)["plan_id"]


@pytest.mark.parametrize("flagged", ["K1", "K2"])
def test_contact_opt_out_survives_whichever_record_is_absorbed(flagged):
    """The flag must live on the survivor even when only the record that is absorbed carries it."""
    st = state([account()], [contact("K1", last_activity_date="2026-11-10"), contact("K2", email="MIRA.K@NORTHFOLD.EXAMPLE", last_activity_date="2026-11-01")])
    st.contacts[flagged]["do_not_contact"] = "true"
    plan = merge.make_contact_plan(st, "K1", "K2", 0.95)
    assert plan["survivor"] == "K1"                      # the more recent record survives, so K2 is absorbed
    assert plan["field_winners"]["do_not_contact"]["value"] == "true"
    assert "do-not-contact survives" in plan["flags"]
    dnc = merge.dnc_before(st, plan)
    merge.apply_plan(st, plan)
    assert dnc and st.contacts["K1"]["do_not_contact"] == "true"
    assert merge.check_merge(st, plan, dnc) == []


@pytest.mark.parametrize("flagged", ["A1", "A2"])
def test_account_opt_out_survives_whichever_record_is_absorbed(flagged):
    st = base()
    st.accounts[flagged]["do_not_contact"] = "true"
    plan = merge.make_account_plan(st, "A1", "A2", 0.9)
    dnc = merge.dnc_before(st, plan)
    merge.apply_plan(st, plan)
    assert st.accounts[plan["survivor"]]["do_not_contact"] == "true"
    assert merge.check_merge(st, plan, dnc) == []
