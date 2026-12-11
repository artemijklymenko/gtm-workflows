# Flow report

Run on the synthetic data, as of 2026-11-30. All times are on the simulated clock (15-minute ticks, a 14:00 daily cut-off, vendor delays drawn from the ranges in `config.yaml`). They describe the simulation, not a real process.

## Orders by final path

A path is decided in this order: any exception row (a person had to act) first, then cancelled by the buyer, then never paid, then auto-fixed, then straight through.

| Path | Orders | Share of all orders |
|---|---|---|
| Straight through | 364 | 60.7% |
| Auto-fixed, no person | 104 | 17.3% |
| Needed a person | 119 | 19.8% |
| Cancelled by the buyer, no exception | 13 | 2.2% |
| Not paid | 0 | 0.0% |

78.0% of the 600 orders needed no person (straight through plus auto-fixed). Orders still in flight on 2026-11-30 count in their path so far.

## Time from payment, on the simulated clock

Orders with no exception only, then all orders. Hours, nearest-rank percentiles. The wait for the 14:00 cut-off is most of the time to submission by design.

| Measure | Orders | Median | 90th percentile | Longest |
|---|---|---|---|---|
| Payment to vendor submission, no exception | 465 | 16.8 | 23.0 | 70.8 |
| Payment to vendor submission, all | 562 | 17.8 | 48.5 | 309.2 |
| Payment to shipped, no exception | 443 | 97.5 | 127.5 | 182.5 |
| Payment to shipped, all | 534 | 100.0 | 144.0 | 386.2 |

## Exceptions by reason

| Reason code | Owner | Raised | Closed | Open at the end | Median hours waited (closed) | Longest open, hours |
|---|---|---|---|---|---|---|
| PAYMENT_NOT_CAPTURED | finance | 17 | 12 | 5 | 12.0 | 2050.5 |
| ADDR_POSTCODE_MISSING | customer | 15 | 12 | 3 | 67.0 | 1422.8 |
| NAME_TOO_LONG | customer | 14 | 13 | 1 | 70.0 | 1354.5 |
| PERSONALISATION_COUNT | customer | 12 | 10 | 2 | 76.0 | 2145.8 |
| PHOTO_REF_MISSING | customer | 10 | 9 | 1 | 82.0 | 14.8 |
| OUT_OF_STOCK | support | 9 | 8 | 1 | 210.0 | 1115.0 |
| COUNTRY_NOT_SHIPPED | support | 6 | 6 | 0 | 10.0 | n/a |
| CUSTOMS_MISSING | customer | 6 | 6 | 0 | 53.0 | n/a |
| DOUBLE_PAYMENT | finance | 6 | 6 | 0 | 21.0 | n/a |
| EDIT_AFTER_SUBMISSION | support | 6 | 6 | 0 | 24.0 | n/a |
| ACCOUNT_NOT_FOUND | support | 4 | 4 | 0 | 7.0 | n/a |
| VENDOR_REJECTED_LINE | support | 4 | 4 | 0 | 14.0 | n/a |
| CANCEL_TOO_LATE | finance | 3 | 3 | 0 | 21.0 | n/a |
| DUPLICATE_STAFF_NO | customer | 3 | 3 | 0 | 72.0 | n/a |
| PAYMENT_AMOUNT_MISMATCH | finance | 3 | 3 | 0 | 15.0 | n/a |
| QTY_OUT_OF_RANGE | support | 3 | 3 | 0 | 15.0 | n/a |
| STAFF_NO_FORMAT | customer | 3 | 3 | 0 | 51.0 | n/a |
| TRACKING_CONFLICT | support | 1 | 1 | 0 | 2.0 | n/a |

Three reasons make up 36.8% of the 125 exceptions. People answer on the delays in `inputs/resolutions.jsonl`, which are generated, so the waits describe those delays and not real support teams.

## Vendor side

- Batch files cut: 90, carrying 684 lines in total (a redriven line is counted each time it is cut).
- Vendor calls: 2311, of which 94 failed (unreachable, or the answer was lost).
- Lines that went to the holding list at some point: 23.
- Lines recorded as submitted after a restart or a lost answer, found by looking the key up: 20.
- Most vendor jobs for one key, with a vendor that honours keys: 1.
- The same run against a vendor that ignores keys: most jobs for one key 1, orders shipped 534, exceptions 125.

## Reconciliation findings, all days

| Check | Findings | Still open at the end |
|---|---|---|
| paid_not_submitted | 11 | 0 |
| shipped_more_than_ordered | 2 | 2 |
| shipped_with_no_order | 1 | 1 |
| stuck_in_state | 37 | 13 |
| submitted_not_acknowledged | 19 | 0 |
| vendor_unreadable | 3 | 0 |

## Monitor alerts

| Signal | Started | Cleared | Detail |
|---|---|---|---|
| vendor_error_rate | 2026-10-08T16:00:00 | 2026-10-10T00:00:00 | 0.26 against a limit of 0.25 |
| exceptions_waiting | 2026-10-14T09:00:00 | 2026-10-15T13:00:00 | 10.00 against a limit of 10 |
| exceptions_waiting | 2026-10-15T20:00:00 | still open | 10.00 against a limit of 10 |
| vendor_error_rate | 2026-11-12T15:00:00 | 2026-11-15T06:00:00 | 0.31 against a limit of 0.25 |
| queue_age_hours | 2026-11-13T17:00:00 | 2026-11-14T14:00:00 | 27.00 against a limit of 26 |

## Which rule earns its place least

Complexity here is the number of lines in `fulfil/*.py` and `config.yaml` that mention the rule or fix, or its helpers. Firing is how many exception rows or applied fixes it produced. Lowest firing per line first, and on a tie the one that fired least. A rule marked as a guard is not offered as the cut, because it stops a value that the batch builder cannot read.

| Rule or fix | Fired | Lines that mention it | Fired per line |
|---|---|---|---|
| QTY_OUT_OF_RANGE (guard) | 3 | 9 | 0.33 |
| PAYMENT_AMOUNT_MISMATCH | 3 | 6 | 0.50 |
| OUT_OF_STOCK | 9 | 18 | 0.50 |
| STAFF_NO_FORMAT | 3 | 5 | 0.60 |
| ACCOUNT_NOT_FOUND | 4 | 6 | 0.67 |
| DUPLICATE_STAFF_NO | 3 | 3 | 1.00 |
| CUSTOMS_MISSING | 6 | 5 | 1.20 |
| DOUBLE_PAYMENT | 6 | 4 | 1.50 |
| title_case_name | 28 | 9 | 3.11 |
| upper_postcode | 15 | 3 | 5.00 |
| normalise_country | 25 | 5 | 5.00 |
| trim_whitespace | 52 | 7 | 7.43 |
