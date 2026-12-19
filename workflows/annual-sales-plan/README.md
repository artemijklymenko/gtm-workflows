# Annual sales plan

*One FY2027 plan where the target, the hires, the quotas and the territories agree*

**From my work.** I plan the fiscal year with the CEO and Head of Sales: targets and quotas, capacity and hiring, segments and territories. My analysis reprioritised segments and changed the hiring plan.

## What this does for a revenue team

Each autumn a head of sales and a head of revenue operations must set the bookings target, how many reps it takes and when they start, each rep's quota and each rep's accounts. Done in separate spreadsheets, the answers drift apart. This build answers all four from one set of assumptions in `config.yaml` and checks the plan for consistency. Sales gets a hiring plan, a territory move list and a quota sheet. Finance gets capacity by month.

## In short

- Rule: the target is last twelve months of bookings grown by 25% and split by segment. Capacity is built by month with ramp and attrition. Hires start at the latest month that still closes the gap. Territories are rebalanced with the fewest moves. Quotas add up to target plus 10%.
- Boundary: the build produces a plan and writes no CRM field. It has no cost data, so it states hire count and timing, not return. Potential counts only the 600 accounts that exist today.
- Decision for a team: the growth rate (25%), the territory support floor (35%), the over-assignment (10%) and the quota band (50% around last year).
- Result on the synthetic data: two planned hires still leave capacity EUR 793,761 short of the EUR 5,754,096 target, and the territory rebalance moves 54 of 600 accounts.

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

## What it found

The data is synthetic and the company is invented, so these are results on made-up numbers.

- Last twelve months booked EUR 4,603,277. A 25% growth target for 2027 is EUR 5,754,096.
- The current 8 AEs have capacity for EUR 3,851,183 after attrition, EUR 1,902,913 short. Two planned hires bring it to EUR 4,960,335, still EUR 793,761 short, 13.8% of target.
- The gap alone calls for 6 hires. The territory support floor limits the plan to 2, and the plan says the rest of the gap sits in Field Services and Retail.
- Territories: the biggest book held 10.0 times the potential of the smallest. After 54 moves of 600 accounts it is 5.1 times.
- Quotas sum to EUR 6,329,506, target plus 10%. 6 of 8 current AEs sit at the edge of the band around last year's quota. The current AEs carry EUR 5,960,548 of quota against EUR 3,851,183 of modelled capacity.
- If hiring slips a quarter the shortfall is EUR 1,294,959. If the win rate drops two points it is EUR 1,679,330. New-business win rate moves it most.

![Capacity against target by month, with hires](reports/charts/capacity_vs_target.png)

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- One year of history. The Logistics Enterprise segment is 50% of the target and rests on 12 won deals.
- Capacity uses segment averages and does not model a rep's own skill. Accounts move to balance potential, not to reward performance.
- Potential adds up to EUR 4,060,251, 71% of the target. New accounts created next year are not scored.
- The hire count rests on the support floor: it moves from 1 to 6 across the floors tested.
- Quotas and capacity are built separately and do not agree: the quota total is above modelled capacity, and the 50% band decides most current AE quotas.

## In a real stack

The deal, account, customer and rep data would come from the CRM (HubSpot or Salesforce), and the plan itself would live in a planning spreadsheet that Finance also reads. Territory moves and quotas would be reviewed there before any CRM owner or quota field changes. Revenue operations would own it, with sales leadership and finance.

## Run it

```
python workflows/annual-sales-plan/run.py
python -m pytest workflows/annual-sales-plan -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code.
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result.
- [notes/VALIDATION.md](notes/VALIDATION.md) and [notes/CHANGELOG.md](notes/CHANGELOG.md).
- [reports/PLAN_MEMO.md](reports/PLAN_MEMO.md), [reports/ASSUMPTIONS.md](reports/ASSUMPTIONS.md), [reports/CHECKS.md](reports/CHECKS.md).
