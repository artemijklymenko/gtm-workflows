# Commission calculator

*A commission statement each rep can check, and a closed month that stays closed*

**From my work.** I have done quota and commission modelling as part of annual GTM planning.

## What this does for a revenue team

Commissions are where sales trust in operations is won or lost. Many teams work them out by hand in a spreadsheet, so every dispute means digging through formulas. This build holds the written compensation plan as config and calculates each person's monthly statement from closed deals. Every line explains itself. A closed month is locked, and a later correction is a new line. Reps get a receipt they can check alone. Finance gets payroll, accrual and reconciliation files that agree to the cent.

## In short

- Rule: tiers apply to cumulative quarter credit at 50, 100 and 125 percent of quota, each slice at its own rate. An AE gets 85 percent of credit on a deal an SDR sourced. A deal is paid after its first invoice falls due.
- Boundary: a closed month is locked with a hash and never rewritten. Corrections, clawbacks and disputes appear as new lines in the open month. The plan is an invented example, and late payers are not modelled.
- Decision for a team: the tier lines, the AE and SDR credit split, the clawback window (6 months here) and whether commission follows the invoice due date or customer payment.
- Result on the synthetic data: the plan cost 8.95% of bookings at 110.9% team attainment, and a second implementation agreed with the main code on all 576 compared lines.

## The workflow on one page

```mermaid
flowchart TD
    A["Closed deals, reps, customers, stage history"] --> B["Crediting: clean rows, split credit, quarantine bad rows"]
    X["Late changes, churn notices, disputes, approvals"] --> B
    B --> Q["Exceptions file with a reason per row"]
    B --> C["Calculate month by month in date order"]
    P["Plan versions with effective dates"] --> C
    C --> L["Quarter ledger of cumulative credit"]
    L --> C
    C --> M["Lines for the month"]
    M --> N["Close the month: lock with a hash"]
    N --> S["Statements per rep"]
    N --> J["Later change: adjustment line in the open month"]
    J --> M
    S --> F["Payroll export, accrual, reconciliation"]
```

## What it found

All data is synthetic. The company is invented, and the plan is an example.

- 138 closed deals were paid and 14 earlier deals were used only for attainment. They produced 560 earned lines and 144 statements. Eleven of twelve months are locked. 10 rows were quarantined and 6 raised warnings.
- The plan paid 446,547.38 EUR, 8.95% of 4,990,277 EUR of bookings, at 110.9% team attainment. Across 40% to 160% attainment the cost stays between 6.9% and 9.6% of bookings.
- Statements, payroll and accrual agree to the cent in all 12 months. The accrual at 30 November is 127,804.26 EUR, of which 58,620.02 EUR waits for large-deal approval.
- 7 adjustment lines net 280.78 EUR. 6 clawback lines total -2,023.26 EUR. 3 disputes upheld in whole or part added 525.19 EUR. Of six disputes, one was rejected and two were invalid.
- The clawback ranks lowest on euros moved for each plan parameter, 2,023.26 EUR across 6 lines. The build does not recommend cutting it, because a deterrent cannot be judged on synthetic data.
- A second implementation agrees on all 576 compared lines. It shares an author with the main code, so a shared misreading of the plan would pass.

![Attainment and payout by AE](reports/charts/attainment_and_payout.png)

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- The plan is an example. Its numbers were chosen for the build.
- Payment follows the invoice due date. The data has no invoice payments, so a late payer is not modelled.
- Attainment is not restated after a correction or a clawback. This keeps history append-only and can leave a rep a little over or under.
- The second implementation shares an author with the main code and compares line amounts only. A shared misreading of the plan would pass. [VALIDATION.md](notes/VALIDATION.md) lists examples.
- The planted problems are few and clean. They show that each rule fires, not how the rules cope with a messy export.

## In a real stack

Closed deals, reps, customers and stage history would come from the deal objects in the CRM (HubSpot or Salesforce). The payroll export would go to a payroll system and the accrual to the finance system, with statements shared with reps as files or in a report. Revenue operations would own the plan config and the calculation, with finance and sales leadership.

## Run it

```
python workflows/commission-calculator/run.py
python -m pytest workflows/commission-calculator -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code.
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result.
- [PLAN.md](PLAN.md), [notes/VALIDATION.md](notes/VALIDATION.md) and [notes/CHANGELOG.md](notes/CHANGELOG.md).
- [reports/PLAN_COST.md](reports/PLAN_COST.md).
