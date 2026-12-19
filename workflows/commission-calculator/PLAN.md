# The Nethbrook sales compensation plan (invented example)

This plan is made up for Nethbrook, a fictional company. It is not advice on how to pay a sales team, and none of its numbers come from a real company. `plan.yaml` holds the same plan as config. The independent check in `tests/oracle.py` was written from this page, not from the calculation code.

## Who is paid

Account Executives (AEs), SDRs (sales development reps, who find and qualify new deals) and Sales Managers. Nobody else.

## What counts

Only deals with outcome `won`. The credit date is the close date. The month and quarter of the close date decide where the deal lands. A deal closed on 31 March is a March, first quarter deal. A deal closed on 1 April starts the second quarter.

The amount is the annual recurring amount of the deal. A contract shorter than 12 months counts at 50 percent of that amount. The result is the deal's credit.

Deals closed before 1 December 2025 are not paid by this run. Those in October and November 2025 still count toward the AE's attainment in the fourth quarter of 2025, so the December accelerators are right.

## Plan versions

There are two. Version 1 applies to deals closed before 1 July 2026. Version 2 applies to deals closed on or after 1 July 2026. A deal's version is set by its close date, not by when it was created. A Qualified payment uses the date the deal reached Qualified.

| Item | Version 1 | Version 2 |
|---|---|---|
| AE base rate | 7 percent | 8 percent |
| SDR payment per sourced deal reaching Qualified | 150.00 EUR | 175.00 EUR |

Everything else is the same in both versions.

## Account Executives

**Quota.** The AE's annual quota from `reps.csv`, times 25 percent for each quarter. An AE who starts part way through a quarter has that quarter's quota cut to the number of full calendar months in the role, out of three. The first full month is the start month if the start date is the 1st, otherwise the next month.

**Credit split.** When an SDR sourced the deal, 85 percent of the credit is the AE's and 15 percent is the SDR's. Otherwise all of it is the AE's. The AE's credit is what counts for quota.

A design note: the SDR's 15 percent is taken out of the AE's quota credit, so an AE who works an SDR-sourced deal gets less quota credit than on a deal the AE found alone. That can teach AEs to avoid SDR-sourced deals. The common alternative is double credit, where the AE and the SDR each count the full deal. Which to use is a plan-design decision for a team. This plan keeps the split.

**Rates on new business.** The AE's credit is paid in slices, by how much of the quarterly quota the AE has reached. Deals are taken in order of close date, then deal id. A deal that crosses a boundary is split at the boundary.

| Cumulative credit in the quarter | Rate, version 1 | Rate, version 2 |
|---|---|---|
| First 50 percent of quota | half the base rate (3.5 percent) | half the base rate (4 percent) |
| 50 to 100 percent | base rate (7 percent) | base rate (8 percent) |
| 100 to 125 percent | 1.25 times base (8.75 percent) | 1.25 times base (10 percent) |
| Above 125 percent | 1.5 times base (10.5 percent) | 1.5 times base (12 percent) |

**Expansion deals** (source `expansion`) pay a flat 5 percent of the AE's credit. They count toward attainment and move the AE through the slices, but are not paid at the slice rates.

**Multi-year bonus.** A contract of 24 months or more pays 1.5 percent of the AE's credit for each year beyond the first. 24 months is one extra year (1.5 percent). 36 months is two (3 percent).

**Large-deal review.** A deal whose credit is 250,000 EUR or more is calculated normally. Its lines are payable only after an approval by the Head of Finance or the VP Sales.

**Ramp guarantee.** For the first three full calendar months in the role, the AE is paid at least 3,000.00 EUR a month. If the commission lines earned in the month (new business, expansion and multi-year bonus) are less, a top-up line pays the difference.

**No quota.** The ramp guarantee does not need a quota. An AE with no quota cannot be placed on the slices. The deal's AE lines are held and reported. The manager and SDR lines on the deal are still paid.

## SDRs

- A fixed payment, once per deal, when a deal the SDR sourced first reaches the stage Qualified. It is paid whether or not the deal is later won.
- 6 percent of the SDR's 15 percent credit share when the deal is closed won.
- A deal whose source is outbound SDR but whose SDR id is blank, or is not an SDR, pays the AE 100 percent and the SDR nothing, and is reported.

## Sales Managers

1 percent of the full credit of each deal closed by an AE in the manager's team (the AEs whose manager id is the manager). One line per deal.

## Clawback

If the customer account churns within 6 months of the deal's close date, 100 percent of the commission still outstanding on that deal is reversed, for each person paid on it. The reversal is posted in the month the churn became known. It covers tier lines, expansion, multi-year bonus, the SDR percentage and the manager line. It does not cover the SDR Qualified payment or ramp top-ups. Attainment is not restated.

## Rounding

Each statement line is rounded once, half up, to the cent. Credits and slice amounts are exact until then. Totals are sums of rounded lines.

## Payment timing

A line is payable in the payroll of the month after the customer's first invoice falls due, and never in the month it was earned. The invoice falls due on the close date plus the deal's payment terms in days (30 if blank). Adjustments, disputes, clawbacks, Qualified payments and ramp top-ups are payable the month after they are posted. A line held for large-deal review waits for its approval and is then payable the month after the later of the approval and the due date.

## Closing a month and changing it later

A closed month is never rewritten. If a deal changes afterwards, the change appears as adjustment lines in the month it was recorded, each pointing at the original line.

- **Amount corrected.** The deal is recomputed at the attainment position its original lines had. For each person and line type, the adjustment is the corrected amount minus what was paid. Later deals in the quarter are not restated.
- **Amount corrected after a clawback.** If the deal's commission was already clawed back, the corrected amount is owed only in the share the clawback left standing (nothing, at a 100 percent clawback). The correction never pays a negative total on the deal.
- **Re-assigned after a clawback.** If the deal was already clawed back, nobody is credited and the change is reported.
- **Re-assigned.** The old AE's lines are reversed in full. The old manager's line is reversed if the new owner has a different manager. The new AE is credited in the month the change is recorded, in that month's quarter, at the new AE's attainment then. SDR lines stay.
- **Churn found late.** Handled by the clawback rule, in the month the churn is recorded.
- **Dispute.** A rep disputes a line. A Head of Finance or a VP Sales resolves it with a note. If upheld in whole or part, the resolution carries an amount and creates an adjustment line in the month of resolution. A rejected dispute creates no line. A resolution by any other role is invalid.
