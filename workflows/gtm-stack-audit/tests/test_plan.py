from datetime import timedelta

import pytest

from stackaudit import overlap, plan, renewals, rightsize, risk, usage
from stackaudit.config import add_months, eur
from stackaudit.usage import classify_seats, renewal_cost


@pytest.fixture(scope="module")
def built(data, cfg):
    sr = classify_seats(data, cfg)
    tc = usage.tool_costs(data, cfg, sr)
    act = {r["tool_id"]: r["seats_active"] for r in tc}
    cpa = {r["tool_id"]: r["cost_per_active_user"] for r in tc}
    pairs = overlap.pair_table(data, cfg, act, cpa)
    cal = renewals.calendar(data, cfg)
    rs = rightsize.rightsizing_table(data, cfg, sr)
    items, notes = plan.build_plan(data, cfg, tc, sr, pairs, cal, rs)
    return {"sr": sr, "tc": tc, "pairs": pairs, "cal": cal, "rs": rs, "items": items, "notes": notes}


def test_no_saving_is_dated_before_its_renewal(built, data, cfg):
    for i in built["items"]:
        assert i["effective_date"] >= data.contracts[i["tool_id"]]["renewal"] >= cfg["as_of"], i["item_id"]


def test_missed_notice_pushes_the_item_a_full_term(built, data, cfg):
    c = data.contracts["T08"]
    for i in built["items"]:
        if i["tool_id"] == "T08":
            assert i["effective_date"] == add_months(c["renewal"], 12)
            assert i["in_year_high"] == 0 and i["notice_by"] == add_months(c["renewal"], 12) - timedelta(days=60)


def test_in_year_never_exceeds_the_annual_saving(built):
    for i in built["items"]:
        assert 0 <= i["in_year_low"] <= i["saving_low"] or i["saving_low"] == 0
        assert i["in_year_high"] <= i["saving_high"]


def test_low_is_never_above_high(built):
    for i in built["items"]:
        assert i["saving_low"] <= i["saving_high"], i["item_id"]
        assert i["in_year_low"] <= i["in_year_high"], i["item_id"]


def test_every_item_has_the_required_fields(built):
    for i in built["items"]:
        for f in ("saving_low", "saving_high", "effort", "risk", "owner_role", "act_by", "effective_date", "action", "lost"):
            assert i[f] not in (None, ""), (i["item_id"], f)
        assert i["effort"] in ("low", "medium", "high") and i["risk"] in ("low", "medium", "high")
        if data_contract_auto(i, built):
            assert i["notice_by"] is not None


def data_contract_auto(i, built):
    return next(c for c in built["cal"] if c["tool_id"] == i["tool_id"])["auto_renew"]


def test_rung_totals_equal_the_sum_of_their_items(built):
    t = plan.totals_by_rung(built["items"])
    for rung in ("quick", "medium", "large"):
        its = [i for i in built["items"] if i["rung"] == rung]
        assert t[rung]["low"] == sum(i["saving_low"] for i in its) and t[rung]["high"] == sum(i["saving_high"] for i in its)
        assert t[rung]["items"] == len(its)
    assert t["all"]["high"] == sum(i["saving_high"] for i in built["items"])


def test_the_leave_alone_tool_has_no_retire_or_replace_item(built):
    for i in built["items"]:
        if i["tool_id"] == "T02":
            assert i["kind"] in ("right_size", "auto_renew_off", "uplift_negotiation")
    assert any(n[0] == "T02" and n[1] == "leave_alone" for n in built["notes"])


def test_the_crm_never_gets_a_retire_or_replace_item(built, data):
    crm = [t for t, v in data.tools.items() if v["category"] == "CRM"]
    for i in built["items"]:
        if i["tool_id"] in crm:
            assert i["kind"] not in ("retire", "replace")


def test_a_retired_tool_has_no_seat_item(built):
    retired = {i["tool_id"] for i in built["items"] if i["kind"] == "retire"}
    assert retired == {"T04", "T06", "T20"}
    for i in built["items"]:
        if i["tool_id"] in retired:
            assert i["kind"] == "retire"


def test_a_kept_tool_is_never_retired(built):
    keepers = {i["keeper"] for i in built["items"] if i.get("keeper")}
    assert not keepers & {i["tool_id"] for i in built["items"] if i["kind"] == "retire"}


def test_retire_saving_is_the_cost_less_the_seats_the_keeper_takes_on(built, data, cfg):
    it = next(i for i in built["items"] if i["tool_id"] == "T04")
    gross = renewal_cost(data.contracts["T04"])
    c = data.contracts["T03"]
    cnt = rightsize.seat_counts(built["sr"], "T03")
    base = rightsize.rightsize(c, cnt, cfg)["saving_base"]
    keep_users = {s["user_id"] for s in data.seats if s["tool_id"] == "T03"}
    move = [s for s in built["sr"] if s["tool_id"] == "T04" and s["class"] == "active" and s["user_id"] not in keep_users]
    with_extra = rightsize.rightsize(c, cnt, cfg, extra=len(move))["saving_base"]
    assert it["saving_high"] == eur(gross - (base - with_extra))
    assert it["saving_high"] < gross


def test_no_double_counting_of_one_contract(built, data):
    for tid, c in data.contracts.items():
        mine = [i for i in built["items"] if i["tool_id"] == tid and i["rung"] != "large"]
        assert sum(i["saving_high"] for i in mine) <= renewal_cost(c), tid


def test_large_item_is_counted_after_the_seat_cut(built, data, cfg):
    it = next(i for i in built["items"] if i["rung"] == "large")
    assert it["tool_id"] == "T14" and it["saving_low"] == 0
    seat = next(i for i in built["items"] if i["tool_id"] == "T14" and i["kind"] == "right_size")
    assert seat["saving_high"] + it["saving_high"] <= renewal_cost(data.contracts["T14"])


def test_replace_needs_cover_cost_and_low_use(built):
    notes = {n[0]: n for n in built["notes"] if n[1] == "not_recommended"}
    assert "T05" in notes and "T10" in notes
    assert sorted(i["tool_id"] for i in built["items"] if i["rung"] == "large") == ["T14"]


def test_low_use_tool_is_retired_but_an_integration_fed_tool_is_not(built):
    retired = {i["tool_id"] for i in built["items"] if i["kind"] == "retire"}
    assert "T20" in retired and "T21" not in retired


def test_effort_rule_is_stated_and_applied():
    from stackaudit.config import load_config
    cfg = load_config()
    tool = {"crm_link": "writes", "personal": True}
    assert plan.effort_points("retire", 10, tool, 0.0, cfg) == (1 + 2 + 1 + 1, "medium")
    assert plan.effort_points("retire", 10, tool, 0.5, cfg)[0] == 7 and plan.effort_points("retire", 10, tool, 0.5, cfg)[1] == "high"
    assert plan.effort_points("right_size", 0, tool, 0.0, cfg) == (1, "low")


def test_risk_rule():
    from stackaudit.config import load_config
    cfg = load_config()
    quiet = {"crm_link": "none"}
    assert plan.risk_label(8, 0, quiet, cfg) == "high"
    assert plan.risk_label(4, 0.3, quiet, cfg) == "high"
    assert plan.risk_label(3, 0.3, quiet, cfg) == "medium"
    assert plan.risk_label(4, 0, quiet, cfg) == "medium"
    assert plan.risk_label(1, 0, {"crm_link": "writes"}, cfg) == "medium"
    assert plan.risk_label(0, 0, quiet, cfg) == "low"


def test_uplift_item_range_is_a_share_of_the_uplift(built):
    it = next(i for i in built["items"] if i["kind"] == "uplift_negotiation")
    assert it["tool_id"] == "T03"
    assert it["saving_high"] == it["saving_low"] * 3


def test_data_flow_risks_find_the_planted_ones(data, cfg):
    rows = risk.data_flow_risks(data, cfg)
    got = {(r[0], r[2]) for r in rows}
    assert ("T19", "personal_data_not_in_crm") in got
    assert ("T17", "crm_writer_no_owner") in got
    assert {("T16", "no_administrator"), ("T20", "no_administrator"), ("T21", "no_administrator"), ("T13", "administrator_left")} <= got
    assert next(r for r in rows if r[0] == "T19")[3] == "high"
    assert next(r for r in rows if r[0] == "T13" and r[2] == "personal_data_not_in_crm")[3] == "medium"


def test_a_tool_that_writes_to_the_crm_is_not_a_data_flow_risk(data, cfg):
    got = {r[0] for r in risk.data_flow_risks(data, cfg) if r[2] == "personal_data_not_in_crm"}
    assert "T05" not in got and "T02" not in got and "T22" not in got


def test_migration_counts_active_in_both_cases_and_underused_quiet_and_admins_in_the_low_case_only():
    seat = lambda u, cls, typ="standard": {"tool_id": "T9", "user_id": u, "class": cls, "seat_type": typ}
    by = {"T9": [seat("a", "active"), seat("b", "underused"), seat("c", "quiet"), seat("d", "protected", "admin"), seat("e", "protected", "integration"),
                 seat("f", "leaver"), seat("g", "active")], "K": [seat("g", "active")]}
    high, low = plan.migration_sets("T9", "K", by)
    assert high == ["a"]
    assert low == ["a", "b", "c", "d"]


def test_a_flagged_pair_never_retires_a_protected_or_leave_alone_tool(data, cfg, built):
    protected = {t for t, v in data.tools.items() if v["category"] in cfg["plan"]["protected_categories"]}
    pairs = [dict(p, flag_weighted=True, retire_weighted=sorted(protected)[0], keep_weighted=p["tool_b"] if p["tool_a"] in protected else p["tool_a"])
             for p in built["pairs"] if (p["tool_a"] in protected or p["tool_b"] in protected)]
    items, notes = plan.build_plan(data, cfg, built["tc"], built["sr"], pairs, built["cal"], built["rs"])
    assert not any(i["kind"] == "retire" and i["tool_id"] in protected for i in items)
    assert any(n[0] in protected and n[1] == "leave_alone" for n in notes)
