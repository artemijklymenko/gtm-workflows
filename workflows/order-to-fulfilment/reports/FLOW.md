# Flow report

Run on the synthetic data, as of 2026-11-30. All times are on the simulated clock (15-minute ticks, a 14:00 daily cut-off, vendor delays drawn from the ranges in `config.yaml`). They describe the simulation, not a real process.

## Orders by final path

A path is decided in this order: any exception row (a person had to act) first, then cancelled by the buyer, then never paid, then auto-fixed, then straight through.

| Path | Orders | Share of all orders |
|---|---|---|
| Straight through | 361 | 60.2% |
| Auto-fixed, no person | 104 | 17.3% |
| Needed a person | 121 | 20.2% |
| Cancelled by the buyer, no exception | 14 | 2.3% |
| Not paid | 0 | 0.0% |

77.5% of the 600 orders needed no person (straight through plus auto-fixed). Orders still in flight on 2026-11-30 count in their path so far.

## Time from payment, on the simulated clock

Orders with no exception only, then all orders. Hours, nearest-rank percentiles. The wait for the daily cut-off is most of the time to submission, by design: a paid order waits for the next batch. No comparison with any manual process is made or implied. Payment to shipped is mostly the vendor delay ranges in `config.yaml`.

| Measure | Orders | Median | 90th percentile | Longest |
|---|---|---|---|---|
| Payment to vendor submission, no exception | 462 | 16.5 | 23.0 | 70.8 |
| Payment to vendor submission, all | 561 | 18.0 | 49.0 | 309.2 |
| Payment to shipped, no exception | 440 | 97.2 | 128.8 | 183.0 |
| Payment to shipped, all | 535 | 101.8 | 151.5 | 399.2 |

For orders with no exception, the median wait from payment to the next 14:00 cut-off is 16.0 hours. The median from the cut-off to the recorded submission is 0.0 hours.

## Exceptions by reason

The waits below are set by the scripted answer delays in `inputs/resolutions.jsonl`. They describe the simulation. They are not a result about any support team.

| Reason code | Owner | Raised | Closed | Open at the end | Median hours waited (closed) | Longest open, hours |
|---|---|---|---|---|---|---|
| PAYMENT_NOT_CAPTURED | finance | 17 | 12 | 5 | 15.0 | 2050.5 |
| ADDR_POSTCODE_MISSING | customer | 15 | 12 | 3 | 67.0 | 1422.8 |
| NAME_TOO_LONG | customer | 14 | 12 | 2 | 76.0 | 1417.5 |
| PERSONALISATION_COUNT | customer | 12 | 10 | 2 | 72.0 | 1112.8 |
| PHOTO_REF_MISSING | customer | 10 | 9 | 1 | 82.0 | 14.8 |
| OUT_OF_STOCK | support | 9 | 8 | 1 | 210.0 | 1114.0 |
| COUNTRY_NOT_SHIPPED | support | 6 | 6 | 0 | 9.0 | n/a |
| CUSTOMS_MISSING | customer | 6 | 6 | 0 | 24.0 | n/a |
| DOUBLE_PAYMENT | finance | 6 | 6 | 0 | 11.0 | n/a |
| EDIT_AFTER_SUBMISSION | support | 6 | 6 | 0 | 5.0 | n/a |
| ACCOUNT_NOT_FOUND | support | 4 | 4 | 0 | 15.0 | n/a |
| VENDOR_REJECTED_LINE | support | 4 | 4 | 0 | 10.0 | n/a |
| ADDR_POSTCODE_FORMAT | customer | 3 | 3 | 0 | 57.0 | n/a |
| DUPLICATE_STAFF_NO | customer | 3 | 3 | 0 | 33.0 | n/a |
| PAYMENT_AMOUNT_MISMATCH | finance | 3 | 3 | 0 | 25.0 | n/a |
| QTY_OUT_OF_RANGE | support | 3 | 3 | 0 | 11.0 | n/a |
| STAFF_NO_FORMAT | customer | 3 | 3 | 0 | 84.0 | n/a |
| CANCEL_TOO_LATE | finance | 2 | 2 | 0 | 8.0 | n/a |
| TRACKING_CONFLICT | support | 1 | 1 | 0 | 12.0 | n/a |

Three reasons make up 36.2% of the 127 exceptions. People answer on the delays in `inputs/resolutions.jsonl`, which are generated, so the waits describe those delays and not real support teams.

## Vendor side

- Batch files cut: 90, carrying 684 lines in total (a redriven line is counted each time it is cut).
- Vendor calls: 2311, of which 94 failed (unreachable, or the answer was lost).
- Lines that went to the holding list at some point: 24.
- Lines recorded as submitted after a restart or a lost answer, found by looking the key up: 18.
- Most vendor jobs for one key, with a vendor that honours keys: 1.
- The same run against a vendor that ignores keys: most jobs for one key 1, orders shipped 535, exceptions 127.
- Negative control: the same keys-ignored run with the lookup before a resend switched off. Most jobs for one key 2, 18 keys with more than one job, 669 jobs for 651 keys. The pipeline's lookup, not the vendor stand-in, is what keeps the count at one.

## Reconciliation findings, all days

| Check | Findings | Still open at the end |
|---|---|---|
| paid_not_submitted | 11 | 0 |
| shipped_more_than_ordered | 2 | 2 |
| shipped_with_no_order | 1 | 1 |
| stuck_in_state | 33 | 12 |
| submitted_not_acknowledged | 20 | 0 |
| vendor_unreadable | 3 | 0 |

## Monitor alerts

| Signal | Started | Cleared | Detail |
|---|---|---|---|
| vendor_error_rate | 2026-10-08T16:00:00 | 2026-10-10T00:00:00 | 0.26 against a limit of 0.25 |
| exceptions_waiting | 2026-10-17T15:00:00 | 2026-11-06T13:00:00 | 10.00 against a limit of 10 |
| exceptions_waiting | 2026-11-07T08:00:00 | 2026-11-08T21:00:00 | 10.00 against a limit of 10 |
| exceptions_waiting | 2026-11-09T17:00:00 | 2026-11-10T01:00:00 | 10.00 against a limit of 10 |
| exceptions_waiting | 2026-11-10T19:00:00 | 2026-11-14T10:00:00 | 10.00 against a limit of 10 |
| vendor_error_rate | 2026-11-12T15:00:00 | 2026-11-15T06:00:00 | 0.31 against a limit of 0.25 |
| queue_age_hours | 2026-11-13T17:00:00 | 2026-11-14T14:00:00 | 27.00 against a limit of 26 |
| exceptions_waiting | 2026-11-19T19:00:00 | still open | 10.00 against a limit of 10 |

## The step to cut, as a judgement

This is a judgement, not a score. Counting how often a rule fires says little about what it protects, so the table gives the facts a reader needs to disagree. Only rules that do not block the order are candidates, because a blocking rule stops a bad order from reaching the vendor.

| Reason code | Rows raised | Blocks the order | Closed by acknowledgement alone |
|---|---|---|---|
| DOUBLE_PAYMENT | 6 | no | 6 |
| EDIT_AFTER_SUBMISSION | 6 | no | 6 |
| ACCOUNT_NOT_FOUND | 4 | no | 4 |
| CANCEL_TOO_LATE | 2 | no | 2 |
| TRACKING_CONFLICT | 1 | no | 1 |
| PAYMENT_NOT_CAPTURED | 17 | no | 0 |
| ADDR_POSTCODE_FORMAT | 3 | yes | 0 |
| ADDR_POSTCODE_MISSING | 15 | yes | 0 |
| COUNTRY_NOT_SHIPPED | 6 | yes | 0 |
| CUSTOMS_MISSING | 6 | yes | 0 |
| DUPLICATE_STAFF_NO | 3 | yes | 0 |
| NAME_TOO_LONG | 14 | yes | 0 |
| OUT_OF_STOCK | 9 | yes | 0 |
| PAYMENT_AMOUNT_MISMATCH | 3 | yes | 0 |
| PERSONALISATION_COUNT | 12 | yes | 0 |
| PHOTO_REF_MISSING | 10 | yes | 0 |
| QTY_OUT_OF_RANGE | 3 | yes | 0 |
| STAFF_NO_FORMAT | 3 | yes | 0 |
| VENDOR_REJECTED_LINE | 4 | yes | 0 |

Judgement: cut ACCOUNT_NOT_FOUND. It never holds an order, and every row it raised was closed by someone acknowledging it, with nothing changed on the order. The other rules closed by acknowledgement alone each point to money or a vendor follow-up (a refund, a reprint, a return, a tracking number) that someone must act on.
