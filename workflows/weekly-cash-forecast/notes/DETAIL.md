The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

Finance builds the Monday cash number by hand and assumes every customer pays on the due date. Nobody does, and nobody knows how wrong the number has been. This build forecasts the next 13 weeks of collections from contracts and from each customer's own payment history. It reports what moved since last Monday, scores itself against the cash that really arrived every Monday of the year, and ranks whom to chase. Finance gets the report and the worklist. Customer success gets a short list of customers who pay later each time. Leadership gets a number with its past error beside it.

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

## See it run

One late-paying customer, from input to output. Hollin Field Services (C0032) is billed quarterly on Net 30. Its four paid invoices, from `inputs/invoices.csv` and `inputs/payments.csv`:

```text
INV-00069,C0032,2025-11-29,initial,2025-11-29,2025-12-29,1752.00
INV-00131,C0032,2026-02-28,instalment,2026-02-28,2026-03-30,1752.00
INV-00213,C0032,2026-05-29,instalment,2026-05-29,2026-06-28,1752.00
INV-00308,C0032,2026-08-29,instalment,2026-08-29,2026-09-28,1752.00
```

Paid 1, 3, 4 and 10 days after the due date, each time a little later. On Monday 2026-11-30 the next invoice has just gone out. From `reports/CASH_REPORT_2026-11-30.md`:

```text
- History: days late on the last settled invoices, oldest first: 1, 3, 4, 10.
- Typical lateness (weighted median, customer basis): 4 days. Trend term for method C: +8 days.
- Method A: INV-00426 (€1,752, due 2026-12-29) expected on 2026-12-29, week 5, counted at €1,752 as invoiced and expected.
- Method B: INV-00426 (€1,752, due 2026-12-29) expected on 2027-01-02, week 5, counted at €1,752 as invoiced and expected.
- Method C: INV-00426 (€1,752, due 2026-12-29) expected on 2027-01-10, week 6, counted at €1,752 as invoiced and expected.
- Early warning: first flagged 2026-10-12 (trend flag), flagged on 8 Mondays. Customer success owner: CSM R18.
```

The warning fired on 2026-10-12, the first Monday after the fourth payment arrived on 2026-10-08. It is in `out/early_warning.csv`:

```text
C0032,Hollin Field Services,R18,2026-10-12,2026-11-30,8,true,trend,2.5,10,4.0,4,0.88,active
```

Method A puts the cash in week 5. B expects it four days later and C twelve days later. Which of them is right is what the backtest answers for all customers together.

## Results on the test data

The data is synthetic. The ledger holds 428 invoices and 396 payments for 131 customers, generated from the shared Nethbrook contracts with planted payer behaviour.

- Over 4 weeks, method C was out by 25% and ran 20% high. Method B (own lateness without the trend) was also out by 25%, so C leads by 0.3 points, which is a tie. Method A (due dates) was out by 29% and ran 26% high.
- Over 8 weeks, method A won with 13% error. Over 13 weeks, A won with 20% error and ran 20% low, because customers that sign later are not in an earlier Monday's forecast.
- Over 1 week every method is poor (82% to 110%). One large invoice landing a week early or late moves the weekly figure.
- The winner is one draw of the data. Rebuilt with four other seeds, the 4-week winner was A once, B three times and C once (`reports/SEED_CHECK.md`).
- Invoices dated from the segment figure carry 87% of the 4-week error and 80% of the forecast cash, so the error is close to proportional to the cash. Invoices with their own history carry 9% of the error on 18% of the cash.
- The early warning flagged 4 of 6 planted deteriorating payers. 2 of the 15 customers that churned or downgraded were flagged at least 30 days ahead, and 6 of 10 flagged customers were false alarms. Across the five draws the early flags on churn ranged from 2 to 6 of 15.
- The collections worklist has 10 customers. The bridge from last Monday adds up to the euro, and the report states the cash received that week next to what was expected.

![Four-week forecast against cash received](../reports/charts/forecast_vs_actual.png)

![Error by horizon](../reports/charts/error_by_horizon.png)

![Thirteen-week view](../reports/charts/thirteen_week_view.png)

## How the parts work

| Part | What it does | Where |
|---|---|---|
| Ledger generator | Builds invoices, payments, disputes and write-offs from contracts, with planted payer behaviour. Writes the answer key | `cashcast/gen.py` |
| Ledger loader | Validates rows, quarantines bad ones, and cuts the ledger at a Monday | `cashcast/ledger.py` |
| Lateness | Typical lateness (weighted median) and trend (Theil-Sen slope) | `cashcast/lateness.py` |
| Forecast | Dates every open and future invoice by method A, B or C and sorts it into four categories | `cashcast/forecast.py` |
| Weekly pieces | Ageing, top late payers, bridge from last Monday | `cashcast/weekly.py` |
| Backtest | Walks forward over every Monday and scores against payments received | `cashcast/backtest.py` |
| Worklist and warning | Ranks whom to chase. Flags customers paying later each time | `cashcast/worklist.py`, `cashcast/warning.py` |
| Check | Scores the early warning against the answer key and churn data | `cashcast/validate.py` |
| Seed check | Repeats the backtest and the check on four other draws of the generated ledger | `cashcast/seedcheck.py` |

## Run it

```text
python workflows/weekly-cash-forecast/run.py
python -m pytest workflows/weekly-cash-forecast -q
python workflows/weekly-cash-forecast/run.py --as-of 2026-06-01 --out /tmp/cash
```

The first rebuilds every file, byte for byte. The third writes the report for an earlier Monday into another folder. Rules and thresholds are in `config.yaml`. Design and acceptance checks are in `DESIGN.md`. Terms are in [the glossary](../../../docs/GLOSSARY.md) and the run notes in [RUNNING.md](../../../docs/RUNNING.md). The company is described in [company/README.md](../../../company/README.md).

## When it stops working

| Feed or write | How the build notices | What it does | Check first |
|---|---|---|---|
| Any input file missing | File not found | Stops with a message naming the file | Was the export written, and to the right folder |
| Missing column | Column check on load | Stops with the missing column names | Did the export change its header |
| Invoice file empty | Zero usable invoices | Writes a report that says there is nothing to forecast | Whether the export ran |
| Bad date, amount, an invoice above its contract's whole value, unknown customer or invoice | Row validation | Quarantines the row with the reason in `out/quarantine.csv` and carries on | The quarantine file, then the source system |
| Duplicate invoice or payment id | Id check | Keeps the first row and quarantines the rest, so cash is never counted twice | Whether the export ran twice |
| Overpayment | Running balance per invoice | Quarantines the payment | Whether a credit note is missing |
| No payments to score | Backtest has no actuals | Reports that there is no track record and uses method B | Whether the payment export is empty |
| Bad `--as-of` date | Date check | Refuses with a message | Use a Monday inside the window |

## The step to cut

The renewal weighting. With renewals counted at 100% instead of at their likelihood, the 13-week error is 19% instead of 20% (1.5 points lower), and the 8-week error is 0.2 points lower. Summed over the four horizons the weighting costs 1.7 points of accuracy and gains none. Part of that cost is the missing late signers: the 13-week figure already runs low, and weighting lowers it further. Weighted renewals are 102,557 of the 1,807,542 euros in this week's 13-week figure, so the step also moves little money. The trend term does better: it lowers the 1-week error by 1.7 points and the 4-week error by 0.3, then raises the longer errors by 0.3 each. This rests on one draw of the data. Both steps are small against the gap that matters, which is customers with no history of their own.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- This is a collections forecast. It has no costs, payroll, tax or financing. The ledger is generated from contracts, expansions are folded into the contract value and there are no credit notes.
- Customers that sign after a Monday are not in that Monday's forecast, so long horizons run low. One year of data cannot show seasonality, and the 13-week score rests on 32 Mondays.
- Billing frequency was drawn at random for 102 of 131 customers, those with no quote and a term over one month. Annual billing was set below its share in the quotes. 86 customers have two invoices or fewer, so most dates rest on the segment figure.
- Each planted payer keeps one pattern all year, so a customer's own history helps by construction. Deterioration is planted at 70% for customers who churn, downgrade or show late invoices in their health data and 6% for the rest, so the check against churn is partly circular.
- Which method wins, and the early-warning counts, move with the seed. The seed check shows the range. Read the 0.3 point lead of C as a tie.

## Decisions a team would need to make

1. How much lateness history counts: the last 6 invoices with recent ones weighted more.
2. When an invoice is at risk: disputed, 45 days past due, or the customer has churned. At risk cash is counted at 50% and placed 28 days out.
3. The renewal likelihood: a starting 92% reduced for low usage and late payment.
4. The error that is good enough to trust: this build calls under 15% good.
5. Who chases what: customer success for disputes and for lateness with declining health, finance otherwise.
6. What counts as a flag: a slope of 2 days per invoice with a latest lateness of 7 days.
7. Which method the report uses: the lowest four-week error in the backtest, which here is a 0.3 point margin over B. In the seed check B or A lead in four of five draws.
8. Where an invoice already past its expected date lands: 7 days after the Monday for B and C, week 1 for A. It is one reason the 1-week figures of B and C run about 20% low while A's runs 98% high.

## What broke while building it

A separate review attacked the build and changed it in these ways.

- The 4-week winner was a tie. B and C were 0.3 points apart, and rebuilding the ledger with four other seeds gave A, B or C as the winner. A seed check now sits beside the backtest, and the README calls the lead a tie.
- Breaking rules on purpose showed four untested behaviours: recency weighting, the six-invoice window, the latest-lateness condition of the flag and the day boundary of the backtest. Each has a test now.
- The bridge called every invoice that left the forecast "paid early", including one paid 11 days late, and never stated the cash received. It now separates collected from written off and states the week's receipts.
- An invoice of 99,999,999,999.99 was accepted without comment. An invoice above its whole contract value is now quarantined.
- The early-warning check against churn was partly circular, since deterioration is planted more often for churners, and billing frequency was random for 102 of 131 customers. Both are now in the Limits and the report.
