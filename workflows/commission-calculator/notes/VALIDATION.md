# Validation

Two checks. The first compares the calculation with a second, separately written implementation. The second compares what the run did with the list of problems planted in the generated inputs.

## 1. Second implementation

`tests/oracle.py` was written from `PLAN.md`, not from the calculation code. It shares no module with the main code, does its sums with exact fractions, and holds the plan numbers as plain constants. `tests/test_oracle.py` runs it on every test run. It computes tier slices, expansion, multi-year bonus, SDR and manager lines, Qualified payments, ramp top-ups, the amount correction and re-assignment adjustments, clawbacks and dispute lines.

- Lines compared (one per rep, month, deal, line type): 576 in the main code, 576 in the second implementation.
- Lines that agree to the cent: 576.
- Lines that differ: 0. Lines only in the main code: 0. Lines only in the second implementation: 0.
- Rep-and-month statements covered: 144.

What the second implementation does not cover:

- A misreading of the plan that both versions share. Both were written by the same author. Examples: slicing a deal at the tier lines instead of paying the whole deal at one rate, paying at the close date's plan version, counting expansion toward attainment, freezing attainment after a clawback, freezing the position on an amount correction.
- Payment timing, payroll, accrual and statement text. These are checked by reconciliation arithmetic and by tests that read the files, not by the second implementation.
- The cleaning of malformed rows is written twice, but from the same list of rules in the design page.

## 2. Planted problems

The generated inputs hold 33 planted cases (answer key in `answer/planted.csv`, never read by the pipeline). The run handled 33 as planted.

| Case | Key | Expected | Handled as planted |
|---|---|---|---|
| last day of quarter | X0001 | credited in 2026-03 and quarter 2026Q1 | yes |
| first day of next quarter | X0002 | credited in 2026-04, attainment restarts in 2026Q2 | yes |
| zero amount | X0003 | quarantined: amount is zero | yes |
| blank amount | X0004 | quarantined: amount is blank | yes |
| no owner | X0005 | quarantined: deal has no owner | yes |
| SDR deal with blank SDR id | X0006 | AE credited 100 percent, warning, no SDR line | yes |
| AE with no quota | X0007 | AE-side lines held, manager line paid | yes |
| closed the day before the plan change | X0008 | plan v1 | yes |
| created before and closed on the plan change date | X0009 | plan v2 | yes |
| new hire deal before the first full month | X0010 | credited, July is not a ramp month | yes |
| new hire deal above the cut quota | X0011 | tiers on a two-month quarterly quota | yes |
| new hire expansion deal | X0012 | flat expansion rate | yes |
| sourced_by_sdr_id is an AE, not an SDR | X0013 | AE credited 100 percent, warning, no SDR line | yes |
| conflicting duplicate (row one) | X0015 | both rows quarantined | yes |
| conflicting duplicate (row two) | X0015 | both rows quarantined | yes |
| amount is not a number | X0016 | quarantined: amount is not a number | yes |
| close date is not a real date | X0017 | quarantined: close date is not a valid date | yes |
| closed before the owner started | X0022 | quarantined: closed before the owner started | yes |
| closed after the as-of date | X0023 | quarantined: close date after as-of | yes |
| valid SDR deal with a Qualified date | X0024 | AE 85 percent, SDR 15 percent, Qualified payment | yes |
| month-to-month deal | X0025 | counts at 50 percent | yes |
| exact duplicate of a real deal row | D00490 | counted once, warning | yes |
| amount corrected on D00264 | C01 | adjustment lines in 2026-05 referencing the original lines | yes |
| D00217 re-assigned to R08 | C02 | reversal for the old owner, new credit for the new owner in 2026-08 | yes |
| churn on D00268's account found late | C03 | clawback lines in 2026-09 | yes |
| change on an unknown deal | C04 | quarantined: deal does not exist | yes |
| deals of 250,000 or more with no valid approval | D00234,D00550 | lines flagged for review, held in the accrual | yes |
| SDR ran discovery and the first two meetings, asks for a credit share of 22.5 percent instead of 15 | DSP-01 | applied: one dispute line referencing the SDR line | yes |
| Manager asks for a higher team rate on this deal | DSP-02 | rejected: no line | yes |
| SDR sourced this deal but the CRM names an AE as the SDR, so no SDR line was paid | DSP-03 | applied: one dispute line for deal X0013 | yes |
| Order form says 36 months, CRM says 24, so the bonus covers one extra year instead of two | DSP-04 | applied: one dispute line referencing the bonus line | yes |
| Asks for a bonus on a deal that is not theirs | DSP-05 | invalid: resolved by a role that is not an approver | yes |
| Cites a line that does not exist | DSP-06 | invalid: line does not exist | yes |

The planted cases are few and clean on purpose. They show that each rule fires. They say nothing about how the rules would do on messy real exports.
