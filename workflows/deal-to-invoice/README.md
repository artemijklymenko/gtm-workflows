# Deal to invoice

*From closed-won to issued invoice, built to survive the integration breaking*

**From my work.** I automated invoicing from Salesforce into finance, which took invoicing from about two weeks to two or three days.

## What this does for a revenue team

At Nethbrook (fictional, EUR) a deal closes in the CRM and, later, someone in Finance types an invoice by hand. This build replaces the typing. A readiness gate checks at close that the deal has what an invoice needs. A sender hands invoices to finance and retries after failures. A daily reconciliation compares what should have been invoiced with what finance holds. Sales ops gets a fix list. Finance gets invoices it did not type.

## In short

- Rule: a closed deal is invoiced only if it passes the readiness gate at close. Each failure becomes a fix-queue row with an owner role, and a blank is never filled.
- Boundary: each invoice carries a key that stops the same invoice being created twice; after a timeout the sender looks up by key before it sends again. Retries stop at 6 attempts. The monitor alerts at a queue age of 120 minutes or an error rate of 50 percent.
- Decision for a team: whether finance honours keys (the duplicate defense depends on it), whether first-period proration stays, and which gate checks block rather than warn.
- Result on the synthetic data: 13 of 126 closed deals were ready at close, because 91 have no accepted quote in the generated data. All 84 runs that break the link on purpose held every rule that must always hold. With finance ignoring keys, duplicate delivery by finance made 213 extra invoices and reconciliation reported all 213.

## The workflow on one page

```mermaid
flowchart TD
    A["Deal closed won in CRM"] --> B["Readiness gate at close"]
    B -->|"every check passes"| C["Invoice builder: schedule from quote lines"]
    B -->|"one or more checks fail"| F["Fix queue: one row per failure, with an owner role"]
    F -->|"owner corrects the record"| B
    C --> D["Send queue: one item and one key per invoice"]
    D --> E["Sender: limited retries"]
    E -->|"created, or found by key after a lost response"| G["Finance system: invoice issued"]
    E -->|"rejected, or retries used up"| H["Holding queue for failed records, with a reason"]
    H -->|"daily retry, lookup by key first"| E
    G --> R["Daily reconciliation: CRM against finance"]
    R --> X["Findings: missing, duplicate, amount, customer, no deal"]
    E --> M["Monitor: queue age and error rate"]
    R --> M2["Monitor: reconciliation gap"]
    M --> AL["Alert and runbook"]
    M2 --> AL
```

## What it found

- In the one outage tested, the monitor first alerted 9.0 hours after the outage began, because no invoice was waiting before 8.5 hours in and a monitor that depends on traffic cannot fire without one. The daily reconciliation flagged it 36.2 hours after it began. This rests on one event and one seed.
- Of 126 closed deals, 35 had an accepted quote in the data and 13 passed the readiness gate at close. The other 91 have no quote in the data and stay in the fix queue, each failure with a named owner role.
- Duplicate protection depends on finance honoring the keys (open decision 6). With keys ignored, the sender's own lookup still prevents its own repeats, but duplicate delivery by finance made 213 extra invoices in the fault runs, and reconciliation reported all 213.
- With the sender's lookup removed, the first 42 runs of this kind still passed, because the stand-in honored keys. They now also run against a stand-in that ignores keys.
- With finance ignoring keys, killing the sender between the create call and its local write gave 2 invoices for one key, so the queue was made durable.

![Age of the oldest waiting invoice in the simulated outage, with the monitor and reconciliation alert times](reports/charts/detection_outage.png)

## Limits

- Synthetic data on an invented company. Nothing here is a real-world result, and nothing claims time saved.
- The faults and gaps were injected by the same build that detects them, so catching them shows agreement with its own test data, not real-world detection.
- The finance system is a small stand-in file with a fault injector, not a model of any real product. No CRM is connected. Tax is simplified to one placeholder VAT rate per country. This is not tax advice and not a compliant invoicing system.
- The 91 deals with no accepted quote stay in the fix queue for good, because there is no correction path.
- Credit notes, mid-term changes, real tax, payment and collection, and writing the invoice number back to the CRM are not built.

## In a real stack

Closed deals and customer details would come from the CRM (HubSpot or Salesforce), accepted quotes from HubSpot Quotes or Salesforce CPQ, and invoices would be created in the finance system. The sender, reconciliation and monitor would run as scheduled jobs between the two. Revenue operations would own the gate and fix queue, and finance invoice numbering.

## Run it

```
python workflows/deal-to-invoice/run.py
python -m pytest workflows/deal-to-invoice -q
```

The tests take about 3 to 4.5 minutes.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code.
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result.
- [notes/ENGINEERING.md](notes/ENGINEERING.md), [notes/FINDINGS.md](notes/FINDINGS.md), [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md) and the [glossary](../../docs/GLOSSARY.md).
- [reports/RUNBOOK.md](reports/RUNBOOK.md), [reports/SUMMARY.md](reports/SUMMARY.md).
