"""The pipeline: small stages run in arrival order. Each signal ends in exactly one place, with a reason code."""
from collections import Counter

from .alerts import build_alert_text
from .common import fmt_ts
from .dedupe import Deduper
from .intake import validate_all
from .matching import Matcher
from .outcomes import NOT_DELIVERED, end_of_day, simulate_states
from .route import Router, digest_delivery_time
from .scoring import Scorer
from .suppress import Suppressor

STAGES = ["intake", "matching", "dedupe", "suppression", "scoring", "routing"]


def run_pipeline(ctx, raw_rows, cfg, simulate=True):
    """Run every stage over the raw rows. Returns a dict of decisions, rejects, queue, alerts and stage counts."""
    good, rejects = validate_all(raw_rows, cfg)
    matcher, deduper = Matcher(ctx, cfg), Deduper(cfg)
    suppressor, scorer, router = Suppressor(ctx, cfg), Scorer(ctx, cfg), Router(ctx, cfg)
    decisions = {}
    for r in rejects:
        decisions[r["row_number"]] = {"row": r["row_number"], "signal_id": r["signal_id"], "arrived_at": r["arrived_at"],
                                      "feed": r["feed"], "type": r["signal_type"], "final_stage": "intake", "reason": r["reason"],
                                      "match_status": "", "match_confidence": "", "account_id": "", "score": "", "receiver": "",
                                      "delivery": "", "alert_id": "", "duplicate_of_row": ""}
    queue, alerts, unrouted, unmatched = [], [], [], []
    names = {k: v["name"] for k, v in ctx.reps.items()}
    for sig in sorted(good, key=lambda s: (s["arrived_at"], s["row"])):
        day = sig["arrived_at"].date()
        dec = {"row": sig["row"], "signal_id": sig["signal_id"], "arrived_at": fmt_ts(sig["arrived_at"]), "feed": sig["feed"],
               "type": sig["type"], "final_stage": "", "reason": "", "match_status": "", "match_confidence": "", "account_id": "",
               "score": "", "receiver": "", "delivery": "", "alert_id": "", "duplicate_of_row": ""}
        decisions[sig["row"]] = dec
        m = matcher.match(sig["name"], sig["domain"], day)
        dec["match_status"], dec["match_confidence"] = m["status"], round(m["confidence"], 4)
        if m["status"] != "matched":
            dec["final_stage"] = "matching"
            dec["reason"] = "ambiguous" if m["status"] == "ambiguous" else "no_account"
            if m["status"] == "no_account":
                unmatched.append({"row_number": sig["row"], "signal_id": sig["signal_id"], "feed": sig["feed"],
                                  "company_name": sig["name"], "domain": sig["domain"], "reason": m["reason"]})
            if m["status"] == "ambiguous":
                queue.append({"row_number": sig["row"], "signal_id": sig["signal_id"], "feed": sig["feed"], "company_name": sig["name"],
                              "domain": sig["domain"], "reason": m["reason"], "domain_account": m["domain_account"],
                              "candidates": ";".join(f"{a}:{s}" for s, a in m["candidates"])})
            continue
        acct = m["account_id"]
        dec["account_id"] = acct
        dup_reason, dup_row = deduper.check(sig, acct)
        if dup_reason:
            dec.update(final_stage="dedupe", reason=dup_reason, duplicate_of_row=dup_row)
            continue
        scorer.observe(sig, acct)
        why = suppressor.reason(sig, acct)
        if why:
            dec.update(final_stage="suppression", reason=why)
            continue
        sc = scorer.score(sig, acct)
        dec["score"] = sc["score"]
        if not sc["alert"]:
            dec.update(final_stage="scoring", reason="solo_not_allowed" if sc["solo_blocked"] else "below_threshold")
            continue
        rt = router.route(acct, day)
        if rt["delivery"] == "unrouted":
            dec.update(final_stage="routing", reason="unrouted", delivery="unrouted")
            unrouted.append({"row_number": sig["row"], "signal_id": sig["signal_id"], "account_id": acct, "owner": rt["owner"], "arrived_at": dec["arrived_at"]})
            continue
        alert = {"alert_id": f"A{len(alerts) + 1:06d}", "row": sig["row"], "signal_id": sig["signal_id"], "account_id": acct,
                 "receiver": rt["receiver"], "owner": rt["owner"], "reason": rt["reason"], "delivery": rt["delivery"],
                 "score": sc, "arrived_at": sig["arrived_at"], "type": sig["type"], "feed": sig["feed"], "sig": sig,
                 "deliver_at": digest_delivery_time(sig["arrived_at"], cfg["routing"]["digest_delivery_hour"]) if rt["delivery"] == "digest" else None}
        alert["text"] = build_alert_text(alert, sig, ctx.accounts[acct], cfg, names)
        suppressor.record_alert(acct, day)
        alerts.append(alert)
        dec.update(final_stage="alert", reason=rt["reason"], receiver=rt["receiver"], delivery=rt["delivery"], alert_id=alert["alert_id"])
    if simulate:
        cutoff = end_of_day(cfg["window"]["end"])
        for a in alerts:
            a["history"] = simulate_states(a, cfg, cutoff)
            # A digest created on the last day of the data is delivered after the data ends: its history is empty.
            a["final_state"] = a["history"][-1][0] if a["history"] else NOT_DELIVERED
    ordered = [decisions[k] for k in sorted(decisions)]
    return {"decisions": ordered, "rejects": rejects, "queue": queue, "unmatched": unmatched, "unrouted": unrouted, "alerts": alerts,
            "stages": stage_counts(ordered, alerts)}


def stage_counts(decisions, alerts):
    """For each stage: signals in, signals out, and the reason codes that removed signals."""
    n = len(decisions)
    removed = {s: Counter() for s in STAGES}
    for d in decisions:
        if d["final_stage"] in removed:
            removed[d["final_stage"]][d["reason"]] += 1
    rows, left = [], n
    for s in STAGES:
        out = left - sum(removed[s].values())
        rows.append({"stage": s, "in": left, "out": out, "removed": dict(sorted(removed[s].items()))})
        left = out
    instant = sum(1 for a in alerts if a["delivery"] == "instant")
    return {"rows": rows, "total_in": n, "alerts": len(alerts), "instant": instant, "digest": len(alerts) - instant}
