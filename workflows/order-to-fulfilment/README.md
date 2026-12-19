# Order to fulfilment

*Paid shop orders reach the print vendor and ship, and people only see the broken ones*

**From my work.** I automated print orders coming in through Shopify so that people step in only when an order needs them, cutting turnaround from weeks to hours.

## What this does for a revenue team

Nethbrook sells badge kits and clock-in terminals through its web shop. One person used to check paid orders by eye, email a spreadsheet to the print vendor and type tracking numbers back. This build does that path on its own. Clean orders go to the vendor in one daily batch. Small slips are fixed and logged. Orders that need a decision go to an exceptions queue with a reason, an owner and a suggested fix.

## In short

- Rule: a paid order goes to the vendor only if every check passes. Each line carries one key, so a repeat request is never a second job.
- Boundary: only four safe fixes are applied, and each is logged. Refunds are out of scope. Everything else that fails a check goes to a person.
- Decision for a team: the daily cut-off time, the badge template limits (28 characters for a name, 32 for a role line) and the stock policy for an out of stock terminal.
- Result on the synthetic data: 77.5% of 600 orders needed no person, 121 went to the exceptions queue, and the vendor held one job per key.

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

Each box is one step. Anything that fails a check leaves the main path through the exceptions queue.

## What it found

- Of 600 orders, 361 went straight through, 104 were auto-fixed, 121 needed a person and 14 were cancelled by the buyer.
- Of 125 planted problems, 125 were caught, 0 missed and 6 false alarms (five late payments flagged at 48 hours, one stock flag).
- The postcode rule checks the shape for the country only, so a well-formed postcode that does not belong to the city would pass.
- 94 of 2311 vendor calls failed. 18 lines were recovered by looking their key up. With the lookup switched off, a vendor that ignores keys held 2 jobs for 18 keys.
- The median time from payment to vendor submission was 16.5 hours, of which 16.0 is waiting for the 14:00 cut-off. The figure is set by the batch schedule, not by the build.
- One rule, the unknown-account check, raised 4 rows in 600 orders and all 4 were closed with nothing changed. It is the step to cut.

## Limits

- The data is synthetic and the company invented. Nothing here is a real-world result, and the shop and vendor stand-ins were written by the same author as the pipeline.
- People are simulated by answer delays. The waits describe those delays, not a support team.
- Refunds are out of scope. A paid order cancelled before the vendor has it raises no queue row, so finance would have to find the refund elsewhere.
- State lives in SQLite. If that file were lost while the vendor kept its jobs, a vendor that ignores keys would receive the lines again.
- There is no business calendar and one time zone. Address checks look at presence, country and postcode shape only.
- Reconciliation reads the vendor through the same connection, so it is blind during an outage. The hourly monitor covers that gap.

## In a real stack

The order events would come from the web shop (Shopify), the batch file and tracking numbers would pass through the print vendor's portal or file feed, and customer messages would go out through a customer messaging tool. The exceptions queue and the daily reconciliation would live in a workflow automation tool (n8n or Make). Operations would own it, with support for the queue and finance for payment problems.

## Run it

```
python workflows/order-to-fulfilment/run.py
python -m pytest workflows/order-to-fulfilment -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/FLOW.md](reports/FLOW.md), [reports/RUNBOOK.md](reports/RUNBOOK.md)
