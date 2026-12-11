from datetime import date, timedelta

import pytest

from dqmon import digest, score
from dqmon.ledger import Ledger
from dqmon.scan import fid
from helpers import CFG, DAY, RULES, account, contact, deal, state


def fnd(rule, rec, owner="R04", sev=None, obj="deal"):
    return {"finding_id": fid(rule, rec), "rule_id": rule, "object": obj, "record": rec, "score_object": obj, "score_record": rec,
            "severity": sev or RULES[rule]["severity"], "owner": owner, "detail": "detail"}


def ledger(findings, day=DAY):
    L = Ledger()
    L.update(day, findings, [], {})
    return L


def test_digest_orders_by_severity_then_downstream_reach_then_age():
    fs = [fnd("DEAL-NO-NEXT-STEP", "D1"), fnd("DEAL-OWNER-INACTIVE", "D2"), fnd("DEAL-NO-CLOSE-DATE", "D3"), fnd("DEAL-STALE", "D4")]
    out, _ = digest.build(DAY, ledger(fs), RULES, state(deals=[deal(f"D{i}") for i in range(1, 5)]), CFG)
    order = [r["rule_id"] for r in out["R04"]["shown"]]
    assert order[0] == "DEAL-OWNER-INACTIVE"                 # critical first
    assert order.index("DEAL-NO-CLOSE-DATE") < order.index("DEAL-STALE")   # high before medium


def test_older_finding_ranks_first_within_the_same_rule():
    L = Ledger()
    L.update(DAY - timedelta(days=5), [fnd("DEAL-STALE", "D1")], [], {})
    L.update(DAY, [fnd("DEAL-STALE", "D1"), fnd("DEAL-STALE", "D2")], [], {})
    out, _ = digest.build(DAY, L, RULES, state(deals=[deal("D1"), deal("D2")]), CFG)
    assert [r["record"] for r in out["R04"]["shown"]] == ["D1", "D2"]


def test_cap_counts_lines_and_reports_what_is_hidden():
    rules = ["DEAL-NO-AMOUNT", "DEAL-STALE", "DEAL-NO-NEXT-STEP"]
    fs = [fnd(rules[i % 3], f"D{i}", owner="R04") for i in range(7)]
    cfg = {**CFG, "digest": {"cap": 3, "group_min": 99}}
    out, shown = digest.build(DAY, ledger(fs), RULES, state(), cfg)
    e = out["R04"]
    assert len(e["shown"]) == 3 and e["hidden"] == 4 and e["total"] == 7 and len(shown) == 3


def test_bulk_findings_of_one_rule_share_one_line_and_all_count_as_shown():
    fs = [fnd("ACC-OWNER-INACTIVE", f"A{i}", owner="R02", obj="account") for i in range(20)] + [fnd("DEAL-NO-AMOUNT", "D1", owner="R02")]
    cfg = {**CFG, "digest": {"cap": 2, "group_min": 8}}
    out, shown = digest.build(DAY, ledger(fs), RULES, state(), cfg)
    e = out["R02"]
    assert len(e["lines"]) == 2 and e["hidden"] == 0 and len(shown) == 21
    text = digest.render(DAY, "R02", "Rep R02", e, RULES, state([account(f"A{i}") for i in range(20)], deals=[deal("D1")]), 8)
    assert "20 records" in text and RULES["ACC-OWNER-INACTIVE"]["fix"] in text


def test_digest_names_the_fix_and_the_downstream_build():
    out, _ = digest.build(DAY, ledger([fnd("DEAL-CLOSE-DATE-PAST", "D1")]), RULES, state(deals=[deal("D1")]), CFG)
    text = digest.render(DAY, "R04", "Rep R04", out["R04"], RULES, state(deals=[deal("D1")]), 8)
    assert RULES["DEAL-CLOSE-DATE-PAST"]["fix"] in text and "forecast-and-pipeline" in text


def test_every_owner_gets_only_their_own_findings():
    out, _ = digest.build(DAY, ledger([fnd("DEAL-STALE", "D1", "R04"), fnd("DEAL-STALE", "D2", "R05")]), RULES, state(), CFG)
    assert sorted(out) == ["R04", "R05"] and out["R04"]["shown"][0]["record"] == "D1"


def test_score_is_the_share_of_clean_records_weighted_by_object():
    st = state([account("A1"), account("A2")], [contact("K1", "A1"), contact("K2", "A1", email="k2@x.example"), contact("K3", "A2", email="k3@x.example"), contact("K4", "A2", email="k4@x.example")],
               [deal("D1"), deal("D2"), deal("D3"), deal("D4")])
    cur = [fnd("ACC-PHONE-FORMAT", "A1", obj="account"), fnd("DEAL-STALE", "D1"), fnd("DEAL-STALE", "D2")]
    s = score.compute(st, cur, RULES, CFG)
    assert (s["accounts"]["score"], s["contacts"]["score"], s["deals"]["score"]) == (50.0, 100.0, 50.0)
    assert s["overall"] == pytest.approx(0.3 * 50 + 0.2 * 100 + 0.5 * 50)


def test_two_findings_on_one_record_count_the_record_once():
    st = state(deals=[deal("D1"), deal("D2")])
    s = score.compute(st, [fnd("DEAL-STALE", "D1"), fnd("DEAL-NO-AMOUNT", "D1")], RULES, CFG)
    assert s["deals"]["dirty"] == 1


def test_possible_duplicates_do_not_lower_the_score():
    st = state([account("A1"), account("A2")])
    f = fnd("ACC-DUP-POSSIBLE", "A1|A2", obj="account")
    f["score_object"], f["score_record"] = "accounts_pair", "A1|A2"
    assert score.compute(st, [f], RULES, CFG)["accounts"]["score"] == 100.0


def test_likely_duplicate_marks_both_records():
    st = state([account("A1"), account("A2"), account("A3")])
    f = fnd("ACC-DUP-LIKELY", "A1|A2", obj="account")
    f["score_object"], f["score_record"] = "accounts_pair", "A1|A2"
    assert score.compute(st, [f], RULES, CFG)["accounts"]["dirty"] == 2


def test_dnc_enrolment_finding_marks_the_contact():
    st = state([account()], [contact("K1")])
    f = fnd("CON-DNC-IN-SEQUENCE", "E1", obj="enrolment")
    f["score_object"], f["score_record"] = "contact", "K1"
    assert score.compute(st, [f], RULES, CFG)["contacts"]["dirty"] == 1


def test_closed_deals_are_outside_the_score_universe():
    st = state(deals=[deal("D1"), deal("D2", outcome="won")])
    assert score.compute(st, [], RULES, CFG)["deals"]["records"] == 1


def test_empty_object_scores_one_hundred():
    assert score.compute(state(), [], RULES, CFG)["deals"]["score"] == 100.0
