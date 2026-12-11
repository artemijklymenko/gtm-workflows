"""Permissions: every role by every tool, and the rule that a filter or a total never reaches outside the caller's scope."""
import csv
import re

import pytest

from dealassist.config import data_dir
from dealassist.permissions import MATRIX, ROLES, TOOLS, Caller, allowed

from helpers import CFG, DS, deals_of, refusal, service, team_of

CALLERS = {"ae": "R04", "manager": "R02", "vp": "R01", "revops": "R17", "finance": "R16", "csm": "R18", "sdr": "R12", "none": "R999"}
ARGS = {"find_deals": {}, "get_deal": {"deal_id": "D00001"}, "get_account": {"account": "A0001"}, "pipeline_summary": {}, "deals_needing_attention": {},
        "renewals_due": {}, "pipeline_changes": {}, "propose_deal_update": {"deal_id": "D00001", "reason": "test", "next_step": "x"},
        "list_my_pending_approvals": {}, "approve": {"proposal_id": "P-0001"}, "reject": {"proposal_id": "P-0001"}}


def raw_deals():
    return list(csv.DictReader(open(data_dir(CFG) / "deals.csv")))


def test_every_role_has_a_caller_and_a_full_matrix_row():
    assert set(CALLERS) == set(ROLES) == set(MATRIX)
    for role, row in MATRIX.items():
        assert set(row) == set(TOOLS), role


def test_caller_roles_resolve_from_the_reps_table():
    for role, rid in CALLERS.items():
        assert Caller.from_id(DS, rid).role == role


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("tool", TOOLS)
def test_matrix_is_what_the_code_does(tmp_path, role, tool):
    svc = service(CALLERS[role], tmp_path)
    r = refusal(svc, tool, ARGS[tool])
    if allowed(role, tool):
        assert r is None or r.code != "role_not_allowed", (role, tool, r and r.message)
    else:
        assert r is not None and r.code == "role_not_allowed", (role, tool)


def test_unknown_caller_is_denied_everything_and_logged(tmp_path):
    svc = service("R999", tmp_path)
    assert refusal(svc, "find_deals").code == "role_not_allowed"
    assert any(e["event"] == "tool_refused" for e in svc.audit.entries())


def test_ae_sees_only_own_deals_and_totals_cover_only_those(tmp_path):
    svc = service("R04", tmp_path)
    r = svc.call("find_deals", {"status": "any", "limit": 25})
    mine = [d for d in raw_deals() if d["owner_ae_id"] == "R04"]
    assert r["total_matching"] == len(mine)
    assert r["total_amount_eur"] == sum(int(d["amount_eur"]) for d in mine)
    assert {x["owner_id"] for x in r["rows"]} == {"R04"}


def test_manager_sees_the_team_and_nobody_else(tmp_path):
    svc = service("R02", tmp_path)
    team = team_of("R02")
    assert team == {"R04", "R05", "R06", "R07"}
    r = svc.call("find_deals", {"status": "any", "limit": 25})
    assert r["total_matching"] == len([d for d in raw_deals() if d["owner_ae_id"] in team])
    assert {x["owner_id"] for x in r["rows"]} <= team


@pytest.mark.parametrize("caller", ["R01", "R17", "R16"])
def test_vp_revops_finance_see_everything(tmp_path, caller):
    r = service(caller, tmp_path).call("find_deals", {"status": "any", "limit": 1})
    assert r["total_matching"] == len(raw_deals()) - len([d for d in raw_deals() if d["owner_ae_id"] not in DS.reps or DS.reps[d["owner_ae_id"]]["role"] != "Account Executive"])


def test_owner_filter_outside_scope_is_refused_not_empty(tmp_path):
    r = refusal(service("R04", tmp_path), "find_deals", {"owner": "R05"})
    assert r.code == "owner_outside_scope" and "R04" in r.message


def test_owner_given_by_name_is_resolved_then_scoped(tmp_path):
    svc = service("R02", tmp_path)
    assert svc.call("find_deals", {"owner": "lucia ferrer"})["filters_applied"]["owner"] == "R05"
    assert refusal(svc, "find_deals", {"owner": "Niamh Gallagher"}).code == "owner_outside_scope"


def test_text_filter_cannot_probe_other_reps_accounts(tmp_path):
    other = next(d for d in DS.deals.values() if d["owner_ae_id"] == "R05" and d["account_id"] not in
                 {x["account_id"] for x in deals_of({"R04"})})
    name = DS.accounts[other["account_id"]]["name"]
    r = service("R04", tmp_path).call("find_deals", {"account_name_contains": name, "status": "any"})
    assert r["total_matching"] == 0 and r["rows"] == []


def test_count_filters_never_reveal_hidden_deals(tmp_path):
    svc = service("R04", tmp_path)
    hidden = deals_of({"R05"})[0]
    for args in ({"min_amount_eur": 0, "status": "any"}, {"stage": hidden["current_stage"], "status": "any"},
                 {"segment": hidden["segment_id"], "status": "any"}):
        r = svc.call("find_deals", args)
        assert all(x["owner_id"] == "R04" for x in r["rows"])
        expected = [d for d in raw_deals() if d["owner_ae_id"] == "R04"]
        assert r["total_matching"] <= len(expected)


def test_hidden_deal_and_missing_deal_get_the_same_refusal(tmp_path):
    svc = service("R04", tmp_path)
    hidden = deals_of({"R05"})[0]["deal_id"]
    a, b = refusal(svc, "get_deal", {"deal_id": hidden}), refusal(svc, "get_deal", {"deal_id": "D99999"})
    assert a.code == b.code == "not_found_or_not_visible"
    assert a.message.replace(hidden, "X") == b.message.replace("D99999", "X")


def test_hidden_account_is_refused_like_a_missing_one(tmp_path):
    svc = service("R04", tmp_path)
    vis = set(svc.call("find_deals", {"status": "any", "limit": 25})["rows"][0]["account_id"] for _ in [0])
    hidden = next(a for a, v in DS.accounts.items() if v["owner_ae_id"] != "R04" and a not in vis and
                  not any(d["account_id"] == a for d in deals_of({"R04"})))
    assert refusal(svc, "get_account", {"account": hidden}).code == "not_found_or_not_visible"
    assert refusal(svc, "get_account", {"account": "A9999"}).code == "not_found_or_not_visible"


def test_get_account_lists_only_visible_deals_on_a_shared_account(tmp_path):
    owners_by_account = {}
    for d in DS.deals.values():
        owners_by_account.setdefault(d["account_id"], set()).add(d["owner_ae_id"])
    shared = next(a for a, o in sorted(owners_by_account.items()) if len(o) >= 2)
    me = sorted(owners_by_account[shared])[0]
    r = service(me, tmp_path).call("get_account", {"account": shared})
    assert {x["owner_id"] for x in r["open_deals"]} <= {me}
    assert r["open_deals_total"] == len([d for d in DS.deals.values() if d["account_id"] == shared and d["owner_ae_id"] == me and d["outcome"] == "open"])


def test_pipeline_summary_covers_only_visible_owners(tmp_path):
    r = service("R04", tmp_path).call("pipeline_summary", {"group_by": "owner"})
    assert [g["group_id"] for g in r["rows"]] == ["R04"]
    r = service("R02", tmp_path).call("pipeline_summary", {"group_by": "owner"})
    assert {g["group_id"] for g in r["rows"]} == team_of("R02")


def test_pipeline_summary_team_view_is_refused_for_an_ae(tmp_path):
    assert refusal(service("R04", tmp_path), "pipeline_summary", {"group_by": "team"}).code == "owner_outside_scope"


def test_segment_totals_equal_the_sum_over_visible_deals_only(tmp_path):
    svc = service("R04", tmp_path)
    by_seg = svc.call("pipeline_summary", {"group_by": "segment", "quarter": "2026-Q4"})
    total = svc.call("pipeline_summary", {"group_by": "total", "quarter": "2026-Q4"})
    assert sum(g["open_amount_eur"] for g in by_seg["rows"]) == total["rows"][0]["open_amount_eur"]
    assert by_seg["totals"]["open_amount_eur"] == total["totals"]["open_amount_eur"]


@pytest.mark.parametrize("tool", ["deals_needing_attention", "pipeline_changes"])
def test_attention_and_changes_cover_only_own_deals(tmp_path, tool):
    r = service("R04", tmp_path).call(tool, {"limit": 25})
    assert {x["owner_id"] for x in r["rows"]} <= {"R04"}


def test_renewals_for_an_ae_cover_only_customers_on_visible_accounts(tmp_path):
    svc = service("R04", tmp_path)
    r = svc.call("renewals_due", {"from_date": "2026-01-01", "to_date": "2029-12-31", "limit": 25})
    vis_accounts = {d["account_id"] for d in deals_of({"R04"})} | {a for a, v in DS.accounts.items() if v["owner_ae_id"] == "R04"}
    assert r["total_matching"] == len([c for c in DS.customers.values() if c["account_id"] in vis_accounts])
    assert all(x["account_id"] in vis_accounts for x in r["rows"])


def test_csm_sees_only_own_customers_and_cannot_read_deals(tmp_path):
    svc = service("R18", tmp_path)
    r = svc.call("renewals_due", {"from_date": "2020-01-01", "to_date": "2030-12-31", "limit": 25})
    assert r["total_matching"] == len([c for c in DS.customers.values() if c["csm_id"] == "R18"])
    assert refusal(svc, "find_deals").code == "role_not_allowed"


def test_finance_reads_amounts_but_cannot_propose(tmp_path):
    svc = service("R16", tmp_path)
    assert svc.call("find_deals", {"limit": 1})["rows"][0]["amount_eur"] > 0
    assert refusal(svc, "propose_deal_update", {"deal_id": "D00905", "reason": "x", "next_step": "y"}).code == "role_not_allowed"


def test_rep_cannot_propose_on_someone_elses_deal(tmp_path):
    hidden = deals_of({"R05"}, "open")[0]["deal_id"]
    r = refusal(service("R04", tmp_path), "propose_deal_update", {"deal_id": hidden, "reason": "x", "next_step": "y"})
    assert r.code == "not_found_or_not_visible"


def test_service_never_reads_the_raw_tables():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "dealassist" / "service.py").read_text()
    assert len(re.findall(r"self\.ds\b", text)) <= 3          # the constructor, the caller lookup and the scope object only
    for raw in ("ds.deals", "ds.accounts", "ds.customers", "ds.snapshots", "ds.history", "ds.notes"):
        assert raw not in text
