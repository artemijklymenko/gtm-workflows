# One FY2027 plan where the target, the hires, the quotas and the territories agree

## What this does for a revenue team

A head of sales and a head of revenue operations must answer four linked questions each autumn: the bookings target, how many reps it takes and when they start, what quota each rep carries, and which accounts each owns. Answered in separate spreadsheets, the answers drift apart. This build answers all four from one set of assumptions in `config.yaml`. Sales gets a target, a hiring plan with latest start months, a territory move list and a quota sheet. Finance gets capacity by month. Every figure names its assumption, and the plan is checked by tests for internal consistency.

## The workflow on one page

```mermaid
flowchart TD
  A["Shared deal, account, customer and rep data"] --> B["Check and quarantine bad rows"]
  B --> C["Last twelve months: bookings, win rates, productivity"]
  C --> D["Target: growth and segment split"]
  C --> E["Capacity by month: ramp, attrition, seasonality"]
  D --> F["Gap and hiring plan with latest start months"]
  E --> F
  B --> G["Account potential: prospects and customers"]
  G --> F
  G --> H["Rebalance territories, fewest moves"]
  F --> H
  H --> I["Quotas scaled to target plus over-assignment"]
  F --> J["Scenarios and sensitivity"]
  I --> K["Consistency checks"]
  J --> K
  K --> L["Memo, assumptions, CSV files"]
```

## See it run

One account, followed through. Account A0138 (Logistics Enterprise) is held by Pieter van Dalen, who holds 286% of a fair share of potential. Its potential is scored from the segment win rate, its field workers and the price per seat.

```csv
account_id,segment,kind,owner_before,owner_after,field_workers,potential_eur
A0138,LOG_ENT,customer_expansion,R09,H02,1793,80759.55
```

The rebalance moves it, with the reason written next to the move. No open Proposal or Negotiation deal sits on it and no recent close ties it to its owner.

```csv
move_no,account_id,segment,from_ae,from_name,to_ae,to_name,potential_eur,account_kind,from_share_of_fair_before,to_share_of_fair_before,early_open_deals_moving,reason
1,A0138,LOG_ENT,R09,Pieter van Dalen,H02,New AE H02,80760,customer_expansion,2.86,0.00,0,"Pieter van Dalen held 286% of fair share and new hire H02 held 0%. The customer (expansion potential) account is worth about EUR 80760 a year in potential. No open deal in Proposal or Negotiation and no recent close by the owner, and new hire H02 covers LOG_ENT."
```

H02 is a planned hire. The hiring plan gives the planned start and the latest start month that still closes the segment gap. A June start is worth 43% of a January start in the first year, because of the ramp.

```csv
hire_id,segment,manager_id,planned_start_month,latest_start_month,last_useful_start_month,fy2027_capacity_eur,capacity_if_start_january_eur,capacity_if_start_june_eur,segment_gap_eur,segment_shortfall_after_hires_eur,note
H02,LOG_ENT,R03,2027-03,2027-03,2027-08,824828,1048788,452109,921806,96979,latest start keeps the segment within the rounding tolerance of its target
```

The receiving slot's quota follows from the potential it now holds, ramped for the part of the year it is productive.

```csv
rep_id,name,role,manager_id,segments,start,accounts_before,accounts_after,potential_before_eur,potential_after_eur,fy2026_bookings_eur,last_year_quota_eur,unclamped_quota_eur,quota_fy2027_eur,change_vs_last_year_pct,productive_share,note
H02,New AE H02,Account Executive (new hire),R03,LOG_ENT,2027-03,0,4,0,211533,0,,184976,256362,,0.54,new hire: quota ramped to 54% of a full year
```

## Results on the test data

The data is synthetic and the company is invented, so these are results on made-up numbers.

- Last twelve months booked EUR 4,603,277. A 25% growth target for 2027 is **EUR 5,754,096**.
- The current 8 AEs have capacity for EUR 3,851,183 after attrition, EUR 1,902,913 short. Two planned hires bring it to EUR 4,960,335, still **EUR 793,761 short**, 13.8% of target.
- The gap alone calls for 6 hires. The territory support floor limits the plan to 2. The count is sensitive to the floor: 6 hires without one, 3 hires at a floor of 34%. The rest of the gap sits in Field Services and Retail, and the plan says so.
- A hire in Logistics Enterprise starting in June adds EUR 452,109 in the year, 43% of what a January start adds.
- Territories: the biggest book held 10.0 times the potential of the smallest. After 54 moves of 600 accounts it is 5.1 times, and the Gini figure falls from 0.41 to 0.32.
- Quotas sum to EUR 6,329,506, target plus 10%. 6 of 8 current AEs sit at the edge of the band around last year's quota, so their quotas follow last year's more than their territory. The current AEs carry EUR 5,960,548 of quota against EUR 3,851,183 of modelled capacity.
- If hiring slips a quarter the shortfall is EUR 1,294,959. If the win rate drops two points it is EUR 1,679,330. New-business win rate moves it most.

![Capacity against target by month, with hires](reports/charts/capacity_vs_target.png)

![Territory potential per AE before and after](reports/charts/territory_before_after.png)

![Sensitivity of the shortfall to each assumption](reports/charts/sensitivity.png)

The memo is [reports/PLAN_MEMO.md](reports/PLAN_MEMO.md). Assumptions and their sensitivity are in [reports/ASSUMPTIONS.md](reports/ASSUMPTIONS.md). Checks are in [reports/CHECKS.md](reports/CHECKS.md). Whether the planted patterns in the data distort the baseline is in [VALIDATION.md](notes/VALIDATION.md). Terms are in the [glossary](../../docs/GLOSSARY.md). The company is described in the [company brief](../../company/README.md).

## How the parts work

| Part | What it does | Where |
|---|---|---|
| Loader | Reads five shared files, quarantines bad rows | `salesplan/dataio.py` |
| Baseline | Bookings, win rates on matured deals, productivity per slot, quarter shares | `salesplan/baseline.py` |
| Capacity and hiring | Monthly capacity, gap, hires, latest start months | `salesplan/capacity.py` |
| Territories | Scores accounts, rebalances with the fewest moves | `salesplan/territory.py` |
| Quotas | Scales potential to target plus over-assignment, applies the band | `salesplan/quota.py` |
| Scenarios | Three scenarios, sensitivity, comparison of two refinements | `salesplan/scenarios.py` |
| Checks | Consistency checks that also run as tests | `salesplan/checks.py` |
| Reports | CSV files, memo, assumptions, charts | `salesplan/outputs.py`, `report.py`, `charts.py` |

## Run it

```
pip install -r workflows/annual-sales-plan/requirements.txt
python workflows/annual-sales-plan/run.py
python -m pytest workflows/annual-sales-plan -q
```

Every rule is in `config.yaml`. The run takes about a second. See the [running guide](../../docs/RUNNING.md).

## When it stops working

| Feed or output | How the build notices | What it does | Check first |
|---|---|---|---|
| A shared file is missing, empty or lacks a column | File and header checks | Stops with one sentence, writes nothing | The export job that writes `data/out` |
| A deal, account or rep row is malformed, duplicated, dated after the as-of date or out of range | Row checks | Row goes to `out/quarantine.csv` with its reason, the run continues | The row count in `out/quarantine.csv` against the last run |
| Every deal row is bad | Count after validation | Stops with a message | The amount and date columns |
| `config.yaml` has bad shares, ramp or dates | Config checks | Stops naming the key | The key named in the message |
| A consistency check fails | `reports/CHECKS.md` | Writes only the checks page, exits with code 1, writes no plan files | The failed row in the checks page |
| The segment gap cannot be met inside the quota band | Band solver | The total wins, rows outside the band carry a note | The notes column in `out/quota_sheet.csv` |

## The step to cut

Seasonality by quarter. It changes annual capacity by EUR 40,517 (0.7% of target) and changes no hire count, no move and no quota. The expansion potential score for customers changes EUR 58,756 of quota between AEs and 34 of 76 account moves differ, which is a different kind of change, so the two figures are not a like-for-like ranking. Every quarter's bootstrap interval contains a flat 25 percent share, so one year of data cannot show a seasonal pattern. The plan keeps it halfway shrunk toward flat. Cutting it would change the monthly phasing and the timing value of a hire, and nothing else.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- One year of history. The Logistics Enterprise segment is 50% of the target and rests on 12 won deals. Win rates use closed deals only, and counting old open deals as lost lowers the company rate (see [VALIDATION.md](notes/VALIDATION.md)).
- Capacity uses segment averages and does not model a rep's own skill. A hire in Logistics Enterprise is credited with EUR 1,547,229 a year when fully ramped, more than any current AE booked last year (the highest is EUR 1,415,988). Accounts move to balance potential, not to reward performance. The segment coverage build found no rep move that the data supports.
- Potential counts only the 600 accounts that exist today, and adds up to EUR 4,060,251, 71% of the target. New accounts created next year are not scored.
- No cost data, so the hiring plan states count and timing and not return.
- Quotas and capacity are built separately and do not agree: the quota total is above modelled capacity, and the 50% band decides most current AE quotas.

## Decisions a team would need to make

1. The growth rate (25%) and the split by segment. Both are policy, not data.
2. Whether to hire into a segment where the gap needs a hire but account potential does not support one (the 35% support floor). The hire count moves from 1 to 6 across the floors tested.
3. The ramp (0%, 0%, 25%, 50%, 75%, 100%) and the earliest hire start (March 2027).
4. Expected attrition (10% a year) and whether backfills are counted as hires.
5. The over-assignment (10%) and the quota band (50% around last year).
6. How far a book may be disturbed: tolerance 15%, at most 25% of a book moving, 183 days of protection for a recent close.
7. The share of a full book a new hire is given (0.4).

## What broke while building it

A separate review of the build found these, and each is fixed or written into the page above.

- Bad input crashed the run. Feeding it a file with no won deals, a file with no deals in one segment and an AE with a blank quota each ended in a traceback. Found by editing copies of the shared files. Each now ends in a one-sentence message or a clean run, and a test covers each.
- A bad AE row was dropped without a word, leaving the plan one AE short. Found the same way. An unusable AE row now stops the run, the run prints how many rows were quarantined, and a deal above EUR 5,000,000 is quarantined as a data error.
- The hire count rested on a knife edge. The support floor of 35% sat one point above the floor at which a third hire appears, and it was missing from the sensitivity table. Found by re-running with other floors. The memo and assumptions page now show hires and shortfall for six floors, and the decision list says the count moves from 1 to 6.
- The sensitivity table understated some effects. Switching the thin-segment blend off raised capacity by about EUR 727,000 but showed a shortfall change of EUR 97,000, because surplus in one segment is not counted against the gap in another. A column with the plain capacity change was added.
- The memo did not say that today's accounts hold only 71% of the target in potential, that the current AEs' quotas sit well above their modelled capacity, or that the 25% cap on a book leaving was never reached. All three are now stated, and the wording of the step to cut no longer ranks two changes of different kinds in one unit.
