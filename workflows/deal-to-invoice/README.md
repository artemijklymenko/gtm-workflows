# From closed-won to issued invoice, built to survive the integration breaking

## What this does for a revenue team

At Nethbrook (fictional, EUR) a deal closes in the CRM and, later, someone in Finance types an invoice by hand. This build replaces the typing. A readiness gate checks at close that the deal has what an invoice needs. A builder works out the invoices. A sender hands them to finance and retries after failures. A daily reconciliation compares what should have been invoiced with what finance holds, and a monitor alerts when invoices queue up. Sales ops gets a list of what to fix before a deal can be billed, and finance gets invoices it did not have to type. The build is tested by breaking the link on purpose. If the sync stops: [`reports/RUNBOOK.md`](reports/RUNBOOK.md).

## In short

- Rule: a closed deal is invoiced only if it passes the readiness gate at close. Each failure becomes a fix-queue row with an owner role, and a blank is never filled.
- Boundary: each invoice carries one idempotency key, and after a timeout the sender looks up by key before it sends again. Retries stop at 6 attempts. The monitor alerts at a queue age of 120 minutes or an error rate of 50 percent.
- Decision for a team: whether finance honours keys (the duplicate defense depends on it), whether first-period proration stays, and which gate checks block rather than warn.
- Result on the synthetic data: 13 of 126 closed deals were ready at close, because 91 have no accepted quote in the generated data. All 84 fault runs held every invariant. With finance ignoring keys, duplicate delivery by finance made 213 extra invoices and reconciliation reported all 213.

## Limits

- Synthetic data on an invented company. Nothing here is a real-world result, and nothing claims time saved.
- The faults and gaps were injected by the same build that detects them, so catching them shows the code agrees with its own test data, not that it would catch real problems.
- The finance system is a small stand-in file with a fault injector, not a model of any real product. No CRM is connected. Tax is simplified to one placeholder VAT rate per country. This is not tax advice and not a compliant invoicing system.
- What the checks cannot show is in [`notes/VALIDATION.md`](notes/VALIDATION.md) and [What this is and is not](../../README.md#what-this-is-and-is-not). Terms are in the [glossary](../../docs/GLOSSARY.md). Engineering detail is in [`notes/ENGINEERING.md`](notes/ENGINEERING.md).

## The workflow on one page

```mermaid
flowchart TD
    A["Deal closed won in CRM"] --> B["Readiness gate at close"]
    B -->|"every check passes"| C["Invoice builder: schedule from quote lines"]
    B -->|"one or more checks fail"| F["Fix queue: one row per failure, with an owner role"]
    F -->|"owner corrects the record"| B
    C --> D["Send queue: one item per invoice, one idempotency key each"]
    D --> E["Sender: bounded retries with backoff"]
    E -->|"created, or found by key after a lost response"| G["Finance system: invoice issued"]
    E -->|"rejected, or retries used up"| H["Dead-letter queue: named, with a reason"]
    H -->|"daily redrive, lookup by key first"| E
    G --> R["Daily reconciliation: CRM against finance"]
    R --> X["Findings: missing, duplicate, amount, customer, no deal"]
    E --> M["Monitor: queue age and error rate"]
    R --> M2["Monitor: reconciliation gap"]
    M --> AL["Alert and runbook"]
    M2 --> AL
```

## What it found

- In the one outage tested, the monitor first alerted 9.0 hours after the outage began, because no invoice was waiting before 8.5 hours in and a monitor that depends on traffic cannot fire without one. In 19 of 20 positions of the same window nothing could fire. The daily reconciliation flagged it 36.2 hours after it began. This rests on one event and one seed.
- Of 126 closed deals, 35 had an accepted quote in the data and 13 passed the readiness gate at close. The other 91 have no quote in the synthetic data and stay in the fix queue, where each failure has a named owner role.
- Duplicate protection depends on finance honoring the keys (open decision 6). A key is a label on each invoice that lets finance recognise a repeat. With keys ignored, the sender's own lookup still prevents its own repeats, but duplicate delivery by finance made 213 extra invoices in the chaos runs, and reconciliation reported all 213.

![Age of the oldest waiting invoice in the simulated outage, with the monitor and reconciliation alert times](reports/charts/detection_outage.png)

Full statistics, with every caveat: [`notes/FINDINGS.md`](notes/FINDINGS.md). Report files: [`reports/`](reports/).

## How the parts work

| Part | What it does | Where |
| --- | --- | --- |
| Readiness gate | Eleven checks at close, plus a quote check first and bounds on payment terms and term. A blank is never filled. Each failure is a fix-queue row with a reason and an owner role. | `d2ilib/gate.py` |
| Invoice builder | Quote lines to an invoice schedule (annual, quarterly or monthly, with a calendar stub first period where config says so). Decimal money. | `d2ilib/builder.py` |
| Sender | One idempotency key per invoice, bounded retries with backoff, and a holding list for invoices that could not be sent (the dead-letter queue). After a timeout it looks up by key, never resends blind. The queue is kept in SQLite. | `d2ilib/sender.py` |
| Finance stand-in | Creates, gets and lists invoices in a JSON file, with injected faults. | `d2ilib/finance_stub.py` |
| Reconciliation | Daily. Finds missing and duplicate invoices, amount, customer and field mismatches, and invoices without a deal. | `d2ilib/reconcile.py` |
| Monitor | Queue age, error rate, reconciliation gap. | `d2ilib/monitor.py` |

Every rule and threshold is in `config.yaml`. Inputs the shared data lacks are generated into `inputs/`. The answer key in `answer/` is for validation only, and a test proves the pipeline never opens it.

## What breaks, and how it was found

A separate reviewer broke the build several times, and each break became a permanent test. The first chaos suite passed 42 of 42 runs even with the sender's lookup removed, because the stand-in honored keys, so it now also runs against a stand-in that ignores them. Killing the sender between the create call and its local write gave 2 invoices for one key, so the queue moved from memory to SQLite. The full account: [`notes/ENGINEERING.md`](notes/ENGINEERING.md#what-breaks-and-how-it-was-found).

## What was cut

- Credit notes and mid-term changes. A re-quote or a change after ready goes to the fix queue for a person.
- Real tax, payment and collection, and writing the invoice number back to the CRM.
- Creating each invoice at its period start. All invoices of a deal are created at close: 56 of the 89 in the default run are dated in the future.
- A fix path for a deal with no accepted quote. The 91 such deals stay in the fix queue for good.

The one step to cut first, if scope has to shrink: calendar proration of the first period (billing a part month or quarter at the start), the source of one-day invoices (`DESIGN.md` section 11). Switching it off is a tested path, but the default config leaves it on (open decision 2). Full list: [`notes/ENGINEERING.md`](notes/ENGINEERING.md#what-was-cut).

## What a real hand-off has that this does not

Amendments, real tax, finance-owned numbering and expiring keys (open decision 11). See [`notes/ENGINEERING.md`](notes/ENGINEERING.md#what-a-real-hand-off-has-that-this-does-not).

## Decisions a team would need to make

1. Seller country and the VAT table. Config assumes Germany.
2. Whether first-period proration stays in. It causes the one-day stub invoice in decision 13.
3. Which gate checks block invoicing and which only warn. All block here.
4. Retry limit, backoff and daily redrive (6 attempts, 5 redrives).
5. Monitor thresholds (queue age 120 minutes, error rate 50 percent) and who receives the alerts.
6. Whether finance can honor idempotency keys. The duplicate defense depends on it.
7. Who owns each fix-queue role, and target fix times.
8. The manual baseline (median 6 days), a placeholder for a measured lag.
9. Whether the deal-amount check blocks or only warns (1 percent, `warn`).
10. What happens to a closed-won deal with no accepted quote. Here it waits, with no correction path.
11. Whether the real finance API can look up an invoice by key, and how long it keeps keys (the retry window needs 5.6 days).
12. What a re-quote or an edit after ready should do. Here it waits for a person.
13. Whether a stub period below some length is merged into the next period.

Full wording: [`notes/ENGINEERING.md`](notes/ENGINEERING.md#decisions-in-full).

## Run it

```
pip install -r workflows/deal-to-invoice/requirements.txt
python workflows/deal-to-invoice/run.py            # inputs, answer files, reports, charts, notes/VALIDATION.md
python -m pytest workflows/deal-to-invoice -q
```

The tests take about 3 to 4.5 minutes. Python 3.12 or later, with PyYAML, matplotlib and pytest only. The repo's CI file has a job for this folder: it runs the tests and `run.py`, and fails if a generated text report changes.

