"""Compare what the pipeline caught with what the generator planted (answer/planted.csv). The only module besides the tests that reads the answer key."""
import csv
from collections import defaultdict
from datetime import timedelta

from .config import dt, iso

EXC_KINDS = {  # planted kind -> exception code expected
    "postcode_missing": "ADDR_POSTCODE_MISSING", "postcode_placeholder": "ADDR_POSTCODE_MISSING", "country_not_shipped": "COUNTRY_NOT_SHIPPED", "name_too_long": "NAME_TOO_LONG",
    "photo_ref_missing": "PHOTO_REF_MISSING", "personalisation_mismatch": "PERSONALISATION_COUNT", "duplicate_staff_no": "DUPLICATE_STAFF_NO", "staff_no_format": "STAFF_NO_FORMAT",
    "qty_out_of_range": "QTY_OUT_OF_RANGE", "customs_missing": "CUSTOMS_MISSING", "out_of_stock": "OUT_OF_STOCK", "payment_amount_mismatch": "PAYMENT_AMOUNT_MISMATCH",
    "paid_twice": "DOUBLE_PAYMENT", "payment_not_captured": "PAYMENT_NOT_CAPTURED", "account_not_found": "ACCOUNT_NOT_FOUND", "edit_after_submission": "EDIT_AFTER_SUBMISSION",
    "cancel_after_submission": "CANCEL_TOO_LATE", "photo_unreadable": "VENDOR_REJECTED_LINE", "vendor_dup_tracking": "TRACKING_CONFLICT"}
FIX_KINDS = {"fix_whitespace": "trim_whitespace", "name_padded_ok": "trim_whitespace", "fix_country": "normalise_country", "fix_name_case": "title_case_name", "fix_postcode_case": "upper_postcode"}
LOOKALIKE = {"name_at_limit": "NAME_TOO_LONG", "name_padded_ok": "NAME_TOO_LONG", "late_payment": "PAYMENT_NOT_CAPTURED", "benign_edit": "EDIT_AFTER_SUBMISSION", "stale_edit": "EDIT_AFTER_SUBMISSION"}


def read_answer(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def compare(store, vendor, answer, cfg):
    kinds = defaultdict(set)
    for r in answer:
        kinds[r["kind"]].add(r["order_id"])
    exc = defaultdict(set)
    for e in store.q("SELECT order_id, code FROM exceptions"):
        exc[e["code"]].add(e["order_id"])
    states = {o["order_id"]: o["state"] for o in store.q("SELECT order_id, state FROM orders")}
    res = {"rules": [], "fixes": [], "lookalikes": [], "events": [], "vendor": [], "uncovered": [], "false_alarm_rows": []}
    by_code = defaultdict(lambda: {"kinds": [], "planted": set()})
    for k, c in EXC_KINDS.items():
        by_code[c]["kinds"].append(k)
        by_code[c]["planted"] |= kinds.get(k, set())
    explained = defaultdict(set)
    for c, d in sorted(by_code.items()):
        flagged = exc.get(c, set())
        caught = d["planted"] & flagged
        if c == "CANCEL_TOO_LATE":
            caught = d["planted"] & (flagged | {o for o in d["planted"] if states.get(o) == "cancelled"})
        missed = d["planted"] - caught
        extra = flagged - d["planted"]
        look = {o for k, cc in LOOKALIKE.items() if cc == c for o in kinds.get(k, set())}
        res["rules"].append({"code": c, "kinds": ", ".join(sorted(d["kinds"])), "planted": len(d["planted"]), "caught": len(caught), "missed": sorted(missed), "false_alarms": sorted(extra),
                             "false_alarms_on_lookalikes": sorted(extra & look)})
        for o in extra:
            res["false_alarm_rows"].append((c, o, ", ".join(sorted(k for k in kinds if o in kinds[k])) or "not planted for anything"))
    fx = defaultdict(set)
    skipped = set()
    for f in store.q("SELECT order_id, rule, applied FROM fixes"):
        if f["applied"]:
            fx[f["rule"]].add(f["order_id"])
        else:
            skipped.add(f["order_id"])
    by_rule = defaultdict(set)
    for k, rule in FIX_KINDS.items():
        by_rule[rule] |= kinds.get(k, set())
    for rule, planted in sorted(by_rule.items()):
        got = fx.get(rule, set())
        never = {o for o in planted - got if not store.one("SELECT 1 FROM transitions WHERE order_id=? AND to_state='validated'", (o,)) and not store.one("SELECT 1 FROM transitions WHERE order_id=? AND to_state='held'", (o,))}
        res["fixes"].append({"rule": rule, "planted": len(planted), "applied_on_planted": len(planted & got), "applied_elsewhere": sorted(got - planted), "never_validated": len(never)})
    sk = kinds.get("skip_name_case", set())
    res["fixes"].append({"rule": "title_case_name (skipped on purpose)", "planted": len(sk), "applied_on_planted": len(sk & skipped), "applied_elsewhere": sorted(skipped - sk), "never_validated": 0})
    # events
    dup_planted = {r["detail"] for r in answer if r["kind"] == "duplicate_event"}
    dup_seen = {r["event_id"] for r in store.q("SELECT DISTINCT event_id FROM dup_events")}
    res["events"].append(("duplicate events planted", len(dup_planted), "seen again and ignored", len(dup_planted & dup_seen), "ignored but not planted", len(dup_seen - dup_planted)))
    early = store.one("""SELECT COUNT(*) n FROM events e JOIN events c ON c.order_id=e.order_id AND c.type='order_created' WHERE e.type!='order_created' AND e.received_at<c.received_at""")["n"]
    early_applied = store.one("""SELECT COUNT(*) n FROM events e JOIN events c ON c.order_id=e.order_id AND c.type='order_created' WHERE e.type!='order_created' AND e.received_at<c.received_at AND e.status IN ('applied','stale')""")["n"]
    res["events"].append(("events that arrived before their order's create event", early, "applied or ignored as stale afterwards", early_applied, "still held at the end", store.one("SELECT COUNT(*) n FROM events WHERE status='held'")["n"]))
    stale = {r["order_id"] for r in store.q("SELECT order_id FROM stale_edits")}
    res["events"].append(("stale edits planted (older revision arriving late)", len(kinds.get("stale_edit", set())), "ignored as stale", len(kinds.get("stale_edit", set()) & stale), "ignored but not planted", len(stale - kinds.get("stale_edit", set()))))
    # vendor and uncovered
    ship = {o: s for o, s in states.items()}
    res["uncovered"].append(("postcode_wrong_format", len(kinds.get("postcode_wrong_format", set())), "no rule checks the format per country", sum(1 for o in kinds.get("postcode_wrong_format", set()) if not exc_for(store, o))))
    rec = defaultdict(set)
    for r in store.q("SELECT check_name, ref FROM recon"):
        rec[r["check_name"]].add(r["ref"].split(":")[0])
    ov = kinds.get("vendor_overship", set())
    res["vendor"].append(("vendor ships one more than ordered", len(ov), "reconciliation finding", len(ov & rec["shipped_more_than_ordered"])))
    pn = kinds.get("vendor_partial_never", set())
    res["vendor"].append(("vendor ships part and never the rest", len(pn), "stuck in part_shipped at the end, found by reconciliation", len({o for o in pn if states.get(o) == "part_shipped"} & rec["stuck_in_state"])))
    pc = kinds.get("vendor_partial_complete", set())
    res["vendor"].append(("vendor ships part, the rest follows", len(pc), "order ends shipped", len({o for o in pc if states.get(o) == "shipped"})))
    res["vendor"].append(("vendor ships for an order that does not exist", 1, "reconciliation finding", len({"SO-99001"} & rec["shipped_with_no_order"])))
    windows = [r["detail"].split(" to ") for r in answer if r["kind"] == "vendor_outage"]
    n_win = 0
    for a, b in windows:
        if store.one("SELECT 1 FROM alerts WHERE started_at>=? AND started_at<=?", (a, iso(dt(b) + timedelta(hours=6)))):
            n_win += 1
    res["vendor"].append(("vendor unreachable windows", len(windows), "monitor alert started inside or just after the window", n_win))
    lost_days = {r["detail"] for r in answer if r["kind"] == "vendor_lost_response"}
    found = {r["batch_day"] for r in store.q("SELECT DISTINCT batch_day FROM lines WHERE via_lookup=1")}
    res["vendor"].append(("responses lost after the vendor accepted", len(lost_days), "days where the restart lookup found the jobs", len(lost_days & found)))
    per = vendor.jobs_per_key()
    res["vendor"].append(("vendor jobs created per idempotency key, highest", max(per.values()) if per else 0, "keys with more than one job", sum(1 for v in per.values() if v > 1)))
    res["vendor"].append(("status updates delivered twice", len(kinds.get("vendor_dup_update", set())), "repeats ignored by the pipeline", int(store.get_meta("repeated_updates", 0))))
    return res


def exc_for(store, oid):
    return store.one("SELECT COUNT(*) n FROM exceptions WHERE order_id=?", (oid,))["n"]


def totals(res):
    planted = sum(r["planted"] for r in res["rules"])
    caught = sum(r["caught"] for r in res["rules"])
    fa = sum(len(r["false_alarms"]) for r in res["rules"])
    return {"planted": planted, "caught": caught, "missed": planted - caught, "false_alarms": fa}


def markdown(res):
    t = totals(res)
    L = ["# Validation: caught against planted", "",
         "Generated by `run.py`. The pipeline never reads the answer key (`answer/planted.csv`). Only this report does.", "",
         f"Across the exception rules, {t['planted']} planted problems, {t['caught']} caught, {t['missed']} missed, {t['false_alarms']} false alarms.", "",
         "## Exception rules", "", "| Reason code | Planted as | Planted | Caught | Missed | False alarms |", "|---|---|---|---|---|---|"]
    for r in res["rules"]:
        L.append(f"| {r['code']} | {r['kinds']} | {r['planted']} | {r['caught']} | {len(r['missed'])} | {len(r['false_alarms'])} |")
    L += ["", "## Misses and false alarms in detail", ""]
    any_ = False
    for r in res["rules"]:
        if r["missed"]:
            any_ = True
            L.append(f"- Missed {r['code']}: {', '.join(r['missed'])}")
    for c, o, why in sorted(res["false_alarm_rows"]):
        any_ = True
        L.append(f"- False alarm {c} on {o} ({why})")
    if not any_:
        L.append("- None.")
    L += ["", "## Safe fixes", "", "| Fix | Planted | Applied on planted orders | Planted order never validated | Applied on other orders |", "|---|---|---|---|---|"]
    for f in res["fixes"]:
        L.append(f"| {f['rule']} | {f['planted']} | {f['applied_on_planted']} | {f['never_validated']} | {len(f['applied_elsewhere'])} |")
    L += ["", "Fixes run when an order is validated, after payment. An order cancelled or left unpaid before that is never fixed, which is why some planted fixes show as not applied.", "Orders listed under other orders carry a planted problem of another kind, for example a photo reference of spaces only, which the trim step empties before the missing photo rule sees it."]
    L += ["", "## Events", "", "| Check | Planted or seen | Outcome | Count | Other | Count |", "|---|---|---|---|---|---|"]
    for e in res["events"]:
        L.append("| " + " | ".join(str(x) for x in e) + " |")
    L += ["", "## Vendor faults", "", "| Fault | Planted | How it showed up | Count |", "|---|---|---|---|"]
    for v in res["vendor"]:
        L.append("| " + " | ".join(str(x) for x in v) + " |")
    L += ["", "## Planted problems no rule looks for", ""]
    for u in res["uncovered"]:
        L.append(f"- {u[0]}: {u[1]} planted, {u[3]} passed with no exception. Reason: {u[2]}. The vendor or the carrier would find these. This is a known gap, not a miss of a rule that exists.")
    L += ["", "## What this comparison can and cannot say", "",
          "- The planted problems and the rules were written by the same author, so a high catch rate shows the rules do what they say. It says nothing about problems nobody thought to plant.",
          "- False alarms are listed with the reason found by looking at the planted kinds. Look-alike orders (a name of exactly 28 characters, a payment that arrived after 48 hours) are there to test the edges of a rule.", ""]
    return "\n".join(L)
