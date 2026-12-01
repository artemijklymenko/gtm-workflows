# Readiness at close

All data is synthetic. The billing gaps, CRM edits, baseline lag and finance faults were generated or simulated by the same build that handles them. Nothing here is a real-world result.

## Scope

| Count | Deals |
| --- | --- |
| Closed-won deals in the shared data | 161 |
| Closed in the window | 126 |
| With an accepted quote (in scope) | 35 |
| Left out: no quote in the shared data | 91 |

Deals without a quote cannot be invoiced from this data, so they are not part of the build.

## Ready at close and the fix queue

| Measure | Count |
| --- | --- |
| Deals in scope | 35 |
| Ready at close | 13 |
| In the fix queue at close | 22 |
| Fix-queue rows (one per failed check) | 28 |

Deals by number of failed checks at close: 0 check(s): 13, 1 check(s): 17, 2 check(s): 4, 3 check(s): 1.

## Fix-queue rows by reason

| Reason | Rows | Owner role |
| --- | --- | --- |
| no_legal_entity | 5 | finance_ops |
| no_vat_id | 5 | finance_ops |
| no_po_number | 4 | account_manager |
| lines_do_not_add_up | 3 | sales_ops |
| currency_unsupported_or_mismatch | 2 | finance_ops |
| no_billing_contact | 2 | account_manager |
| no_payment_terms | 2 | sales_ops |
| no_term | 2 | sales_ops |
| bad_vat_id_format | 1 | finance_ops |
| billing_frequency_conflict | 1 | finance_ops |
| no_billing_frequency | 1 | sales_ops |

## Rows by owner role

| Owner role | Rows |
| --- | --- |
| account_manager | 6 |
| finance_ops | 14 |
| sales_ops | 8 |

## Time in the fix queue (simulated)

Fix delays are drawn from the ranges in `config.yaml` (assumption: calendar hours, every fix works). They are not measured.

| Measure | n | Median h | p90 h | Max h |
| --- | --- | --- | --- | --- |
| One fix-queue row | 28 | 54.2 | 105.0 | 115.8 |
| A deal, close to ready | 22 | 54.2 | 105.0 | 115.8 |

The full list is in `fix_queue.csv`.
