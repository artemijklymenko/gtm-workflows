# Validation

All data is synthetic. Every gap, edit and finance-side error below was injected by the same build that detects it. The generator and the checks were written together, so this is a check of the code against its own test data. It is not blind and not independent, and it says nothing about how often these problems occur in real systems. The injection rates are in `config.yaml` and were chosen to give enough cases to count.

The answer files are `answer/injected_problems.csv` and `answer/finance_errors.csv`. Only this validation reads them. Tests prove that the pipeline does not (`tests/test_simulate.py`). This file is rewritten by `python deal-to-invoice/run.py`.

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

21 runs (the default seed and seeds 1 to 20) at the default fault rates. After each run, 3 errors of each kind were injected into the finance store, then reconciliation ran at the end of the simulation.

| Injected error | Injected | Caught | Missed |
| --- | --- | --- | --- |
| deleted | 63 | 63 | 0 |
| duplicate | 63 | 63 | 0 |
| amount | 63 | 63 | 0 |
| customer | 63 | 63 | 0 |
| orphan | 63 | 63 | 0 |
| All kinds | 315 | 315 | 0 |

False alarms (a finding with no injected error and not a known rejection): 0. Known findings that were not injected: 113, all of them invoices finance rejected, sitting in the dead-letter queue and tagged with it. 63 of 63 deleted invoices were reported as missing from no queue, which is what a silent failure looks like.

Zero misses and zero false alarms are what two pieces of code written together would give. Read them as: the code does what it was written to do on these cases. They are not an accuracy figure.

## Limits

- The gate checks format, not truth. The reconciliation compares finance with this build's own expected invoices, so a mistake in the builder would appear on both sides. The builder is checked separately against a second calculation, written apart from it, in the tests.
- The finance errors are five simple kinds injected one at a time on different deals. Real errors overlap and are less tidy.
- A fix in the simulation always works. A fix that introduces a new gap is not simulated.
