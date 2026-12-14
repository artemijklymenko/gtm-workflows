"""Renders notes/VALIDATION.md from validation results."""
from .reports import table


def validation_md(cfg, g, r):
    reasons = [(k, v["injected"], v["natural"], v["caught"], v["missed"], v["false"]) for k, v in g["per_reason"].items()]
    kinds = cfg["generator"]["finance_errors"]["kinds"] + cfg["generator"]["finance_errors"]["overlapping"]
    rr = [(k, r["tally"].get(k, {}).get("injected", 0), r["tally"].get(k, {}).get("caught", 0), r["tally"].get(k, {}).get("missed", 0)) for k in kinds]
    tot = [sum(x[i] for x in rr) for i in (1, 2, 3)]
    return "\n".join([
        "# Validation", "",
        "All data is synthetic. Every gap, edit and finance-side error below was injected by the same build that detects it. "
        "The generator and the checks were written together, so this is a check of the code against its own test data. It is not blind and not independent, "
        "and it says nothing about how often these problems occur in real systems. The injection rates are in `config.yaml` and were chosen to give enough cases to count.", "",
        "The answer files are `answer/injected_problems.csv` and `answer/finance_errors.csv`. Only this validation reads them. "
        "Tests prove that the pipeline does not (`tests/test_simulate.py`). This file is rewritten by `python workflows/deal-to-invoice/run.py`.", "",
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
        f"{cfg['generator']['finance_errors']['per_kind']} errors of each kind were injected into the finance store, each on its own invoice, then reconciliation ran at the end of the simulation. "
        "`two_on_one_deal` is an amount error on one invoice and a customer error on another invoice of the same deal. `plus_minus` is +10.00 on one invoice and -10.00 on another of the same deal, "
        "so the total of the deal does not move. Each overlapping case counts as two injected errors. Amounts are compared exactly, with no tolerance: `one_cent` is a 0.01 change.", "",
        table(["Injected error", "Injected", "Caught", "Missed"], rr + [("All kinds", tot[0], tot[1], tot[2])]), "",
        f"False alarms (a finding with no injected error and not a known rejection): {len(r['false_alarms'])}. "
        f"Known findings that were not injected: {r['known_rejected_findings']}, all of them invoices finance rejected, sitting in the dead-letter queue and tagged with it. "
        f"{r['silent_deleted_flagged_as_no_queue']} of {r['tally'].get('deleted', {}).get('injected', 0) + r['tally'].get('void', {}).get('injected', 0)} deleted or voided invoices were reported as missing from no queue, which is what a silent failure looks like.", "",
        "Zero misses and zero false alarms are what two pieces of code written together would give. Read them as: the code does what it was written to do on these cases. "
        "They are not an accuracy figure.", "",
        "## Limits", "",
        "- The gate checks format, not truth. Reconciliation compares finance with this build's own expected invoices, which come from the builder. "
        "A wrong builder (a wrong formula, a wrong VAT rate table, a wrong proration) passes reconciliation, because finance and the expectation agree and both are wrong. "
        "Only the oracle tests, a second calculation written apart from the builder, catch that (`tests/test_reconcile_monitor.py` pins the case). "
        "Reconciliation was not switched to take its totals from the oracle: the oracle gives exact fractions, not the cent amounts per invoice that finance holds, "
        "so comparing with it would need a tolerance that this check refuses.",
        "- Two different checks, with and without a tolerance. Reconciliation compares finance with the builder's own cent amounts, invoice by invoice, so two cent amounts must agree exactly and a cent is a finding. "
        "The chaos test (`tests/test_chaos.py`) compares the total net of each invoiced deal in finance with the oracle's total, which is in exact fractions. "
        "It allows half a cent per quote line, because the builder rounds each line to the cent and the sum of rounded lines can differ from the exact total by up to half a cent per line. "
        "The tolerance belongs to that second check only. It cannot hide a cent error in reconciliation, which has none.",
        "- Reconciliation compares net, VAT, gross, VAT rate, currency, customer, legal entity, VAT ID, period dates, payment terms, the invoice date of later periods and the due date, "
        "and treats a void or cancelled invoice as missing. It does not compare invoice lines, the PO number or the billing contact. A change in those passes.",
        "- The finance errors are injected by the same build, one per invoice, with two overlapping patterns. Real errors are less tidy and more varied.",
        "- A fix in the simulation always works. A fix that introduces a new gap is not simulated.", ""])
