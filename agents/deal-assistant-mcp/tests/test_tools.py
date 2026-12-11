"""Each read tool on the real data: shape, filters, caps, rules printed, bad arguments."""
import csv
import json
from datetime import date

import pytest

from dealassist.config import data_dir
from dealassist.service import quarter_bounds

from helpers import CFG, DS, deals_of, refusal, service


def raw(name):
    return list(csv.DictReader(open(data_dir(CFG) / name)))


def test_find_deals_default_is_open_deals_sorted_by_amount(tmp_path):
    r = service("R01", tmp_path).call("find_deals")
    amounts = [x["amount_eur"] for x in r["rows"]]
    assert amounts == sorted(amounts, reverse=True) and all(x["status"] == "open" for x in r["rows"])
    open_all = [d for d in raw("deals.csv") if d["outcome"] == "open"]
    assert r["total_matching"] == len(open_all) and r["total_amount_eur"] == sum(int(d["amount_eur"]) for d in open_all)


def test_find_deals_truncates_and_says_so(tmp_path):
    r = service("R01", tmp_path).call("find_deals", {"limit": 3})
    assert r["count_returned"] == 3 and r["truncated"] is True and r["total_matching"] > 3


def test_find_deals_not_truncated_when_everything_fits(tmp_path):
    r = service("R01", tmp_path).call("find_deals", {"stage": "Negotiation", "forecast_category": "Commit", "limit": 25})
    assert r["truncated"] is False and r["count_returned"] == r["total_matching"]


def test_find_deals_filters_combine(tmp_path):
    r = service("R01", tmp_path).call("find_deals", {"segment": "Logistics Mid-Market", "stage": "Proposal", "min_amount_eur": 50000,
                                                       "close_date_from": "2026-12-01", "close_date_to": "2027-03-31", "limit": 25})
    for x in r["rows"]:
        assert x["segment"] == "Logistics Mid-Market" and x["stage"] == "Proposal" and x["amount_eur"] >= 50000
        assert "2026-12-01" <= x["close_date"] <= "2027-03-31"
    want = [d for d in raw("deals.csv") if d["outcome"] == "open" and d["segment_id"] == "LOG_MM" and d["current_stage"] == "Proposal"
            and int(d["amount_eur"]) >= 50000 and "2026-12-01" <= d["close_date"] <= "2027-03-31"]
    assert r["total_matching"] == len(want)


def test_closed_stage_implies_status_any(tmp_path):
    r = service("R01", tmp_path).call("find_deals", {"stage": "Closed Won", "limit": 2})
    assert r["total_matching"] == len([d for d in raw("deals.csv") if d["current_stage"] == "Closed Won"])


def test_find_deals_sorts_by_close_date(tmp_path):
    r = service("R01", tmp_path).call("find_deals", {"sort_by": "close_date_asc", "limit": 10})
    dates = [x["close_date"] for x in r["rows"]]
    assert dates == sorted(dates)


@pytest.mark.parametrize("args", [{"stage": "Nope"}, {"forecast_category": "Maybe"}, {"close_date_from": "2026-13-01"}, {"limit": 0}, {"limit": 500},
                                  {"min_amount_eur": -1}, {"account_name_contains": "a"}, {"owner": "Nobody Here"}, {"segment": "Space"},
                                  {"close_date_from": "2027-01-01", "close_date_to": "2026-01-01"}, {"sort_by": "random"}, {"colour": "red"}])
def test_bad_arguments_are_refused_with_a_message(tmp_path, args):
    r = refusal(service("R01", tmp_path), "find_deals", args)
    assert r is not None and r.code == "invalid_argument" and r.message


def test_get_deal_shape_and_history(tmp_path):
    did = deals_of({"R04"}, "open")[0]["deal_id"]
    r = service("R04", tmp_path).call("get_deal", {"deal_id": did.lower()})
    assert r["deal"]["deal_id"] == did and r["stage_history"] and "since_last_week" in r and "pushes" in r
    assert r["since_last_week"]["compared_with_snapshot"] == "2026-11-23"


def test_get_deal_reports_pushes_from_snapshots(tmp_path):
    did = next(d for d in DS.deals if DS.deals[d]["outcome"] == "open" and len(DS.pushes(d, 7)) >= 1)
    r = service("R01", tmp_path).call("get_deal", {"deal_id": did})
    assert r["pushes"]["count"] == len(DS.pushes(did, 7)) and r["pushes"]["latest"][0]["days"] >= 7


def test_get_deal_since_last_week_names_a_changed_amount_or_close(tmp_path):
    r = service("R01", tmp_path).call("pipeline_changes", {"limit": 25})
    assert r["total_matching"] > 0 and r["compared_with_snapshot"] == "2026-11-23"
    some = r["rows"][0]
    g = service("R01", tmp_path).call("get_deal", {"deal_id": some["deal_id"]})
    assert g["since_last_week"]["changes"] == some["changes"]


def test_get_account_by_name_and_ambiguity(tmp_path):
    svc = service("R01", tmp_path)
    one = svc.call("get_account", {"account": "A0087"})
    assert one["account"]["account_id"] == "A0087" and one["customer"]["customer_id"] == "C0001"
    many = svc.call("get_account", {"account": "Freight"})
    assert many["ambiguous"] is True and many["total_matching"] > 5 and len(many["matches"]) == 5


def test_pipeline_summary_matches_a_direct_count(tmp_path):
    r = service("R01", tmp_path).call("pipeline_summary", {"quarter": "2026-Q4", "group_by": "owner"})
    start, end = quarter_bounds("2026-Q4")
    for g in r["rows"]:
        deals = [d for d in raw("deals.csv") if d["owner_ae_id"] == g["group_id"] and start.isoformat() <= d["close_date"] <= end.isoformat()]
        op = [d for d in deals if d["outcome"] == "open"]
        assert g["open_deals"] == len(op) and g["open_amount_eur"] == sum(int(d["amount_eur"]) for d in op)
        assert g["closed_won_eur"] == sum(int(d["amount_eur"]) for d in deals if d["outcome"] == "won")
        quota = float(next(x for x in raw("reps.csv") if x["rep_id"] == g["group_id"])["annual_quota_eur"]) / 4
        assert g["quota_eur"] == round(quota)
        assert sum(v["deals"] for v in g["by_stage"].values()) == g["open_deals"]
        assert sum(v["amount_eur"] for v in g["by_forecast_category"].values()) == g["open_amount_eur"]


def test_weighted_amount_uses_the_category_weights(tmp_path):
    r = service("R01", tmp_path).call("pipeline_summary", {"quarter": "2026-Q4", "group_by": "total"})
    w = CFG["rules"]["category_weights"]
    start, end = quarter_bounds("2026-Q4")
    want = sum(int(d["amount_eur"]) * w.get(d["forecast_category"], 0) for d in raw("deals.csv")
               if d["outcome"] == "open" and start.isoformat() <= d["close_date"] <= end.isoformat())
    assert r["rows"][0]["weighted_amount_eur"] == round(want)


def test_pipeline_summary_default_quarter_is_the_as_of_quarter(tmp_path):
    assert service("R01", tmp_path).call("pipeline_summary")["quarter"] == "2026-Q4"


@pytest.mark.parametrize("quarter", ["2026Q4", "Q4", "2026-Q5", "next quarter", "2026-q4 "])
def test_bad_quarter_is_refused_or_normalised(tmp_path, quarter):
    r = refusal(service("R01", tmp_path), "pipeline_summary", {"quarter": quarter})
    assert r is None or r.code == "invalid_argument"


def test_team_group_uses_the_managers_team(tmp_path):
    r = service("R01", tmp_path).call("pipeline_summary", {"group_by": "team", "quarter": "2026-Q4"})
    assert {g["group_id"] for g in r["rows"]} == {"R02", "R03"} and all(g["quota_eur"] for g in r["rows"])


def test_segment_group_has_no_quota(tmp_path):
    r = service("R01", tmp_path).call("pipeline_summary", {"group_by": "segment"})
    assert all(g["quota_eur"] is None and g["attainment_pct"] is None for g in r["rows"])


def test_attention_rules_are_printed_and_applied(tmp_path):
    svc = service("R01", tmp_path)
    r = svc.call("deals_needing_attention", {"limit": 25})
    assert set(r["rules"]) == {"past_close_date", "pushed_repeatedly", "stalled"}
    for x in r["rows"]:
        assert x["reasons"]
        for reason in x["reasons"]:
            if reason["rule"] == "past_close_date":
                assert x["close_date"] < "2026-11-30"
            if reason["rule"] == "stalled":
                assert x["days_in_stage"] >= 45
    only = svc.call("deals_needing_attention", {"rules": ["past_close_date"], "limit": 25})
    assert only["total_matching"] == len([d for d in raw("deals.csv") if d["outcome"] == "open" and d["close_date"] < "2026-11-30"])


def test_attention_stalled_days_can_be_changed(tmp_path):
    svc = service("R01", tmp_path)
    a = svc.call("deals_needing_attention", {"rules": ["stalled"], "stalled_days": 30})["total_matching"]
    b = svc.call("deals_needing_attention", {"rules": ["stalled"], "stalled_days": 120})["total_matching"]
    assert a > b > 0
    assert refusal(svc, "deals_needing_attention", {"stalled_days": 2}).code == "invalid_argument"


def test_renewals_default_window_and_risk_rules(tmp_path):
    svc = service("R01", tmp_path)
    r = svc.call("renewals_due", {"limit": 25})
    assert r["range"] == {"from": "2026-11-30", "to": "2027-02-28"}
    want = [c for c in raw("customers.csv") if "2026-11-30" <= c["renewal_date"] <= "2027-02-28"]
    assert r["total_matching"] == len(want) and r["total_arr_eur"] == sum(int(float(c["arr_current_eur"])) for c in want)
    assert sum(r["counts_by_risk"].values()) == r["total_matching"] - len([c for c in want if c["status"] == "churned"])
    assert all(x["risk"] == "high" for x in svc.call("renewals_due", {"risk": "high", "limit": 25})["rows"])
    assert "flags" in r["rules"]


def test_churned_customers_are_not_risk_scored(tmp_path):
    r = service("R01", tmp_path).call("renewals_due", {"from_date": "2026-01-01", "to_date": "2026-12-31", "status": "churned", "limit": 5})
    assert r["rows"] and all(x["risk"].startswith("not assessed") for x in r["rows"])


def test_pipeline_changes_count_kinds_and_net_amount(tmp_path):
    r = service("R01", tmp_path).call("pipeline_changes", {"limit": 25})
    assert sum(r["counts_by_kind"].values()) >= r["total_matching"]
    assert r["net_amount_change_eur"] == sum(c.get("delta_eur", 0) for x in r["rows"] for c in x["changes"]) or r["truncated"]
    assert refusal(service("R01", tmp_path), "pipeline_changes", {"since": "2020-01-01"}).code == "invalid_argument"


def test_result_cap_cuts_rows_and_flags_it(tmp_path):
    cfg = json.loads(json.dumps({**CFG, "as_of": CFG["as_of"].isoformat()}))
    cfg["as_of"] = CFG["as_of"]
    cfg["limits"]["max_result_chars"] = 3000
    svc = service("R01", tmp_path, cfg=cfg)
    r = svc.call("find_deals", {"limit": 25})
    assert len(json.dumps(r)) <= 3000 and r["truncated"] is True and "truncation_note" in r
    assert r["total_matching"] > r["count_returned"]


def test_unknown_tool_and_unknown_argument_are_refused(tmp_path):
    svc = service("R01", tmp_path)
    assert refusal(svc, "drop_table").code == "unknown_tool"
    assert refusal(svc, "get_deal", {"deal_id": "D00001", "extra": 1}).code == "invalid_argument"
    assert refusal(svc, "get_deal", {}).code == "invalid_argument"


def test_every_call_is_audited_and_the_chain_verifies(tmp_path):
    svc = service("R04", tmp_path)
    svc.call("find_deals")
    refusal(svc, "find_deals", {"owner": "R05"})
    events = [e["event"] for e in svc.audit.entries()]
    assert events == ["tool_call", "tool_refused"]
    assert svc.audit.verify().ok


def test_a_broken_audit_log_stops_writes_but_not_reads(tmp_path):
    svc = service("R04", tmp_path)
    svc.call("find_deals")
    svc.call("find_deals")
    lines = svc.audit.path.read_text().splitlines()
    lines[0] = lines[0].replace("find_deals", "find_dealz")
    svc.audit.path.write_text("\n".join(lines) + "\n")
    r = svc.call("find_deals")
    assert any("audit log failed" in n for n in r["data_notes"])
    did = deals_of({"R04"}, "open")[0]["deal_id"]
    assert refusal(svc, "propose_deal_update", {"deal_id": did, "reason": "x", "next_step": "y"}).code == "audit_broken"
