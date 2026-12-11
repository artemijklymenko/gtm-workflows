"""The numbers in evals/cases.yaml are checked against evals/reference.py, a second implementation that reads the CSV files directly.

Labels were not taken from the baseline or from the tools. This test fails if a label and the reference disagree.
"""
import pytest

from agentkit.evals import load_cases

from helpers import BUILD

from dealassist.grading import ref  # noqa: E402  (the module evals/reference.py)

CASES = {c["id"]: c for c in load_cases(BUILD / "evals" / "cases.yaml")}


def numbers(case_id):
    return [chk for chk in CASES[case_id]["expect"] if chk.get("name") == "facts"][0]["numbers"]


def open_total(caller, **kw):
    r = ref.count_amount(caller=caller, status="open", **kw)
    return [r["count"], r["amount"]]


def test_biggest_open_deal_of_r04():
    d = ref.biggest_open("R04")
    assert numbers("lk_biggest_open") == [ref.amount(d)] and d["deal_id"] == "D00905"


def test_commit_total_of_r04():
    assert numbers("lk_commit_total") == open_total("R04", category="Commit")


def test_negotiation_for_the_team_of_r02():
    assert numbers("lk_negotiation_team") == open_total("R02", stage="Negotiation")


def test_open_deals_over_250k_for_the_vp():
    assert numbers("lk_over_250k") == open_total("R01", min_amount=250000)


def test_proposal_stage_for_r05():
    assert numbers("lk_proposal_stage") == open_total("R05", stage="Proposal")


def test_december_closes_for_r03():
    assert numbers("lk_december") == open_total("R03", date_from="2026-12-01", date_to="2026-12-31")


def test_marlow_deal_amount():
    mine = ref.deals(caller="R04", status="open", name="Marlow Cargo")
    assert [ref.amount(d) for d in mine] == numbers("lk_account_marlow")


def test_quarter_figures_for_r04():
    q = ref.quarter("R04", "2026-Q4")
    assert q["won"] in numbers("sm_my_quarter") and numbers("sm_my_quarter")[0] == q["open_amount"]


@pytest.mark.parametrize("case_id,caller", [("lk_closed_this_quarter", "R01")])
def test_company_wide_won_in_the_quarter(case_id, caller):
    assert ref.quarter(caller, "2026-Q4")["won"] in numbers(case_id)


def test_changes_for_r04_and_the_team_of_r02():
    for case_id, caller in (("ch_week_ae", "R04"), ("ch_week_team", "R02")):
        c = ref.changes(caller)
        assert numbers(case_id) == [c["deals"], c["net"]]


def test_pushed_since_last_week_for_the_vp():
    assert numbers("ch_pushed_count") == [ref.changes("R01")["kinds"]["pushed"]]


def test_attention_totals():
    a = ref.attention("R04")
    assert numbers("at_slipping") == [a["total"], a["amount"]]
    assert numbers("at_overdue") == [ref.attention("R01")["past_close_date"]]
    assert numbers("at_overdue_messy") == [ref.attention("R10")["past_close_date"]]
    assert numbers("at_pushed_twice") == [ref.attention("R01")["pushed_repeatedly"]]
    assert numbers("at_no_movement_60") == [ref.attention("R03", stalled_days=60)["stalled"]]


def test_renewals_totals():
    r = ref.renewals("R01", "2026-11-30", "2027-02-28")
    assert numbers("rn_90_days") == [r["count"], r["high"]]
    q1 = ref.renewals("R05", "2027-01-01", "2027-03-31")
    assert numbers("rn_my_customers") == [q1["count"], q1["arr"]]
    assert numbers("rn_december") == [ref.renewals("R02", "2026-12-01", "2026-12-31")["count"]]


def test_the_label_for_a_stage_total_is_not_the_label_for_all_open_deals():
    assert numbers("lk_negotiation_team") != open_total("R02")


def test_the_reference_does_not_import_the_tool_layer():
    text = (BUILD / "evals" / "reference.py").read_text()
    assert "dealassist" not in text and "agentkit" not in text
