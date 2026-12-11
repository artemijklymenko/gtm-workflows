# Readiness at close

All data is synthetic. The billing gaps, CRM edits, baseline lag and finance faults were generated or simulated by the same build that handles them. Nothing here is a real-world result.

## Scope

| Count | Deals |
| --- | --- |
| Closed-won deals in the shared data | 161 |
| Closed before the window | 35 |
| Closed in the window (all of them enter the pipeline) | 126 |
| Of those, with an accepted quote | 35 |
| Of those, with no quote at all | 91 |
| Of those, with a quote that is not accepted | 0 |

A deal with no accepted quote fails the gate with the reason `no_accepted_quote` (owner role: sales_ops). It cannot be invoiced from this data and the simulation has no correction for it, so its fix row stays open. It is counted in every figure below.

## Ready at close and the fix queue

| Measure | Count |
| --- | --- |
| Deals in the window | 126 |
| Ready at close | 13 (10.3 percent of the window deals) |
| In the fix queue at close | 113 |
| Of those, no accepted quote | 91 |
| Of those, with an accepted quote and a fixable gap | 22 |
| Fix-queue rows (one per failed check) | 119 |
| Of those, on deals with an accepted quote | 28 |

Of the 35 deals with an accepted quote, 13 are ready at close and 22 wait for a fix (35 deals is a small sample).

Deals by number of failed checks at close: 0 check(s): 13, 1 check(s): 108, 2 check(s): 4, 3 check(s): 1.

## Fix-queue rows by reason

| Reason | Rows | Owner role |
| --- | --- | --- |
| no_accepted_quote | 91 | sales_ops |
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
| sales_ops | 99 |

## Time in the fix queue (simulated)

Fix delays are drawn from the ranges in `config.yaml` (assumption: calendar hours, every fix works). They are not measured. Rows with no correction (no accepted quote) are not in this table.

| Measure | n | Median h | p90 h | Max h |
| --- | --- | --- | --- | --- |
| One fix-queue row | 28 | 54.2 | 105.0 | 115.8 |
| A deal, close to ready | 22 | 54.2 | 105.0 | 115.8 |

The full list is in `fix_queue.csv`.

## Deal amount against the quote

The deal amount in the shared data is an annual recurring value after discount. The quote total adds the term and the one-time lines. The data design ties the quote's annual recurring value to the deal amount, not the quote total (`data/README.md`: the amount of a deal is annual recurring, one-time fees are on quotes only). A quote total is therefore expected to differ from the deal amount whenever the term is not 12 months or the quote has a one-time line. Counts below are on the raw shared data, 35 deals is a small sample.

| Comparison | More than 1 EUR apart | More than 10 percent apart |
| --- | --- | --- |
| Deal amount against quote total | 27 | 21 |
| Deal amount against quote annual recurring value | 2 | 0 |

Of the 35 deals, 3 have a term other than 12 months and 23 have a one-time line. The largest gap against the quote total is 80736.60 EUR on D00311 (deal amount 92249, quote total 11512.4, term 1 months). The annual recurring comparison above the check tolerance of 1.0 percent: 1.

The check in the gate compares the deal amount with the quote's annual recurring value rebuilt from the lines, with a tolerance of 1.0 percent. Its mode is `warn`: a difference is reported and nothing is blocked. Whether it should block is an open decision. The shared data does not make the quote and the deal amount equal by construction, only close, so a warning here is not a finding about the business.

## Invoice periods

The builder makes every invoice of a deal at close: 89 invoices in finance at the end of the default run, 56 of them dated in the future (status scheduled), and up to 13 for one deal. Real systems usually create each invoice at the start of its period or keep a schedule object.

Shortest billed periods in the data:

| Days | Net EUR | Deal | Period | Of |
| --- | --- | --- | --- | --- |
| 3 | 4469.04 | D00367 | 1 | 13 |
| 8 | 848.52 | D00683 | 13 | 13 |
| 15 | 4596.92 | D00402 | 1 | 5 |

A stub period can be as short as one day. Worked example: D00193 is billed quarterly. If its service started on 2026-03-31, the first invoice would cover 1 day and be EUR 3839.28, one of 5 invoices. There is no minimum-period rule: whether a stub below some length should be merged into the next period is an open decision.

Deals with a deal-amount warning at ready: 1: D00219: deal amount 30940, quote annual recurring 30529.71, difference 1.33 percent.
