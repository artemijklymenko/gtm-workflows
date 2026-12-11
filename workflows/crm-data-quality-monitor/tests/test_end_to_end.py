import csv
import json
import re
import shutil
from datetime import date
from pathlib import Path

import pytest

from dqmon import pipeline
from dqmon.validate import read_key

BUILD = Path(__file__).resolve().parent.parent


def rows(p):
    return list(csv.DictReader(open(p, newline="", encoding="utf-8")))


def test_all_outputs_are_written(built):
    D = built["dirs"]
    for f in ("findings.csv", "auto_fixes.csv", "owner_edits_applied.csv", "merge_plans.csv", "merge_approvals.csv", "merges_applied.csv",
              "score_daily.csv", "dup_scores.csv", "digest_stats.csv", "quarantine.csv"):
        assert (D["out"] / f).exists(), f
    for f in ("DATA_QUALITY.md", "VALIDATION.md", "PREVENTION.md", "summary.json"):
        assert (D["reports"] / f).exists(), f
    for f in ("score_over_time.png", "findings_by_rule.png", "duplicate_precision_recall.png"):
        assert (D["reports"] / "charts" / f).stat().st_size > 5000
    assert (D["out"] / "digests").is_dir()


def test_clean_inputs_quarantine_nothing(built):
    assert rows(built["dirs"]["out"] / "quarantine.csv") == []


def test_three_worlds_rank_c_above_b_above_a(built):
    s = built["summary"]["score"]
    assert s["C"]["last"] > s["B"]["last"] > s["A"]["last"]


def test_day_one_score_is_the_same_with_and_without_people(built):
    w = built["worlds"]
    assert w["B"].daily[0]["overall"] == w["C"].daily[0]["overall"]


def test_same_problem_on_consecutive_days_is_one_finding_with_an_age(built):
    L = built["worlds"]["C"].ledger
    old = [r for r in L.rows.values() if r["status"] == "open" and r["first_seen"] == "2026-10-17"]
    assert old, "expected findings open since day one"
    f = old[0]["finding_id"]
    assert L.age(f, built["cfg"]["as_of_date"]) == 45
    assert sum(1 for r in L.rows.values() if r["rule_id"] == old[0]["rule_id"] and r["record"] == old[0]["record"]) == 1


def test_finding_ids_are_unique(built):
    ids = [r["finding_id"] for r in rows(built["dirs"]["out"] / "findings.csv")]
    assert len(ids) == len(set(ids))


def test_auto_fixes_touch_only_the_five_allowed_fields(built):
    got = {(r["rule_id"], r["field"]) for r in rows(built["dirs"]["out"] / "auto_fixes.csv")}
    assert got <= {("ACC-COUNTRY-VARIANT", "country"), ("ACC-INDUSTRY-VARIANT", "industry"), ("ACC-CITY-FORMAT", "city"),
                   ("CON-COUNTRY-VARIANT", "country"), ("CON-EMAIL-FORMAT", "email")}


def test_every_auto_fix_logs_a_real_change(built):
    for r in rows(built["dirs"]["out"] / "auto_fixes.csv"):
        assert r["before"] != r["after"]


def test_auto_fixes_never_change_a_name_amount_owner_or_date(built):
    a, b = built["worlds"]["A"].state, built["worlds"]["B"].state
    for tab, fields in (("accounts", ("name", "owner_id", "created_date", "last_activity_date", "do_not_contact", "lifecycle")),
                        ("contacts", ("name", "account_id", "created_date", "last_activity_date", "do_not_contact", "is_decision_maker")),
                        ("deals", ("amount_eur", "owner_id", "close_date", "stage", "created_date", "last_activity_date", "next_step"))):
        ta, tb = getattr(a, tab), getattr(b, tab)
        assert set(ta) == set(tb)
        for k in ta:
            for f in fields:
                assert ta[k][f] == tb[k][f], (tab, k, f)


def test_the_fixed_value_is_what_the_world_ends_with(built):
    st = built["worlds"]["B"].state
    for r in rows(built["dirs"]["out"] / "auto_fixes.csv")[:200]:
        tab = st.accounts if r["object"] == "account" else st.contacts
        assert tab[r["record"]][r["field"]] == r["after"]


def test_lookalike_companies_are_not_in_any_merge_plan(built):
    _, pairs = read_key(built["dirs"]["answer"])
    look = {(p["id_a"], p["id_b"]) for p in pairs if p["kind"] == "lookalike_different_company"}
    plans = {(p["id_a"], p["id_b"]) for p in rows(built["dirs"]["out"] / "merge_plans.csv")}
    assert len(look) == 3 and not (look & plans)
    assert built["summary"]["lookalikes_merged_by_name_only"] == 3
    assert built["summary"]["lookalikes_in_plans"] == 0


def test_no_merge_without_an_approved_row(built):
    out = built["dirs"]["out"]
    approved = {r["plan_id"]: r for r in rows(out / "merge_approvals.csv") if r["decision"] == "confirmed"}
    applied = rows(out / "merges_applied.csv")
    assert applied
    for a in applied:
        assert a["plan_id"] in approved and approved[a["plan_id"]]["decided_on"] <= a["day"]


def test_rejected_or_pending_plans_were_not_applied(built):
    out = built["dirs"]["out"]
    status = {p["plan_id"]: p["status"] for p in rows(out / "merge_plans.csv")}
    applied = {a["plan_id"] for a in rows(out / "merges_applied.csv")}
    assert {k for k, v in status.items() if v in ("proposed", "rejected", "withdrawn")}.isdisjoint(applied)


def test_every_applied_merge_passed_its_check_and_nothing_is_orphaned(built):
    w = built["worlds"]["C"]
    assert all(a["check"] == "passed" for a in w.applied)
    st = w.state
    for gone, keep in w.state.merged.items():
        assert gone not in st.accounts and gone not in st.contacts
        assert all(c["account_id"] != gone for c in st.contacts.values())
        assert all(d["account_id"] != gone for d in st.deals.values())
        assert all(e["contact_id"] != gone for e in st.enrol.values())


def test_no_opt_out_is_lost_in_any_merge(built):
    for a in built["worlds"]["C"].applied:
        if a["dnc_before"] == "true":
            assert a["dnc_after"] == "true"
    assert any(a["dnc_before"] == "true" for a in built["worlds"]["C"].applied)


def test_plans_with_an_opt_out_keep_it(built):
    for p in rows(built["dirs"]["out"] / "merge_plans.csv"):
        if "do-not-contact survives" in p["flags"]:
            assert json.loads(p["field_winners"])["do_not_contact"] == "true"


def test_plans_state_survivor_reason_and_what_is_lost(built):
    for p in rows(built["dirs"]["out"] / "merge_plans.csv"):
        assert p["survivor_reason"] and p["survivor"] in (p["id_a"], p["id_b"]) and p["absorbed"] in (p["id_a"], p["id_b"])
        assert isinstance(json.loads(p["lost_values"]), list)


def test_dnc_in_sequence_is_found_on_the_day_it_arrives(built):
    planted, _ = read_key(built["dirs"]["answer"])
    L = built["worlds"]["C"].ledger.rows
    from dqmon.scan import fid
    for p in planted:
        if p["rule_id"] == "CON-DNC-IN-SEQUENCE":
            assert L[fid(p["rule_id"], p["record_id"])]["first_seen"] == p["arrives"]


def test_every_planted_field_problem_is_found(built):
    for r in built["val"]["rules"]:
        assert r["missed"] == 0, r


def test_digests_are_capped_ranked_and_name_the_fix(built):
    cap = built["cfg"]["digest"]["cap"]
    sev = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    files = sorted((built["dirs"]["out"] / "digests").rglob("*.md"))
    assert len(files) > 100
    for f in files[::7]:
        text = f.read_text(encoding="utf-8")
        lines = re.findall(r"^\d+\. \[(\w+)\]", text, re.M)
        assert 0 < len(lines) <= cap
        assert [sev[x] for x in lines] == sorted(sev[x] for x in lines)
        assert text.count("   - Fix:") == len(lines)


def test_digest_files_exist_for_every_day(built):
    days = {p.name for p in (built["dirs"]["out"] / "digests").iterdir()}
    assert days == {d.isoformat() for d in built["cfg"]["dates"]}


def test_owner_edits_only_apply_to_findings_shown_the_day_before(built):
    w = built["worlds"]["C"]
    first_digest = built["cfg"]["dates"][0].isoformat()
    assert all(e["day"] > first_digest for e in w.edit_log)


def test_score_matches_an_independent_recomputation(built):
    """Recompute the last-day score from findings.csv and the final state, not from the score module."""
    w, cfg = built["worlds"]["C"], built["cfg"]
    open_rows = [r for r in rows(built["dirs"]["out"] / "findings.csv") if r["status"] == "open"]
    rules = built["rules"]
    dirty = {"a": set(), "c": set(), "d": set()}
    for r in open_rows:
        if not rules[r["rule_id"]]["counts_in_score"]:
            continue
        for rec in r["score_record"].split("|"):
            kind = {"account": "a", "accounts_pair": "a", "contact": "c", "contacts_pair": "c", "deal": "d"}[r["score_object"]]
            dirty[kind].add(rec)
    st = w.state
    n = {"a": len(st.accounts), "c": len(st.contacts), "d": sum(1 for x in st.deals.values() if x["outcome"] == "open")}
    share = {k: 1 - len(dirty[k]) / n[k] for k in n}
    overall = 100 * (0.3 * share["a"] + 0.2 * share["c"] + 0.5 * share["d"])
    last = [r for r in rows(built["dirs"]["out"] / "score_daily.csv") if r["world"] == "C"][-1]
    assert float(last["overall"]) == pytest.approx(round(overall, 2), abs=0.011)


def test_score_rows_cover_three_worlds_and_all_days(built):
    sc = rows(built["dirs"]["out"] / "score_daily.csv")
    assert len(sc) == 3 * built["cfg"]["days"]
    assert all(0 <= float(r["overall"]) <= 100 for r in sc)


def test_duplicate_accounts_found_at_the_stated_tiers(built):
    acc = built["val"]["acc"]
    assert acc["likely"]["precision"] == 1.0
    assert acc["possible"]["recall"] >= 0.9
    assert acc["likely"]["recall"] < acc["possible"]["recall"]


def test_hard_real_duplicate_with_few_signals_is_reported_not_hidden(built):
    kinds = {d["kind"]: d["tier"] for d in built["val"]["acc"]["detail"]}
    assert {kinds[k] for k in kinds if k.startswith("little")} >= {"missed"}
    assert "missed" in open(built["dirs"]["reports"] / "VALIDATION.md").read()


def test_name_only_matching_makes_false_merges_that_the_scored_matcher_does_not(built):
    s = built["summary"]
    assert s["lookalike_name_only_false"] >= 20 and s["lookalikes_in_plans"] == 0


def test_summary_json_matches_the_run(built):
    s = json.loads((built["dirs"]["reports"] / "summary.json").read_text())
    assert s["merges_applied"] == len(rows(built["dirs"]["out"] / "merges_applied.csv"))
    assert s["auto_fixes"] == len(rows(built["dirs"]["out"] / "auto_fixes.csv"))
    assert s["findings_total"] == len(rows(built["dirs"]["out"] / "findings.csv"))


def test_prevention_list_has_five_entries(built):
    t = (built["dirs"]["reports"] / "PREVENTION.md").read_text()
    assert len(re.findall(r"^## \d\. ", t, re.M)) == 5 and t.count("Setting that would stop it") == 5
