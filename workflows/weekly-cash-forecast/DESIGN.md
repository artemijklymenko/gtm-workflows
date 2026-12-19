# Design: weekly cash forecast

Status: written before any code. Later changes to a rule are logged at the end of this page.

## The business problem

1. Leadership wants one number every Monday: how much cash will arrive in the next 13 weeks, and what moved since last week.
2. Finance builds it by hand from an invoice export and assumes every customer pays on the due date. Nobody does.
3. Customers pay at their own pace. A few pay early, most pay a few days late, some are chronically a month late, and a few are getting later each time.
4. Nobody can say how wrong the Monday number has been, so nobody knows how far to trust it.
5. Finance and customer success chase late invoices without a ranked list, and a customer who starts paying later each time is often an early sign of churn.

This is a collections forecast: cash from invoices and contracts. It is not a full cash flow forecast. There are no costs, payroll, tax or financing in it.

## The workflow on one page

```mermaid
flowchart TD
    A[Contracts, deals, quotes, health inputs] --> B[Build invoice and payment ledger]
    B --> C[Cut the ledger at the Monday: only rows dated before it]
    C --> D[Open invoices: expected date by method A, B, C]
    C --> E[Contract schedule: instalments and renewals not yet invoiced]
    E --> F[Renewal likelihood from status and health]
    D --> G[Sort cash into four categories and 13 weeks]
    F --> G
    G --> H[Weekly cash report with ageing and bridge]
    G --> I[Walk forward over every Monday]
    I --> J[Backtest: error and bias at 1, 4, 8, 13 weeks]
    C --> K[Collections worklist]
    C --> L[Early warning: lateness trending up]
    L --> M[Check against churn data and the answer key]
```

## Inputs

| Input | Source | Use |
|---|---|---|
| `customers.csv`, `deals.csv`, `quotes.csv`, `quote_line_items.csv`, `accounts.csv` | `data/out/` | Contract start, term, amount, payment terms, billing frequency, segment, owner of the account |
| `customer_health_inputs_monthly.csv` | `data/out/` | Usage and lateness signals for the renewal likelihood and the worklist owner. Also used to decide which customers get a deteriorating payment pattern in the generated ledger |
| `inputs/invoices.csv` | generated | One row per invoice issued before 2026-11-30 |
| `inputs/payments.csv` | generated | One row per payment received before 2026-11-30 |
| `inputs/disputes.csv`, `inputs/write_offs.csv` | generated | When a dispute was opened, when an invoice was written off |
| `answer/payer_profiles.csv`, `answer/disputed_invoices.csv` | generated | The planted behaviours. Never read by the pipeline |

The ledger is generated because the shared data holds contracts, not invoices. The generator has its own seed (`config.yaml`) and is the only code that writes `inputs/` and `answer/`.

## Outputs

`out/forecast_by_week.csv` (13 weeks, four categories, last Monday, chosen method), `out/collections_worklist.csv`, `out/early_warning.csv`, `reports/CASH_REPORT_2026-11-30.md`, `reports/BACKTEST.md`, `reports/EARLY_WARNING.md`, three charts in `reports/charts/`.

## The rules, with defaults and reasons

All values live in `config.yaml`.

**Time rule.** A forecast made on Monday M uses only rows dated before M. A payment dated M is not known on M. Customer health rows are known one month late (a row for May is known from 1 June). Churn and downgrade dates are known only once they have passed. Reason: look-ahead makes any backtest look better than the real record.

**Expected payment date of an open invoice.**
- Method A: the due date. An invoice already past due is placed in week 1. Reason: this is what finance does today.
- Method B: due date plus the customer's typical lateness. Typical lateness is a weighted median of the lateness of the customer's last 6 fully settled invoices (settled before M), with weights that fall by 0.7 per step back. Lateness of an invoice is the date of the last payment minus the due date, and it can be negative. Customers with fewer than 3 settled invoices use the segment figure (same calculation over the segment's settled invoices, last 60), and the company figure if the segment has fewer than 8. Reason: a median ignores one disputed outlier, recency catches a change of habit.
- Method C: B plus a trend term. The trend is the Theil-Sen slope (median of pairwise slopes) of lateness over the last 5 settled invoices, used only with at least 4 settled invoices and a slope of at least 1 day per invoice in size, capped at 30 days, and multiplied by 3 (the number of invoices between the middle of the window and the next one). Reason: a median describes the middle of the window, a payer who gets later each time pays later than the middle.
- If the expected date is already before M, the invoice is placed 7 days after M, except as described for at risk below.

**Four categories.**
1. Invoiced and expected: open, not at risk.
2. Invoiced and at risk: disputed (opened before M), or more than 45 days past due, or the customer is known to have churned. Counted at 50 percent and placed 28 days after M, for every method. Reason: the three methods are meant to differ in how they date ordinary invoices. Shared weights keep the comparison to that one question.
3. Scheduled, not yet invoiced: instalments inside a committed term, dated at issue date plus terms plus lateness (A: no lateness).
4. Renewals, weighted: invoices at a contract renewal date that is still ahead, times the renewal likelihood.

**Renewal likelihood.** Start at 0.92 (0.75 if the customer is known to be downgraded). Take the last known health month. Usage share (active seats over seats purchased) below 0.60 subtracts 0.25, below 0.75 subtracts 0.10. Average days late on invoices (90 day figure) of 15 or more subtracts 0.25, of 5 or more subtracts 0.10. Floor 0.10. A customer known to have churned has no renewal. A customer with no health row yet gets the starting value. Reason: simple, readable by finance, and uses only two signals that any CRM holds. It is not fitted to the churn data.

**Ageing.** Open balance by days past due: current (not yet due), 1-30, 31-60, 61-90, 90+.

**Bridge.** Compares last Monday's forecast with this Monday's over the overlapping 12 weeks, key by key. A key is customer plus billing period, so a scheduled instalment keeps its key when it becomes an invoice. Buckets: collected as forecast, slipped later, pushed beyond the horizon, gone (paid early, written off, credited), new, re-estimated.

**Backtest.** Every Monday from 8 weeks after the window start. Error is measured on cumulative cash over the next 1, 4, 8 and 13 weeks. Measures: weighted absolute percentage error (sum of absolute errors over sum of actuals) and bias (sum of forecast minus actual over sum of actuals; positive means the forecast ran high). Only Mondays whose full horizon lies before 2026-11-30 are scored, so the 13-week figure rests on fewer Mondays. Counts are reported. A trailing run-rate (average of the last 8 weeks of collections) is shown as a reference. Thresholds are set from the rules above and are not tuned on the answer key.

**Worklist.** One row per customer with an overdue open balance, where days past due exceed 5 and (they exceed the customer's typical lateness by more than 7 days, or exceed 30, or the invoice is disputed). Priority score is overdue amount times (1 plus excess days over 30), ranked high to low. Owner: customer success when the invoice is disputed, or when the customer is later than their pattern and health shows usage share below 0.75 or lateness of 10 or more days in the latest known health month. Finance otherwise.

**Early warning.** A customer is flagged when, with at least 4 settled invoices, the slope of lateness is at least 2 days per invoice and the latest lateness is at least 7 days. A second flag fires when a customer's open invoice is already later than the largest lateness in their last 3 settled invoices plus 14 days. Weekly checks over the window give a first flag date.

## What working means

1. The ledger is consistent: every invoice is counted once, and collected plus open plus written off equals issued, in cents, at any cut date.
2. No payment dated on or after the cut date and no invoice issued on or after it enters a forecast made for that date.
3. Altering any row dated on or after Monday M, in invoices, payments, disputes, write-offs, health or customers, leaves the forecast for M unchanged.
4. Typical lateness for a customer uses only invoices settled before the cut date.
5. Methods A, B and C each return a date for every open invoice, never before M, and the three differ only as the rules say.
6. Method B equals A plus the typical lateness, when the customer has history. With little history it falls back to the segment figure, then the company figure.
7. Method C equals B when fewer than 4 settled invoices or the slope is under 1 day, and is later than B for a customer who is getting later.
8. Every open balance lands in exactly one category and one week, or is reported as beyond the horizon.
9. Renewals are weighted by the stated rule. A known churned customer has none.
10. Weekly totals add up to the sum of the lines, in Decimal, with no rounding drift.
11. The ageing table adds up to the open balance.
12. The bridge adds up: last week's 13-week total, plus its listed steps, equals this week's 13-week total.
13. The backtest scores each forecast against payments actually received, and is deterministic.
14. Horizons with too few scored Mondays say so, and are shown with the count.
15. The worklist is sorted by the stated score, every row has a reason and an owner, and every overdue invoice that meets the rule appears.
16. The early warning flags a planted, clearly deteriorating payer on a hand-built example, and does not flag a steady late payer.
17. The pipeline never reads `answer/`. The run with the folder moved away gives the same forecast files.
18. `python workflows/weekly-cash-forecast/run.py` twice gives identical files (charts excepted), and the numbers in the README match the files.
19. Every failure input below ends in a message or a quarantined row.

## When an input is missing, late, duplicated or malformed

- A missing input file stops the run with a message that names the file. No traceback.
- An empty file with only a header is accepted and the report says there is nothing to forecast.
- A malformed row (bad date, amount that is not a number, negative amount, unknown customer, unknown invoice) goes to `out/quarantine.csv` with the row and the reason. The run goes on without it.
- A duplicate invoice id keeps the first row and quarantines the later ones. A duplicate payment id does the same, so a payment is never counted twice.
- A payment larger than the open balance of its invoice is quarantined as an overpayment.
- A payment that arrives after the cut date is simply not seen. A late-arriving payment shows in next week's run and in the bridge as collected.
- A customer with no payment history uses the segment figure. A segment with no history uses the company figure. With no history anywhere, lateness is 0 and the report says so.

## Left out, and why

- Costs, payroll, tax and financing: this is a collections forecast.
- Currency conversion: all EUR.
- Credit notes and refunds: not in the shared data.
- Expansion deals as separate invoices: the customer's booked annual value covers them from contract start. A simplification.
- One-time onboarding fees: not invoiced here.
- Probability distributions for the forecast: point values only. The backtest gives the spread.
- Tuning of any threshold on the answer key.

## Changes made while building

- The segment and company figures use a plain median of the last 60 settled invoices. A recency weight across customers made no sense.
- A customer is known on a Monday only from its contract start date. A customer that signs later is not forecast.
- Month-to-month customers are billed monthly, and each invoice is an instalment at full weight. There are four such customers.
- The backtest also shows a trailing run-rate and method B with renewals at 100%. The first is a reference. The second measures what the renewal weighting buys.
- The backtest report splits the 4-week error by whether the customer has history of its own.
- A customer known to have churned is no longer flagged by the early warning, since the warning is for customers still under contract.
- The generator draws billing frequency for customers without a quote with annual at 50%, quarterly at 32% and monthly at 18%. The quotes show annual billing at about 70%. A lower annual share gives more customers a payment history to learn from. This is a choice about the test data, and the README says so.
- `run.py --as-of <Monday> --out <folder>` writes the report for any earlier Monday without touching the committed files.
- Review: the bridge splits lines that left the forecast into collected (paid since last Monday) and written off or removed, and states the cash actually received that week.
- Review: an invoice larger than the whole contract value is quarantined as malformed.
- Review: a seed check rebuilds the ledger with other seeds and shows how far the winner and the early-warning counts depend on one draw.
