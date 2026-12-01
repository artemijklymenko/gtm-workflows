"""Validation against the injected problems. Reads the answer folder. No pipeline module imports this one.

Everything compared here was injected by the same build that detects it. The counts show that the code finds what the generator put in.
They are not an independent test and say nothing about real data.
"""
import csv
from collections import Counter, defaultdict
from pathlib import Path

from .finance_errors import inject
from .generate_inputs import ANSWER_FILE, write_csv
from .reconcile import reconcile
from .simulate import deal_state, run_pipeline

EXPECTED_KIND = {"deleted": "missing", "duplicate": "duplicate", "amount": "amount_mismatch", "customer": "wrong_customer", "orphan": "invoice_without_deal"}


def read_answer(answer_dir):
    with open(Path(answer_dir) / ANSWER_FILE, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def validate_gate(res, crm, answer_rows):
    """Gate failures at close against the injected gaps and the natural gaps in the shared data."""
    quoted = {d for d, rec in res.recs.items() if "no_accepted_quote" not in rec.reasons_at_close}
    detectable = {(r["deal_id"], r["expected_reason"]) for r in answer_rows if r["deal_id"] and r["expected_reason"]}
    natural = {(d, "no_payment_terms") for d in quoted if not crm.quote_by_deal[d]["payment_terms_days"].strip()}
    flagged = {(d, reason) for d in quoted for reason in res.recs[d].reasons_at_close}
    no_quote = [d for d in res.recs if d not in quoted]
    no_quote_ok = [d for d in no_quote if res.recs[d].reasons_at_close == ["no_accepted_quote"] and crm.quote_by_deal.get(d, {}).get("status") != "accepted"]
    undetect = [r for r in answer_rows if r["deal_id"] and r["detectable_by_gate"] == "no"]
    reasons = sorted({r for _, r in detectable | natural | flagged})
    per_reason = {}
    for reason in reasons:
        inj = {x for x in detectable if x[1] == reason}
        nat = {x for x in natural if x[1] == reason}
        fl = {x for x in flagged if x[1] == reason}
        per_reason[reason] = {"injected": len(inj), "natural": len(nat), "caught": len((inj | nat) & fl), "missed": len((inj | nat) - fl), "false": len(fl - inj - nat)}
    want = detectable | natural
    problem_deals = {d for d, _ in want}
    flagged_deals = {d for d, _ in flagged}
    return {"expected": len(want), "injected": len(detectable), "natural": len(natural), "caught": len(want & flagged), "missed": sorted(want - flagged),
            "false_alarms": sorted(flagged - want), "per_reason": per_reason, "deals_with_problem": len(problem_deals),
            "deals_flagged": len(flagged_deals), "problem_deals_flagged": len(problem_deals & flagged_deals), "clean_deals_flagged": len(flagged_deals - problem_deals),
            "undetectable": len(undetect), "undetectable_by_kind": dict(Counter(r["kind"] for r in undetect)),
            "undetectable_deals": sorted({r["deal_id"] for r in undetect}),
            "undetectable_deals_issued_with_problem": sorted(d for d in {r["deal_id"] for r in undetect} if deal_state(res, d) == "invoiced"),
            "deals": len(quoted), "no_quote_deals": len(no_quote), "no_quote_flagged": len(no_quote_ok)}


def validate_recon(cfg, crm, inputs, store_factory, workdir, seeds, primary_seed, answer_dir):
    """Run each seed with the default faults, inject finance-side errors, run reconciliation, compare."""
    tally = defaultdict(Counter)
    known_rejected = 0
    false_alarms, silent_deleted = [], 0
    primary_rows = []
    for seed in seeds:
        res = run_pipeline(cfg, crm, inputs, store_factory, workdir, seed=seed, name="recon")
        before = {k for k, i in res.sender.items.items() if i.state == "dead"}
        errors = inject(res, cfg, seed)
        qs = res.sender.queue_states()
        findings = reconcile(res.expected, res.finance.snapshot(), res.t_end, cfg, qs)
        got = {(f.kind, f.key): f for f in findings}
        want = {(EXPECTED_KIND[e["kind"]], e["key"]): e for e in errors}
        for (kind, key), e in want.items():
            tally[e["kind"]]["injected"] += 1
            if (kind, key) in got:
                tally[e["kind"]]["caught"] += 1
                if e["kind"] == "deleted" and got[(kind, key)].queue_state == "no_queue":
                    silent_deleted += 1
            else:
                tally[e["kind"]]["missed"] += 1
        for (kind, key), f in got.items():
            if (kind, key) in want:
                continue
            if kind == "missing" and f.queue_state == "dead_rejected":
                known_rejected += 1
            else:
                false_alarms.append((seed, kind, key))
        if seed == primary_seed:
            primary_rows = [dict(seed=seed, **e) for e in errors]
    write_csv(Path(answer_dir) / "finance_errors.csv", primary_rows, ["seed", "kind", "key", "deal_id"])
    return {"seeds": len(list(seeds)), "tally": {k: dict(v) for k, v in tally.items()}, "known_rejected_findings": known_rejected,
            "false_alarms": false_alarms, "silent_deleted_flagged_as_no_queue": silent_deleted}
