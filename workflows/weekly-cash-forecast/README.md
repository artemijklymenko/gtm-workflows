# Weekly cash forecast

*A 13-week cash forecast that shows its own track record*

**From my work.** I built the financial model the C-suite and the finance manager use for the weekly consolidated cash report.

## What this does for a revenue team

Finance builds the Monday cash number by hand and assumes every customer pays on the due date. Nobody does, and nobody knows how wrong the number has been. This build forecasts the next 13 weeks of collections from contracts and from each customer's own payment history. It reports what moved since last Monday, scores itself against the cash that really arrived every Monday of the year, and ranks whom to chase.

## In short

- Rule: each open and future invoice is dated three ways (due date, the customer's own typical lateness, and that lateness plus its trend), and every method is scored against the cash that arrived.
- Boundary: this is a collections forecast only. It has no costs, payroll, tax or financing.
- Decision for a team: how much lateness history counts (the last 6 invoices here), and what error is good enough to trust (under 15% here).
- Result on the synthetic data: the 4-week forecast was out by 25% and ran 20% high across 41 Mondays, and the 8-week forecast was out by 13%.

## The workflow on one page

```mermaid
flowchart TD
    A[Contracts and billing terms] --> B[Invoice and payment ledger]
    B --> C[Cut at the Monday: only rows dated before it]
    C --> D[Open invoices: expected date by methods A, B, C]
    C --> E[Instalments and renewals not yet invoiced]
    H[Customer health and status] --> F[Renewal likelihood]
    E --> G[Four categories across 13 weeks]
    D --> G
    F --> G
    G --> I[Weekly report: ageing, late payers, bridge]
    G --> J[Walk forward over every Monday: backtest]
    C --> K[Collections worklist]
    C --> L[Early warning: lateness trending up]
```

Every forecast uses only rows dated before its Monday, so the backtest cannot see the future.

## What it found

- Over 4 weeks, method C was out by 25% and ran 20% high. Method B was also out by 25%, so C leads by 0.3 points, which is a tie. Method A (due dates) was out by 29%.
- Over 8 weeks, method A won with 13% error. Over 13 weeks, A won with 20% error and ran 20% low.
- Over 1 week every method is poor (82% to 110% error).
- The winner is one draw of the data. Rebuilt with four other seeds, the 4-week winner was A once, B three times and C once.
- The early warning flagged 4 of 6 planted deteriorating payers. 2 of the 15 customers that churned or downgraded were flagged at least 30 days ahead, and 6 of 10 flagged customers were false alarms.
- The renewal weighting costs 1.7 points of accuracy summed over the four horizons and gains none. It is the step to cut.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- Customers that sign after a Monday are not in that Monday's forecast, so long horizons run low. The 13-week score rests on 32 Mondays.
- Billing frequency was drawn at random for 102 of 131 customers, and 86 customers have two invoices or fewer, so most dates rest on the segment figure.
- Each planted payer keeps one pattern all year, and deterioration is planted more often for churners, so the check against churn is partly circular.
- Which method wins, and the early-warning counts, move with the seed. Read the 0.3 point lead of C as a tie.
- Expansions are folded into contract value and there are no credit notes.

## In a real stack

Invoices and payments would be read from the billing system and contract values from contract data, with customer health and renewal dates from the CRM (HubSpot or Salesforce). The weekly report and worklist would go to finance and customer success. Finance would own it with revenue operations, and customer success would take the late-payer list.

## Run it

```text
python workflows/weekly-cash-forecast/run.py
python -m pytest workflows/weekly-cash-forecast -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/CASH_REPORT_2026-11-30.md](reports/CASH_REPORT_2026-11-30.md), [reports/SEED_CHECK.md](reports/SEED_CHECK.md), [reports/EARLY_WARNING.md](reports/EARLY_WARNING.md)
