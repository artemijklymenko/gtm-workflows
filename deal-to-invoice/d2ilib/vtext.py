"""Renders VALIDATION.md from validation results."""
from .reports import table


def validation_md(cfg, g, r):
    reasons = [(k, v["injected"], v["natural"], v["caught"], v["missed"], v["false"]) for k, v in g["per_reason"].items()]
    kinds = ["deleted", "duplicate", "amount", "customer", "orphan"]
    rr = [(k, r["tally"].get(k, {}).get("injected", 0), r["tally"].get(k, {}).get("caught", 0), r["tally"].get(k, {}).get("missed", 0)) for k in kinds]
    tot = [sum(x[i] for x in rr) for i in (1, 2, 3)]
    return "\n".join([
        "# Validation", "",
        "All data is synthetic. Every gap, edit and finance-side error below was injected by the same build that detects it. "
        "The generator and the checks were written together, so this is a check of the code against its own test data. It is not blind and not independent, "
        "and it says nothing about how often these problems occur in real systems. The injection rates are in `config.yaml` and were chosen to give enough cases to count.", "",
        "The answer files are `answer/injected_problems.csv` and `answer/finance_errors.csv`. Only this validation reads them. "
        "Tests prove that the pipeline does not (`tests/test_simulate.py`). This file is rewritten by `python deal-to-invoice/run.py`.", "",
        "## 1. Readiness gate against the injected gaps", "",
        f"Counted per deal and reason, on the {g['deals']} deals that have an accepted quote (the {g['no_quote_deals']} deals without one are not part of this table: "
        f"{g['no_quote_flagged']} of {g['no_quote_deals']} fail with `no_accepted_quote`, which follows directly from the quote status, so that count is a tautology). A failure is expected when a gap was injected that the gate is built to see ({g['injected']}), "
        f"or when the shared data itself has the gap ({g['natural']}: a blank payment term on a quote, not injected).", "",
        table(["Measure", "Count"], [("Expected failures", g["expected"]), ("Caught", g["caught"]), ("Missed", len(g["missed"])), ("False alarms (failure with no gap behind it)", len(g["false_alarms"])),
                                     ("Deals with at least one expected failure", g["deals_with_problem"]), ("Of those, flagged at close", g["problem_deals_flagged"]),
                                     ("Deals with no expected failure that were flagged", g["clean_deals_flagged"])]),
        "", "Missed: " + (", ".join(f"{d} {x}" for d, x in g["missed"]) or "none") + ".", "False alarms: " + (", ".join(f"{d} {x}" for d, x in g["false_alarms"]) or "none") + ".", "",
        table(["Reason", "Injected", "In the shared data", "Caught", "Missed", "False alarms"], reasons), "",
        "### Gaps the gate cannot see, by design", "",
        f"{g['undetectable']} injected problems are well formed but wrong (a stale contact email, a VAT ID with a valid format that is not the customer's): "
        + ", ".join(f"{k} {v}" for k, v in sorted(g["undetectable_by_kind"].items())) + ". They are not counted as misses above. "
        f"They sit on {len(g['undetectable_deals'])} deals, and {len(g['undetectable_deals_issued_with_problem'])} of those deals were invoiced with the problem. "
        "Finding them needs a registry lookup or a bounce signal, which are not built.", "",
        "## 2. Reconciliation against injected finance-side errors", "",
        f"{r['seeds']} runs (the default seed and seeds 1 to {r['seeds'] - 1}) at the default fault rates. After each run, "
        f"{cfg['generator']['finance_errors']['per_kind']} errors of each kind were injected into the finance store, then reconciliation ran at the end of the simulation.", "",
        table(["Injected error", "Injected", "Caught", "Missed"], rr + [("All kinds", tot[0], tot[1], tot[2])]), "",
        f"False alarms (a finding with no injected error and not a known rejection): {len(r['false_alarms'])}. "
        f"Known findings that were not injected: {r['known_rejected_findings']}, all of them invoices finance rejected, sitting in the dead-letter queue and tagged with it. "
        f"{r['silent_deleted_flagged_as_no_queue']} of {r['tally'].get('deleted', {}).get('injected', 0)} deleted invoices were reported as missing from no queue, which is what a silent failure looks like.", "",
        "Zero misses and zero false alarms are what two pieces of code written together would give. Read them as: the code does what it was written to do on these cases. "
        "They are not an accuracy figure.", "",
        "## Limits", "",
        "- The gate checks format, not truth. The reconciliation compares finance with this build's own expected invoices, so a mistake in the builder would appear on both sides. "
        "The builder is checked separately against a second calculation, written apart from it, in the tests.",
        "- The finance errors are five simple kinds injected one at a time on different deals. Real errors overlap and are less tidy.",
        "- A fix in the simulation always works. A fix that introduces a new gap is not simulated.", ""])
