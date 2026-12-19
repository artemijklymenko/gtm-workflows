# Design: annual sales plan

Package `salesplan`. Written before any code. Where the build later departs from this page, the change is logged in `notes/CHANGELOG.md` and noted here.

## The problem in five lines

1. Each autumn the head of sales and the head of revenue operations need four answers for next year: the bookings target, the number and timing of hires, each rep's quota, and which accounts each rep owns.
2. Built in separate spreadsheets the answers drift: quotas that do not add up to the target, hires assumed to sell from day one, territories where one rep holds three times the potential of another.
3. This build produces one FY2027 plan for Nethbrook in which every number traces to an assumption in `config.yaml`.
4. A VP Sales must be able to argue with any number, so each figure in the memo names its assumption and each assumption has a measured effect on the plan.
5. The plan is checked for internal consistency by tests, and it regenerates byte for byte.

## The workflow on one page

```mermaid
flowchart TD
  A["Shared data: deals, accounts, customers, reps"] --> B["Load and validate, quarantine bad rows"]
  B --> C["Baseline: last twelve months of bookings, win rates on matured deals"]
  C --> D["Target: growth on baseline, split by segment"]
  C --> E["Productivity per rep slot, seasonality by quarter"]
  D --> F["Capacity by month: tenured reps, ramping hires, attrition"]
  E --> F
  F --> G["Gap and hiring plan: count, segment, latest start month"]
  B --> H["Account potential: prospects and customers scored separately"]
  C --> H
  H --> I["Rebalance territories: fewest moves, hard constraints"]
  G --> I
  I --> J["Quotas: potential share scaled to target plus over-assignment, band vs last year"]
  G --> J
  J --> K["Scenarios and sensitivity"]
  F --> K
  K --> L["Consistency checks"]
  L --> M["CSV outputs, memo, assumptions, charts"]
```

## Inputs and outputs

Inputs, all read from `data/out/`: `deals.csv`, `accounts.csv`, `customers.csv`, `reps.csv`, `segments.csv`. Rules and assumptions come from `config.yaml`. Nothing else is read. The planted-pattern notes in `data/` are never read by the pipeline.

Outputs in `out/`: `quota_sheet.csv`, `territory_moves.csv`, `hiring_plan.csv`, `capacity_by_month.csv`, plus supporting files `account_potential.csv`, `account_owner_after.csv`, `territory_summary.csv`, `scenarios.csv`, `sensitivity.csv`, `refinements.csv`, `baseline_segments.csv`, `baseline_reps.csv`, `quarantine.csv`. Reports in `reports/`: `PLAN_MEMO.md`, `ASSUMPTIONS.md`, `CHECKS.md`, and three charts.

## Definitions

- **Baseline year.** The data window, 2025-12-01 to 2026-11-30, stands in for FY2026 (the last twelve months, "LTM"). The plan year is calendar 2027.
- **Bookings.** Annual recurring amount of deals won with a close date inside the window, any cohort except `legacy_customer`, new business and expansion together. Pre-window deals that closed inside the window count, because they were booked inside it (EUR 2.5m of the EUR 4.6m). Win rates use `in_window` deals only, because lost pre-window deals are missing from the data.
- **Matured deal.** Created on or before 2026-05-31 (183 days before the as-of date, past the 90th percentile won cycle of 154 days). Win rates use matured, closed new-business deals only, so open deals do not drag them down. Open matured deals are reported and left out.
- **Rep slot (FTE).** An AE covering n segments counts 1/n in each. A hire is a dedicated slot in one segment.
- **Productivity.** Bookings in a segment divided by the slots in it. Segments with fewer than 15 won deals are blended toward the company figure (weight n over n plus 5) and never credited above their own raw figure.
- **Potential.** Expected annual bookings if an account is worked: prospect = segment win rate x expected seats x price per seat. Customer = expansion win rate x seat headroom x price per seat.

## Rules and defaults

| Rule | Default | Reason |
|---|---|---|
| Growth on baseline | 25 percent | A policy input. Sets the target. |
| Segment split | 0.17 LOG_MM, 0.50 LOG_ENT, 0.04 FS_SMB, 0.17 FS_MM, 0.11 RET_MM, 0.01 HC_MM | Second input. Lowers concentration in one segment (56 percent in the baseline) and makes no growth bet on the segment with 4 wins. |
| Ramp | 0, 0, 25, 50, 75, 100 percent over six months | Brief default. A hire contributes nothing for two months. |
| Attrition | 10 percent a year, as survival (1 - a) to the power of months over 12, no backfill counted | Expected-value treatment. The hiring plan covers replacement. |
| Seasonality | Quarter share of baseline bookings, shrunk halfway to flat | One year, 126 deals, a few of them very large. Raw shares would overstate a pattern one year cannot prove. |
| Earliest hire start | March 2027 | Time to recruit after plan sign-off. |
| Hire rounding | A residual under 25 percent of one hire's contribution is left as stretch | Avoids hiring a person for a rounding error. |
| Win-rate shrinkage | k = 15 closed deals toward the company rate | Same strength as the segment-coverage build. |
| Thin cell | Under 12 closed deals (rep cells), under 15 won deals (segment productivity) | Figures resting on less are labelled. |
| Territory tolerance | Stop when every slot is within 15 percent of its fair share | A rebalance that chases zero would move accounts for no gain. |
| Move cap | At most 25 percent of a book's potential leaves one AE | Limits disruption. |
| Hard constraints | No account with an open deal in Proposal or Negotiation moves. No customer moves away from the AE who closed a deal on it in the last 183 days. Recipient covers the segment. | Brief. |
| Hire territory weight | 0.4 of an average book | A new hire cannot be given a full book and a full quota. |
| Hire floor | A segment gets a hire only if one hire adds at least EUR 100,000 in the year | Below that the gap is stretch for existing AEs. |
| Deal amount ceiling | A deal above EUR 5,000,000 is quarantined | A data error guard. The largest row in the shared data is EUR 381,000. |
| Territory support floor | A segment gets a hire only while its account potential per slot stays above 35 percent of the company average | A plan that adds an AE to a segment with no accounts to give contradicts itself. |
| Recipient limit | A move may not push the receiving slot past its fair share plus the tolerance | Otherwise one new hire ends with more than twice a fair book. |
| Churned customers | Win-back potential at 50 percent of the prospect score | They have bought before and left. |
| Over-assignment | 10 percent | Quotas sum to target x 1.10 so the team can miss and still make plan. |
| Quota band | Within 50 percent of last year's quota, clamped, with a note | Brief. 50 percent because last year's quotas range from 200k to 900k with no link to potential. |
| Quota basis | Potential after rebalance x productive share of the year (hires) | Ramped quota for new hires. |

Performance is not used to move accounts. The segment-coverage build found that the data supports no rep move on performance grounds, and this build keeps to that: accounts move to balance potential, not to reward or punish any rep.

## What "working" means: acceptance checks

1. Baseline bookings equal the sum of won deal amounts closed inside the window, excluding legacy customer deals, to the euro.
2. Win rates use only deals created on or before the cut-off, and never count open deals.
3. Segment targets sum to the total target to the euro, and the segment shares in config sum to 1.
4. Capacity by month sums to the annual capacity, per segment and in total.
5. A hire starting in June contributes less than one starting in January, and a hire contributes nothing in its first two months.
6. With zero attrition, flat seasonality and no hires, capacity equals baseline productivity times slots.
7. Hiring plan: every hire has a segment, a planned start no earlier than the earliest start, and a latest start month. Hires close each segment gap within the rounding tolerance.
8. Every account has exactly one owner after the rebalance.
8b. Every owner after the rebalance covers the account's segment (or is a hire in that segment).
9. No move violates a constraint: open late-stage deal, recent close by current owner, segment coverage, move cap.
10. Every move strictly reduces the squared distance from fair share, and has a reason.
11. Imbalance (highest to lowest ratio, Gini) is not worse after than before.
12. Quotas sum to target x (1 + over-assignment) to the euro, and each is a whole number of euros.
13. Existing AE quotas lie inside the band or carry a note.
14. Manager quotas equal the sum of their team, and the VP row equals the total.
15. A hire's quota is below an equal-potential tenured quota by the ramp factor.
16. Three scenarios (base, hiring slips one quarter, win rate down two points) run. Slipping hires never improves capacity.
17. The sensitivity table is ordered by swing and the largest swing is named in the memo.
18. The refinement comparison names the step that changes the plan least.
19. Two runs give identical files. Memo and assumptions numbers match the CSVs.
20. The pipeline never reads `PLANTED_PATTERNS.md`.
21. Bad input ends in a clear message or a quarantined row, never a traceback.

## When an input is missing, late, duplicated or malformed

- **Missing or empty file.** Stops with one sentence naming the file. No partial plan is written.
- **Missing column.** Stops with the column and file named.
- **Malformed row** (non-numeric amount, unparseable date, unknown segment or rep): the row goes to `out/quarantine.csv` with the reason and the file and row number. The run continues.
- **Duplicate deal or account id:** the first row is kept, later ones are quarantined.
- **Out-of-range value** (negative or zero amount, close before creation, close date after the as-of date on a closed deal, employees or field workers negative): quarantined.
- **Late data.** Deals dated after the as-of date are quarantined, so a later export cannot leak into the baseline.
- **Bad config** (shares not summing to 1, ramp not six values between 0 and 1, negative rates): stops with the key named.
- **Quota band cannot be met** with the sum constraint: the sum wins, and the rows outside the band carry a note.
- **No feasible move** for an over-target AE: the book stays as it is and the summary says which AE is still above tolerance and why.

## Left out, and why

- **Rep performance.** See above. Quota is not adjusted for attainment.
- **Cost of hiring.** No salary data exists. The plan states count and timing, not return.
- **Pipeline coverage by quarter.** A different question, handled by the forecast build.
- **Price changes, churn forecasting, and multi-year quotas.** One year, one set of rates.
- **Territory geography.** Accounts carry a country, but no coverage rule by country exists in the data.
- **Answer key.** The inputs are the shared data, not generated by this build, so there is no `answer/` folder. A source scan test proves the pipeline does not read the planted-pattern notes.

## Changes made while building

- Thin-segment blending is capped at the segment's own figure and uses a weight of 5. The first version credited a segment with four won deals with a capacity it had never shown.
- The territory support floor and the hire floor were added after the first version planned seven hires and gave four of them no accounts.
- Tolerance, move cap and hire weight were moved to 15 percent, 25 percent and 0.4 so that new hires receive a book at all.
- The hire count therefore follows account potential, and the capacity gap that remains is reported, not hidden.
- A plan that fails its own checks writes only the checks page.
- Added after a separate review: an unusable AE row stops the run, a deal above `baseline.max_deal_amount` is quarantined, a run with no won deals stops with a message, and the hire count is shown against the support floor in `out/support_floor.csv`.
