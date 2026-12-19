The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

Nethbrook sells personalised staff ID badge kits and wall-mounted clock-in terminals through its web shop. One person used to export the paid orders, check them by eye, email a spreadsheet to the print vendor and type tracking numbers back. Orders waited for that person.

This build does that path on its own. Clean orders go to the vendor in one daily batch. Small formatting slips are fixed and logged. Orders that need a decision go to an exceptions queue with a reason, an owner (support, finance or the customer) and a suggested fix. Support gets a queue it can act on without opening another system. Finance gets the payment problems. Operations gets a daily reconciliation and a runbook.

## The workflow on one page

```mermaid
flowchart TD
    A[Shop events: created, paid, edited, cancelled] --> B[Intake: one effect per event id, early events held]
    B --> C[Order state machine]
    C --> D[Safe fixes, logged]
    D --> E{Rules pass?}
    E -- no --> F[Exceptions queue: owner, reason, fix]
    F -- person fixes or cancels --> D
    E -- yes --> G[Print data per badge]
    G --> H[Daily cut-off: one batch file, one key per line]
    H --> V{Vendor answers?}
    V -- no --> J[Retry with backoff, then holding list]
    J --> H
    V -- yes --> K[Production, part shipped, shipped]
    K --> L[Customer messages file]
    C --> M[Daily reconciliation and hourly monitor]
```

## See it run

A clean order, SO-10428, two badges for a customer in Valencia. Paid at 17:45, validated at once, cut into the 14:00 batch the next day.

```
SO-10428,awaiting_payment,validated,2026-11-16T17:45:00,validation passed
SO-10428,validated,queued,2026-11-16T17:45:00,lines queued for the vendor
SO-10428,queued,submitted,2026-11-17T14:00:00,vendor progress
SO-10428,in_production,shipped,2026-11-21T01:00:00,vendor progress
2026-11-17,SO-10428:1:r1,BADGE,SO-10428,1,BADGE-STD,2,1,STD-86x54,Kaia Zarvek,Field technician,49838,ph/0428/0101.jpg,,,,,,,,SO-10428 L1 badge 1/2: Kaia Zarvek | Field technician | no. 49838 | ph/0428/0101.jpg | STD-86x54
SO-10428,A0392,shipped,2026-11-21T01:00:00,TRK-1CBADBD3
```

The key `SO-10428:1:r1` is an idempotency key: a label sent with every request so that the vendor can tell a repeat from a new request. A broken order, SO-10573, has a name of 31 characters on a 28 character template. It is held, and the queue row says what to ask for.

```
X00001,SO-10573,A0200,NAME_TOO_LONG,customer,yes,2026-09-01T18:30:00,resolved,2026-09-05T22:30:00,100.0,"line 1 row 1 | Millbrook Yard Freight | 4 x BADGE-STD to Lille, France","Name is 31 characters, the template allows 28. Proposed name: ""Ilan L."". Ask the buyer to confirm it.",condition cleared: the data now passes
SO-10573,awaiting_payment,held,2026-09-01T18:30:00,blocking exception open
SO-10573,held,validated,2026-09-05T22:30:00,validation passed
SO-10573,in_production,shipped,2026-09-08T21:00:00,vendor progress
```

## Results on the test data

The data is synthetic. Nethbrook is invented, and the shop, the vendor and the people who answer exceptions are all stand-ins.

- Of 600 orders, 361 went straight through, 104 were auto-fixed, 121 needed a person and 14 were cancelled by the buyer. That is 77.5% with nobody touching them.
- For orders with no exception, the median time from payment to vendor submission was 16.5 hours and the 90th percentile 23.0. Of that, a median of 16.0 hours is waiting for the next 14:00 cut-off, so the figure is set by the batch schedule and is not a comparison with any manual process. Median payment to shipped was 97.2 hours. These describe the simulated clock and the configured vendor delays, not a result.
- 127 exceptions were raised. Three reasons make up 36.2% of them. 14 were still open at the end, because nobody in the simulation acted on them.
- Of 125 planted problems, 125 were caught, 0 missed and 6 false alarms (five late payments flagged at 48 hours, one stock flag). The postcode rule checks the shape for the country only, so a well-formed postcode that does not belong to the city would pass.
- 94 of 2311 vendor calls failed. 24 lines passed through the holding list and 18 lines were recovered by looking their key up. The vendor held at most 1 job per key with a vendor that honours keys and 1 with one that ignores them. With the pipeline's lookup switched off, the keys-ignoring vendor held 2 jobs for 18 keys, so the lookup is what keeps the count at one.
- Reconciliation raised 70 findings over the run and the monitor opened 8 alerts, including both vendor outages.

![Orders by final path](../reports/charts/orders_by_path.png)
![Exceptions by reason](../reports/charts/exceptions_by_reason.png)

## How the parts work

| Part | What it does | Where |
|---|---|---|
| Intake | Stores each event once by id, holds early events, quarantines bad lines | `fulfil/pipeline.py` |
| State machine | Eleven states, allowed moves in config, refused moves counted | `fulfil/states.py`, `config.yaml` |
| Rules and fixes | Rule catalogue with owner and fix text, four safe fixes | `fulfil/validate.py` |
| Print data | One row per badge with a preview line, one key per line | `fulfil/printspec.py` |
| Batches | Daily cut-off, retries on a simulated clock, holding list, SQLite state | `fulfil/pipeline.py` |
| Vendor stand-in | Both key modes, nine injected faults | `fulfil/vendor.py` |
| Reconciliation, monitor | Six daily checks, three hourly signals | `fulfil/recon.py`, `fulfil/monitor.py` |
| Reports | Flow, validation, runbook, charts | `fulfil/reports.py`, `fulfil/validation.py` |

## Run it

```
pip install -r workflows/order-to-fulfilment/requirements.txt
python workflows/order-to-fulfilment/run.py
python -m pytest workflows/order-to-fulfilment -q
```

A run takes about 15 seconds and the tests about 30 on a quiet two-core machine. See [RUNNING](../../../docs/RUNNING.md), [GLOSSARY](../../../docs/GLOSSARY.md) and [the company brief](../../../company/README.md).

## When it stops working

The full list, with the test for each row, is in `reports/RUNBOOK.md`.

| Feed or output | What goes wrong | What the build does | Check first |
|---|---|---|---|
| Shop events | File missing, a bad line, a repeat, an early event | Clear message and exit code 2, quarantine row, no second effect, held until the create arrives | `out/quarantine.csv` |
| Vendor connection | Unreachable | Retries at 30, 60, 120, 240 and 480 minutes, then the holding list, then a redrive at each cut-off | `out/holding_list.csv`, `out/alerts.csv` |
| Vendor answer | Named bad line, or answer lost | Only the named lines held. A lost answer is found again by key | the exception row |
| Pipeline process | Killed between two steps of a submit | Restart looks each key up before sending, so one job per key | nothing to clean up |
| Batch file | Lost after the cut | Rewritten from the stored lines | `out/vendor_batches/` |
| Customer messages | The same event twice | One row per order, kind and detail | `out/notifications.csv` |
| Exceptions queue | The same problem found twice | One row per order, code and subject | `out/exceptions.csv` |

## The step to cut

The unknown-account check (`ACCOUNT_NOT_FOUND`). This is a judgement, not a score. It raised 4 rows in 600 orders, it never holds an order, and all 4 rows were closed by someone acknowledging them with nothing changed on the order. The other rules that end in an acknowledgement each point to money or a vendor follow-up (a refund, a reprint, a return, a tracking number). Cutting this one removes a queue row and a rule, and the orders ship the same. `reports/FLOW.md` lists every rule with the facts behind the call, so a reader can pick a different one. Firing counts alone were not used, because a rule that fires rarely, such as the payment amount check, can guard the most money.

## Limits

- The data is synthetic and the company invented. Nothing here is a real-world result, and the shop and vendor stand-ins were written by the same author as the pipeline.
- People are simulated by answer delays in `inputs/resolutions.jsonl`. The waits describe those delays, not a support team.
- State lives in SQLite. If that file were lost while the vendor kept its jobs, a vendor that ignores keys would receive the lines again.
- Reconciliation reads the vendor through the same connection, so it is blind during an outage. The monitor does not read the vendor and covers that gap.
- There is no business calendar and one time zone. The cut-off runs seven days a week. Address checks look at presence, country and postcode shape only, with no postcode database.
- Refunds are out of scope. A paid order that the buyer cancels before the vendor has it, or a payment that arrives after a cancellation, raises no queue row. Finance would have to find the refund elsewhere.

## Decisions a team would need to make

1. The cut-off time, and whether weekends count.
2. The badge template limits (28 characters for a name, 32 for a role line), and who approves a shortened name.
3. Whether an order paid twice proceeds (the default here) or waits for a refund.
4. How long to wait for a payment before flagging it (48 hours here) and whether to cancel unpaid orders on their own.
5. The retry schedule, the number of redrives (three) and who owns the holding list.
6. Whether the title-case fix stays, and which names it must leave alone.
7. The stock policy for an out of stock terminal: backorder, split shipment or cancel.
8. The customs fields needed outside the EU, and who collects them.
9. The quantity bounds (1 to 500) and the amount tolerance (one cent).
10. Which messages go to the customer, and in which language.
11. Who owns the refund when a paid order is cancelled before the vendor has it, and whether the pipeline should raise a finance row for it.

## What broke while building it

- A separate review found that the suite took about 135 seconds and the run about 45 seconds of processor time, mostly full table scans on every 15-minute tick and a second full simulation with observers nobody read. Indexes, an early exit when an exception row exists and a keys-ignored run without observers brought the run to about 15 seconds and the suite to about 30, with every output file unchanged.
- The one-job-per-key claim was tested by removing the pipeline's own protection in a scratch copy and by killing the process for real (not only by a raised exception) at each of five points, in both vendor modes. Removing the lookup, or the persisted attempting marker, failed tests, so the stand-in was not doing the work. The run now also reports a negative control: with the lookup blind, the keys-ignoring vendor holds 2 jobs for 18 keys.
- The review found no rule for postcode shape, so three planted wrong postcodes passed and the headline counted only planted problems that had a rule. A shape rule for all fifteen destinations was added and the wrong-shape plants now vary by country.
- A malformed order (text where the address block belongs) raised a second error inside the error handler and sat in awaiting payment with no queue row. It is now held with a reason. A payment on a cancelled order, or a cancelled paid order, still raises no refund row. That gap is listed under Limits.
- The time figures were reworded: the median 16.5 hours to submission is almost all waiting for the 14:00 cut-off (16.0 hours), the chart title says so, and exception waits are labelled as scripted delays. The step to cut was a count of firings per line of code, and is now a stated judgement with its facts. A list of real vendor names in a doc test was removed.
