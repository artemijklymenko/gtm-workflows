# A 13-week cash forecast that shows its own track record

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

- Over 4 weeks, method C was out by 25% and ran 20% high. Method A (due dates) was out by 29% and ran 26% high.
- Over 8 weeks, method A won with 13% error. Over 13 weeks, A won with 20% error and ran 20% low, because customers that sign later are not in an earlier Monday's forecast.
- Over 1 week every method is poor (82% to 110%). One large invoice landing a week early or late moves the weekly figure.
- 87% of the 4-week invoice-level error sits on invoices dated from the segment figure, because most customers have fewer than 3 settled invoices. The own-lateness methods only help where there is history.
- The early warning flagged 4 of 6 planted deteriorating payers. 2 of the 15 customers that churned or downgraded were flagged at least 30 days ahead, and 6 of 10 flagged customers were false alarms.
- The collections worklist has 10 customers. The bridge from last Monday adds up to the euro.

![Four-week forecast against cash received](reports/charts/forecast_vs_actual.png)

![Error by horizon](reports/charts/error_by_horizon.png)

![Thirteen-week view](reports/charts/thirteen_week_view.png)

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

## Run it

```text
python workflows/weekly-cash-forecast/run.py
python -m pytest workflows/weekly-cash-forecast -q
python workflows/weekly-cash-forecast/run.py --as-of 2026-06-01 --out /tmp/cash
```

The first rebuilds every file, byte for byte. The third writes the report for an earlier Monday into another folder. Rules and thresholds are in `config.yaml`. Design and acceptance checks are in `DESIGN.md`. Terms are in [the glossary](../../docs/GLOSSARY.md) and the run notes in [RUNNING.md](../../docs/RUNNING.md). The company is described in [company/README.md](../../company/README.md).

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

The renewal weighting. With renewals counted at 100% instead of at their likelihood, the 13-week error is 19% instead of 20% (1.5 points lower), and the 8-week error is 0.2 points lower. Summed over the four horizons the weighting costs 1.7 points of accuracy and gains none. Weighted renewals are 102,557 of the 1,807,542 euros in this week's 13-week figure, so the step also moves little money. The trend term does better: it lowers the 1-week error by 1.7 points and the 4-week error by 0.3, then raises the longer errors by 0.3 each. Both are small against the gap that matters, which is customers with no history of their own.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- This is a collections forecast. It has no costs, payroll, tax or financing.
- Customers that sign after a Monday are not in that Monday's forecast, so long horizons run low.
- Most customers have one or two invoices, so most dates rest on the segment figure. A real ledger with more history would change which method wins.
- The ledger is generated from contracts. Expansions are folded into the contract value and there are no credit notes.
- One year of data cannot show seasonality, and the 13-week score rests on 32 Mondays.

## Decisions a team would need to make

1. How much lateness history counts: the last 6 invoices with recent ones weighted more.
2. When an invoice is at risk: disputed, 45 days past due, or the customer has churned. At risk cash is counted at 50% and placed 28 days out.
3. The renewal likelihood: a starting 92% reduced for low usage and late payment.
4. The error that is good enough to trust: this build calls under 15% good.
5. Who chases what: customer success for disputes and for lateness with declining health, finance otherwise.
6. What counts as a flag: a slope of 2 days per invoice with a latest lateness of 7 days.
7. Which method the report uses: the lowest four-week error in the backtest, which here is a 0.3 point margin.

## What broke while building it

Filled in after the independent review.
