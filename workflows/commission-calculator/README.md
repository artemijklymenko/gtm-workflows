# A commission statement each rep can check, and a closed month that stays closed

## What this does for a revenue team

Commissions are where sales trust in operations is won or lost. Many teams work them out by hand each month in a spreadsheet, so every dispute means digging through formulas. This build holds a written compensation plan as config and calculates each person's monthly statement from closed deals. Every line explains itself. A closed month is locked, and a later correction appears as a new line, never as rewritten history. Reps get a receipt they can check alone. Finance gets a payroll export, an accrual (commission earned but not yet payable) and a reconciliation that agree to the cent. Sales leadership gets a cost curve for the plan.

The plan is an invented example, not advice on how to pay a sales team. See [PLAN.md](PLAN.md). Terms are in the [glossary](../../docs/GLOSSARY.md).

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

## See it run

Deal D00124 closed on 14 February 2026 for 44,939 EUR. A sales development rep (SDR), who finds and qualifies new deals, sourced it, so the AE credit is 85 percent. The AE had reached 29.6 percent of the quarter's quota, so the deal crosses the 50 percent line and splits into two lines. These are rows from the AE's February statement (`out/statements/2026-02/R05.md`):

```
| 2026-02-R05-D00124-T1 | D00124 | tier low | 33,113.80 | 3.5% | 29.6% to 50.0% | 1,158.98 | 2026-04 |
| 2026-02-R05-D00124-T2 | D00124 | tier base | 5,084.35 | 7% | 50.0% to 53.1% | 355.90 | 2026-04 |
```

The statement explains the first line in one sentence:

```
- `2026-02-R05-D00124-T1`: Deal D00124 (A0170), closed 2026-02-14, plan v1. Annual amount EUR 44,939.00. Credit EUR 44,939.00. AE share 85% of credit = EUR 38,198.15 (an SDR sourced the deal). 2026Q1 quota EUR 162,500.00. Attainment 29.6% to 50.0% (below 50% of quota, rate 3.5%). EUR 33,113.80 x 3.5% = EUR 1,158.98.
```

The last column is the payroll month. The invoice falls due 30 days after close, so the line is paid in April. The payroll file and the lock record show the same month:

```
2026-04,R05,Lucia Ferrer,Account Executive,3680.68,0,3680.68,
  "lines": 51,
```

The 3,680.68 is the February statement total for that AE. The lock record `out/locks/2026-02.json` holds the hash (a fingerprint of the file) of the 51 February lines. A later change to this deal would not touch them.

## Results on the test data

All data is synthetic. The company is invented, and the plan is an example.

- 138 closed deals were paid, with 14 earlier deals used only for attainment. They produced 560 earned lines and 144 statements. Eleven of the twelve months are closed and locked. November is open.
- The plan paid 446,547.38 EUR, which is 8.95% of 4,990,277 EUR of bookings, at 110.9% team attainment. Across 40% to 160% attainment the cost curve stays between 6.9% and 9.6% of bookings.
- A second implementation, written from the plan page, agrees with the main code on all 576 compared lines.
- 7 adjustment lines net 280.78 EUR, from an amount correction and a re-assignment. 6 clawback lines (reversals when a customer churns soon after a deal) total -2,023.26 EUR. 3 disputes upheld in whole or part added 525.19 EUR. Of six disputes in the log, one was rejected and two were invalid.
- Statements, payroll and accrual agree to the cent in all 12 months. The accrual at 30 November is 127,804.26 EUR, of which 58,620.02 EUR waits for large-deal approval.
- 10 rows were quarantined (set aside, not paid) and 6 raised warnings, each with a reason in `out/exceptions.csv`.

![Attainment and payout by AE](reports/charts/attainment_and_payout.png)

![Commission cost against team attainment](reports/charts/cost_curve.png)

## How the parts work

| Part | What it does | Where |
|---|---|---|
| Plan | Rates, tiers, bonuses and clawback by version, with effective dates | `plan.yaml`, `PLAN.md` |
| Crediting | Cleans deals, picks the plan version, splits credit, quarantines bad rows | `commcalc/crediting.py` |
| Calculation | Month by month in date order, tiers on cumulative quarter credit, one rounding per line | `commcalc/engine.py` |
| Locking | Writes a month once, hashes it, reads it back later | `commcalc/ledger.py` |
| Adjustments | Amount corrections, re-assignments, clawbacks, disputes as new lines | `commcalc/engine.py` |
| Statements | One markdown file per rep and month | `commcalc/statements.py` |
| Finance | Payroll export, accrual, reconciliation | `commcalc/finance.py` |
| Plan cost | Cost curve, component value, charts | `commcalc/plancost.py`, `reports/` |
| Check | Second implementation and planted problems | `tests/oracle.py`, `notes/VALIDATION.md` |

## Run it

```
pip install -r workflows/commission-calculator/requirements.txt
python workflows/commission-calculator/run.py
python -m pytest workflows/commission-calculator -q
```

A normal run reads the closed months from their locks and recalculates only the open month. `python workflows/commission-calculator/run.py --rebuild-locks` closes every month again from scratch.

## When it stops working

| Feed or write | How the build notices | What it does | What a person checks first |
|---|---|---|---|
| Shared files (reps, deals, customers, stage history) | Missing, empty, or a column absent | Stops before writing and names the file | That the export ran and kept its columns |
| Optional input files in `inputs/` | Missing, empty or wrong columns | Continues without them and notes it in `exceptions.csv` | Whether the late changes and disputes were meant to be empty |
| A deal row | Bad amount, date, owner, term or duplicate | Quarantines the row with a reason | The reason in `exceptions.csv` |
| A change, dispute or approval row | Unknown deal, bad value, wrong role | Ignores or logs it as invalid with a reason | `exceptions.csv` and `out/dispute_log.csv` |
| A closed month's file | The hash no longer matches its lock | Stops and names the month | Restore the file from version control |
| A closed month against today's inputs | Recalculation differs from the lock | Keeps the locked lines and lists the month in `out/lock_check.csv` | Whether a deal changed without an adjustment record |
| Payroll, accrual and statements | Monthly reconciliation of the three files | Marks the month DIFFERS in `out/reconciliation.csv` | The first month marked DIFFERS |

## The step to cut

No step is recommended for cutting. [reports/PLAN_COST.md](reports/PLAN_COST.md) ranks the plan rules by the euros each one moves for each plan parameter, and the clawback is lowest: it moves 2,023.26 EUR across 6 lines, which is 1,011.63 EUR for each of its 2 plan parameters. The next lowest is the short-term factor at 2,366.46 EUR for each. That is not a reason to cut the clawback. A clawback is a deterrent, and a deterrent cannot be judged by how often it fires on synthetic data. The table measures how much a rule changes pay on this data, not what the rule is worth, so it cannot name a step to cut. In the full table the large-deal review row counts euros held for approval, a delay and not a saving. Four of the six clawback lines come from a customer churn in the shared data and two from a churn planted for this build. Most contracts in the data run 12 months and churned customers leave when the contract ends, which is after the 6-month window. A team with shorter terms would see more.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- The plan is an example. Its numbers were chosen for the build.
- Payment follows the invoice due date. The data has no invoice payments, so a late payer is not modelled.
- Attainment is not restated after a correction or a clawback. This keeps history append-only and can leave a rep a little over or under.
- The second implementation shares an author with the main code and compares line amounts only. A shared misreading of the plan would pass. [VALIDATION.md](notes/VALIDATION.md) lists examples.
- The planted problems are few and clean. They show that each rule fires, not how the rules cope with a messy export.

## Decisions a team would need to make

1. Whether a deal's plan version follows its close date, as here, or its creation date.
2. The tier lines (50, 100 and 125 percent of quota) and whether they are marginal (each slice of a deal at its own rate), as here, or cliffs (the whole deal at one rate).
3. Whether expansion deals count toward attainment, and at what flat rate.
4. The credit split between an AE and a sourcing SDR (85 and 15 here). The SDR's 15 percent is taken out of the AE's quota credit. That can teach AEs to avoid SDR-sourced deals. The common alternative is double credit, where both count the full deal. This is a plan-design decision for a team.
5. The clawback window (6 months here) and whether the Qualified payment is clawed back.
6. The large-deal review threshold (250,000 EUR) and who may approve.
7. When commission is paid: after the first invoice falls due, as here, or after the customer pays.
8. Whether attainment is restated after a correction.
9. Who may resolve a dispute, and whether a rep has a time limit to raise one.
10. What happens to a deal that is corrected or re-assigned after its clawback. Here a correction owes only what the clawback left standing, and a re-assignment credits nobody.
11. Who may delete a lock. Deleting the newest lock and ledger file lets the run close that month again from today's inputs, with no warning. An older month re-closed from changed inputs is caught by the hash chain at the next month.

## What broke while building it

- A separate review corrected an amount on a deal that had already been clawed back. The correction paid a negative total (a rep who had returned 350.00 EUR was charged a further 70.00 EUR). It was found by running that sequence on a small hand-built world. Corrections now owe only what the clawback left standing.
- The same review re-assigned a churned deal and found that the new owner was paid in full on a deal that had been clawed back. A re-assignment after a clawback now credits nobody and is listed in `out/exceptions.csv`.
- The "step to cut" table divided euros by plan parameters plus a count of test names. Adding one test changed the table, and a component with more tests looked less valuable. The review found it by adding a test. The table now uses plan parameters only, and its large-deal row is marked as a delay, not a saving.
- Breaking the code on purpose showed that close-date order and the 85 percent share moving attainment were caught only by the full-run comparison. Two unit tests now cover them. The second implementation was shown to catch single-rule misreadings, and its limits are written in `notes/VALIDATION.md`.
- The doc test held a list of real product names, which put those names in the repo. The list and its test were removed, and a test now checks generated statements and inputs for first-person wording.
