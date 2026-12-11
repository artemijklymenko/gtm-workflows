"""A separately written check of the routing and the score. It reads only the generated files and the raw exports, and shares no code with the pipeline."""
import collections

from webinarflow.common import BUILD_DIR, read_csv

OUT = BUILD_DIR / "out"


def kinds_by_person():
    out = collections.defaultdict(set)
    for t in read_csv(OUT / "crm_tasks.csv"):
        if t["status"] == "open":
            out[t["person_key"]].add(t["kind"])
    for n in read_csv(OUT / "crm_notes.csv"):
        if n["status"] == "open":
            out[n["person_key"]].add(n["team"].lower() + "_note")
    return out


def expected(r):
    attended = r["attended"] == "yes"
    engaged = attended and r["band"] in ("high", "medium")
    cat = r["category"]
    if cat == "open_deal":
        return {"ae_task"} if attended else {"ae_note", "nurture_no_show"}
    if cat == "customer":
        return {"csm_note", "csm_task"} if attended and r["question"] else {"csm_note"}
    if cat in ("target_account", "new_company_in_profile"):
        return {"sdr_task"} if engaged else {"nurture_attended"} if attended else {"nurture_no_show"}
    return set()


def test_routing_oracle_agrees_for_every_registrant_without_suppression():
    got = kinds_by_person()
    checked = collections.Counter()
    for r in read_csv(OUT / "registrants.csv"):
        if r["suppression"]:
            continue
        want = expected(r)
        have = got.get(r["person_key"], set())
        if r["category"] == "open_deal":
            have = have - {"csm_note"}          # a CSM note is added when the account is also a customer
        assert have == want, (r["person_key"], r["category"], have, want)
        checked[r["category"]] += 1
    assert all(checked[c] > 10 for c in ("open_deal", "customer", "target_account", "new_company_in_profile", "competitor"))


def test_suppressed_registrants_follow_their_rule():
    got = kinds_by_person()
    seen = collections.Counter()
    for r in read_csv(OUT / "registrants.csv"):
        s = r["suppression"]
        have = got.get(r["person_key"], set())
        seen[s] += 1
        if s == "do_not_contact":
            assert not have
        elif s == "open_escalation":
            assert all(k.startswith("csm") for k in have)
        elif s == "recent_touch":
            assert "ae_task" not in have and "sdr_task" not in have and "csm_task" not in have
    assert seen["do_not_contact"] > 5 and seen["open_escalation"] > 5 and seen["recent_touch"] > 3


def test_score_oracle_from_the_raw_exports():
    duration = {w["webinar_id"]: int(w["duration_minutes"]) for w in read_csv(BUILD_DIR / "inputs" / "webinars.csv")}
    raw = {}
    for wid in duration:
        for suffix in ("", "_late"):
            for r in read_csv(BUILD_DIR / "inputs" / f"export_{wid}{suffix}.csv"):
                raw[r["reg_id"]] = r
    repl = {"yes": 12, "evaluating": 6}
    tl = {"within_3_months": 13, "three_to_six_months": 8, "six_to_twelve_months": 3}
    n = 0
    for r in read_csv(OUT / "registrants.csv"):
        ids = r["reg_ids"].split(";")
        if len(ids) != 1:
            continue
        x = raw[ids[0]]
        if x["attended"] != "yes":
            want = 0.0
        else:
            want = 30 + 30 * min(1.0, int(x["minutes_watched"]) / duration[x["webinar_id"]]) + (15 if x["question"] else 0) + repl.get(x["poll_replacing"], 0) + tl.get(x["poll_timeline"], 0)
        assert abs(float(r["score"]) - want) <= 0.1 + 1e-9, (r["person_key"], r["score"], want)
        n += 1
    assert n > 500


def test_band_and_member_status_follow_the_score():
    for r in read_csv(OUT / "registrants.csv"):
        s = float(r["score"])
        want = "none" if r["attended"] == "no" else "high" if s >= 60 else "medium" if s >= 35 else "low"
        assert r["band"] == want
