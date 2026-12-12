# Validation

All data is synthetic. Every gap, edit and finance-side error below was injected by the same build that detects it. The generator and the checks were written together, so this is a check of the code against its own test data. It is not blind and not independent, and it says nothing about how often these problems occur in real systems. The injection rates are in `config.yaml` and were chosen to give enough cases to count.

The answer files are `answer/injected_problems.csv` and `answer/finance_errors.csv`. Only this validation reads them. Tests prove that the pipeline does not (`tests/test_simulate.py`). This file is rewritten by `python workflows/deal-to-invoice/run.py`.

## 1. Readiness gate against the injected gaps

Counted per deal and reason, on the 35 deals that have an accepted quote (the 91 deals without one are not part of this table: 91 of 91 fail with `no_accepted_quote`, which follows directly from the quote status, so that count is a tautology). A failure is expected when a gap was injected that the gate is built to see (26), or when the shared data itself has the gap (2: a blank payment term on a quote, not injected).

| Measure | Count |
| --- | --- |
| Expected failures | 28 |
| Caught | 28 |
| Missed | 0 |
| False alarms (failure with no gap behind it) | 0 |
| Deals with at least one expected failure | 22 |
| Of those, flagged at close | 22 |
| Deals with no expected failure that were flagged | 0 |

Missed: none.
False alarms: none.

| Reason | Injected | In the shared data | Caught | Missed | False alarms |
| --- | --- | --- | --- | --- | --- |
| bad_vat_id_format | 1 | 0 | 1 | 0 | 0 |
| billing_frequency_conflict | 1 | 0 | 1 | 0 | 0 |
| currency_unsupported_or_mismatch | 2 | 0 | 2 | 0 | 0 |
| lines_do_not_add_up | 3 | 0 | 3 | 0 | 0 |
| no_billing_contact | 2 | 0 | 2 | 0 | 0 |
| no_billing_frequency | 1 | 0 | 1 | 0 | 0 |
| no_legal_entity | 5 | 0 | 5 | 0 | 0 |
| no_payment_terms | 0 | 2 | 2 | 0 | 0 |
| no_po_number | 4 | 0 | 4 | 0 | 0 |
| no_term | 2 | 0 | 2 | 0 | 0 |
| no_vat_id | 5 | 0 | 5 | 0 | 0 |

### Gaps the gate cannot see, by design

4 injected problems are well formed but wrong (a stale contact email, a VAT ID with a valid format that is not the customer's): wrong_contact_valid_email 3, wrong_vat_id_valid_format 1. They are not counted as misses above. They sit on 3 deals, and 3 of those deals were invoiced with the problem. Finding them needs a registry lookup or a bounce signal, which are not built.

## 2. Reconciliation against injected finance-side errors

21 runs (the default seed and seeds 1 to 20) at the default fault rates. After each run, 3 errors of each kind were injected into the finance store, each on its own invoice, then reconciliation ran at the end of the simulation. `two_on_one_deal` is an amount error on one invoice and a customer error on another invoice of the same deal. `plus_minus` is +10.00 on one invoice and -10.00 on another of the same deal, so the total of the deal does not move. Each overlapping case counts as two injected errors. Amounts are compared exactly, with no tolerance: `one_cent` is a 0.01 change.

| Injected error | Injected | Caught | Missed |
| --- | --- | --- | --- |
| deleted | 63 | 63 | 0 |
| duplicate | 63 | 63 | 0 |
| amount | 63 | 63 | 0 |
| customer | 63 | 63 | 0 |
| orphan | 63 | 63 | 0 |
| one_cent | 63 | 63 | 0 |
| currency | 63 | 63 | 0 |
| vat_rate | 63 | 63 | 0 |
| vat_amount | 63 | 63 | 0 |
| entity | 63 | 63 | 0 |
| vat_id | 63 | 63 | 0 |
| period_dates | 63 | 63 | 0 |
| due_date | 63 | 63 | 0 |
| void | 63 | 63 | 0 |
| two_on_one_deal | 126 | 126 | 0 |
| plus_minus | 120 | 120 | 0 |
| All kinds | 1128 | 1128 | 0 |

False alarms (a finding with no injected error and not a known rejection): 0. Known findings that were not injected: 113, all of them invoices finance rejected, sitting in the dead-letter queue and tagged with it. 126 of 126 deleted or voided invoices were reported as missing from no queue, which is what a silent failure looks like.

Zero misses and zero false alarms are what two pieces of code written together would give. Read them as: the code does what it was written to do on these cases. They are not an accuracy figure.

## Limits

- The gate checks format, not truth. Reconciliation compares finance with this build's own expected invoices, which come from the builder. A wrong builder (a wrong formula, a wrong VAT rate table, a wrong proration) passes reconciliation, because finance and the expectation agree and both are wrong. Only the oracle tests, a second calculation written apart from the builder, catch that (`tests/test_reconcile_monitor.py` pins the case). Reconciliation was not switched to take its totals from the oracle: the oracle gives exact fractions, not the cent amounts per invoice that finance holds, so comparing with it would need a tolerance that this check refuses.
- Two different checks, with and without a tolerance. Reconciliation compares finance with the builder's own cent amounts, invoice by invoice, so two cent amounts must agree exactly and a cent is a finding. The chaos test (`tests/test_chaos.py`) compares the total net of each invoiced deal in finance with the oracle's total, which is in exact fractions. It allows half a cent per quote line, because the builder rounds each line to the cent and the sum of rounded lines can differ from the exact total by up to half a cent per line. The tolerance belongs to that second check only. It cannot hide a cent error in reconciliation, which has none.
- Reconciliation compares net, VAT, gross, VAT rate, currency, customer, legal entity, VAT ID, period dates, payment terms, the invoice date of later periods and the due date, and treats a void or cancelled invoice as missing. It does not compare invoice lines, the PO number or the billing contact. A change in those passes.
- The finance errors are injected by the same build, one per invoice, with two overlapping patterns. Real errors are less tidy and more varied.
- A fix in the simulation always works. A fix that introduces a new gap is not simulated.
