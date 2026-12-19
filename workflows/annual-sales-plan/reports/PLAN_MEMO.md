# FY2027 plan memo: target, hires, quotas and territories

Synthetic data on an invented company (Nethbrook). Every figure below comes from the files in `out/` and names the assumption behind it in [ASSUMPTIONS.md](ASSUMPTIONS.md).

## The target

The last twelve months to 2026-11-30 booked EUR 4,603,277 (126 won deals, EUR 4.47m new business and EUR 129k expansion). Growth of 25% on that gives a 2027 target of **EUR 5,754,096**. The split by segment is a policy input, set in `config.yaml`: Logistics Enterprise carries 50% of it, against 57% of last year's bookings from only 12 won deals.

## The gap and the hires

The current team of 8 AEs, at last year's productivity per slot, with 10% attrition and the seasonal phasing in the data, has capacity for EUR 3,851,183. That is EUR 1,902,913 short of target. The two planned hires lift capacity to EUR 4,960,335, still **EUR 793,761 short (13.8% of target)**.

| Segment | Target | Capacity, current team | Hires planned | Capacity with hires | Shortfall |
|---|---|---|---|---|---|
| Logistics Mid-Market | EUR 978,196 | EUR 673,986 | 1 | EUR 958,311 | EUR 19,885 |
| Logistics Enterprise | EUR 2,877,048 | EUR 1,955,242 | 1 | EUR 2,780,069 | EUR 96,979 |
| Field Services SMB | EUR 230,164 | EUR 164,540 | 0 | EUR 164,540 | EUR 65,624 |
| Field Services Mid-Market | EUR 978,196 | EUR 652,254 | 0 | EUR 652,254 | EUR 325,942 |
| Retail Mid-Market | EUR 632,951 | EUR 380,365 | 0 | EUR 380,365 | EUR 252,586 |
| Healthcare Mid-Market | EUR 57,541 | EUR 24,797 | 0 | EUR 24,797 | EUR 32,744 |

The capacity gap alone calls for 6 hires. Only 2 are planned, because the account potential in Field Services Mid-Market and Retail Mid-Market does not carry another AE (the floor is 35% of the company average potential per slot). Those two segments keep a gap that needs either more new accounts or a lower target. H01: Logistics Mid-Market, planned start March 2027, latest start that still counts April 2027. H02: Logistics Enterprise, planned start March 2027, latest start that still counts March 2027.

The number of hires is a policy choice more than a result, because it moves with the territory support floor: with no floor the plan hires 6 and is EUR 215,232 short; at a floor of 34% it hires 3 and is EUR 573,636 short; at the 35% used here it hires 2 and is EUR 793,761 short. The full table is in [ASSUMPTIONS.md](ASSUMPTIONS.md).

Timing matters more than count. With the ramp of 0%, 0%, 25%, 50%, 75%, 100%, a hire in Logistics Enterprise who starts in January adds EUR 1,048,788 in the year and one who starts in June adds EUR 452,109, 43% of the January figure.

## Territories

Account potential (segment win rate times expected seats times price per seat, with customers scored on expansion headroom) was summed per AE. Today the biggest book holds 10.0 times the potential of the smallest, with a Gini figure of 0.41 (0 is perfectly even). The rebalance moves 54 of 600 accounts (9.0%) and brings the ratio to 5.1 and the Gini figure to 0.32 across the current AEs. It stops there because no further move passes the rules: nothing with an open Proposal or Negotiation deal moves, no customer leaves the AE who closed it in the last 183 days, every recipient covers the segment, and no recipient is pushed past its fair share plus the tolerance. The cap of 25% of a book leaving one AE was not reached (the largest share given up is 20%). What stops the rebalance is that every AE who covers the logistics segments, where the potential sits, already holds a full share or more. Moves balance potential. They are not a judgement on any rep's performance, and the data supports no rep move on performance grounds.

The potential of all 600 accounts adds up to EUR 4,060,251, 71% of the target. Today's accounts, worked at last year's win rates, do not reach the target on their own, so closing the gap also needs accounts that do not exist yet. New accounts are not scored here.

## Quotas

Quotas follow each AE's potential after the rebalance, scaled so the total is the target plus 10% over-assignment: **EUR 6,329,506**. New hires carry a quota ramped to their productive share of the year. Each quota stays within 50% of last year's unless the note says otherwise.

| Name | Segments | Last year | FY2027 quota | Change | Note |
|---|---|---|---|---|---|
| Jonas Weiler | LOG_MM, LOG_ENT | EUR 700,000 | EUR 1,050,000 | +50% | clamped to the ceiling |
| Lucia Ferrer | LOG_ENT, FS_MM, RET_MM | EUR 650,000 | EUR 975,000 | +50% | clamped to the ceiling |
| Mateusz Krol | FS_SMB, FS_MM | EUR 200,000 | EUR 300,000 | +50% | clamped to the ceiling |
| Sofie Dahl | RET_MM, HC_MM, FS_SMB | EUR 800,000 | EUR 599,129 | -25% |  |
| Niamh Gallagher | LOG_MM, FS_MM | EUR 500,000 | EUR 711,419 | +42% |  |
| Pieter van Dalen | LOG_ENT, RET_MM | EUR 900,000 | EUR 1,350,000 | +50% | clamped to the ceiling |
| Alina Rusu | FS_SMB, HC_MM, FS_MM | EUR 250,000 | EUR 375,000 | +50% | clamped to the ceiling |
| Hugo Lambert | RET_MM, LOG_MM, HC_MM | EUR 400,000 | EUR 600,000 | +50% | clamped to the ceiling |
| New AE H01 | LOG_MM |  | EUR 112,596 |  | ramped to 54% of a year |
| New AE H02 | LOG_ENT |  | EUR 256,362 |  | ramped to 54% of a year |
| Tomas Brandt |  | EUR 2,350,000 | EUR 3,036,725 |  | team total |
| Elena Marchetti |  | EUR 2,050,000 | EUR 3,292,781 |  | team total |

6 of the 8 current AEs sit at the edge of the band. The reason is the total: quotas add up to EUR 6,329,506, which is 44% above the EUR 4,400,000 that last year's quotas summed to, so the band binds before the potential shares can show. The column `unclamped_quota_eur` in `out/quota_sheet.csv` shows each quota before the band.

Quotas and capacity are built differently and do not match. The current AEs carry EUR 5,960,548 of quota against EUR 3,851,183 of modelled capacity (55% above). The planned hires carry EUR 368,958 of quota against EUR 1,109,152 of modelled capacity, because their quota follows the potential of the book they are given and their capacity follows the segment's productivity per slot. A VP should read the quota table as a distribution of the target, not as a forecast of what each AE will book.

Quota below last year's bookings: Sofie Dahl (bookings EUR 1,083,103, quota EUR 599,129), Pieter van Dalen (bookings EUR 1,415,988, quota EUR 1,350,000). Quotas follow account potential, and potential does not credit bookings made outside an AE's own accounts or segments. A VP should look at these before the sheet is final.

## Three risks

1. **Win rate.** A drop of 2 points in new-business win rate widens the shortfall to EUR 1,679,330, from EUR 793,761. It is the assumption the plan is most sensitive to (EUR 1,178,583 swing across the tested range). The company win rate on matured deals is 13.7%, so two points is a relative drop of about one seventh.
2. **Hiring slips.** If every hire starts 3 months later, the shortfall becomes EUR 1,294,959 (EUR 501,198 worse). The latest start month for each hire to count is in `out/hiring_plan.csv`.
3. **Concentration and thin evidence.** Logistics Enterprise is 50% of the target and rests on 12 won deals last year, so its productivity figure is blended toward the company figure and a single lost deal moves the plan. Healthcare Mid-Market has 4 won deals and gets no hire.

## Where to argue

The three assumptions that move the shortfall most are new-business win rate (swing EUR 1,178,583), productivity per slot (EUR 735,093) and hire start (EUR 501,198). The one that moves it least is seasonality by quarter (EUR 40,517). Each is in [ASSUMPTIONS.md](ASSUMPTIONS.md) with its source.
