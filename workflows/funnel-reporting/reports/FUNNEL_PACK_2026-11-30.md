# Weekly funnel pack, Monday 2026-11-30

Data as of 2026-11-30. Weekly snapshots: 52 of 52 present, latest 2026-11-23.

Population: 597 new-business deals created from 2025-12-01 to 2026-11-30 (inbound, outbound_sdr, partner). 85 expansion deals are left out of every rate. Pre-window and legacy rows are left out because the lost deals before the window are missing.

Maturity age: 207 days. A creation month is mature when its last day plus 207 days is on or before 2026-11-30. Mature creation months: 2025-12 to 2026-04, 348 deals.

**Read this first.** Every win rate in this pack is computed on mature creation months only. A cohort created last month has mostly not closed, so its win rate looks terrible and means nothing. That is the most common mistake in funnel reporting. Section 3 shows the size of it on this data.

## 1. Headline metrics

Date-anchored rows compare 2026-09-01 to 2026-11-30 with 2026-06-01 to 2026-08-31. The win rate rows compare creation months 2026-03 to 2026-04 with 2026-01 to 2026-02, because only mature months may carry a win rate. A change is called only when both periods have at least 20 deals, the move is at least 10% and it clears the noise test. Otherwise the pack says no clear change. Both win rates count a deal that is still open as not won, so they are lower than a won over closed figure.

| Metric | This period | Prior period | Change | Basis |
|---|---|---|---|---|
| Opportunities created | 111 | 100 | no clear change (move of +11.0% is inside the noise, z = 0.76) | 111 and 100 deals |
| Pipeline created | EUR 5,222,400 | EUR 5,082,400 | no clear change (move of +2.8% is under the 10% threshold) | 111 and 100 deals |
| Win rate (by count) | 12.0% | 10.1% | no clear change (move of +18.3% is inside the noise, z = 0.49) | 117 and 168 deals, creation months 2026-03 to 2026-04 and 2026-01 to 2026-02 |
| Win rate (by value) | 9.8% | 6.0% | no clear change (move of +63.4% is inside the noise, 95% interval for the difference -0.05728 to 0.1677) | 117 and 168 deals, creation months 2026-03 to 2026-04 and 2026-01 to 2026-02 |
| Average deal size | EUR 48,767 | EUR 24,341 | no clear change (only 18 deals in the smaller period, the minimum is 20) | 23 and 18 deals |
| Sales cycle length (median days) | 108 days | 133 days | no clear change (only 18 deals in the smaller period, the minimum is 20) | 23 and 18 deals |
| Sales velocity | EUR 62 per day | EUR 22 per day | not tested | Not tested: a product of four inputs, each tested above. Win rate pooled over all mature months for both periods. |
| Pipeline coverage, next quarter | 4.0x | 6.7x | not tested | Point in time, not a sample, so no change call. Prior figure is the snapshot 13 weeks ago, for the quarter that followed it. |
| Source mix: inbound | 41.4% | 54.0% | no clear change (move of -23.3% is inside the noise, z = 1.82) | 111 and 100 deals |
| Source mix: outbound_sdr | 38.7% | 30.0% | no clear change (move of +29.1% is inside the noise, z = 1.33) | 111 and 100 deals |
| Source mix: partner | 19.8% | 16.0% | no clear change (move of +23.9% is inside the noise, z = 0.72) | 111 and 100 deals |

Sales velocity rose 2.8-fold (EUR 22 per day to EUR 62 per day) while none of its four inputs shows a called change. Win rate is held at one pooled figure for both periods, so it cannot move. 1 input(s) show no clear change on enough deals. 2 input(s) (average deal size, cycle length) rest on fewer than 20 won deals in the smaller period and are untested, which is not the same as unchanged. Velocity carries no test of its own, so on its own it would read as a large move. See the step to cut in the README.

**Where the guard stopped a false alarm.** 8 of the 9 rows with a change test moved by 10% or more. None cleared the guard. Read the count with care. The rows are not independent: the three source mix rows add to 100%, and average deal size and cycle length use the same won deals. The three largest moves:

| Metric | Apparent move | Figures | Deals | Why it is not a change |
|---|---|---|---|---|
| Average deal size | +100% | EUR 48,767 against EUR 24,341 | 23 and 18 | only 18 deals in the smaller period, the minimum is 20 |
| Win rate (by value) | +63% | 9.8% against 6.0% | 117 and 168 | move of +63.4% is inside the noise, 95% interval for the difference -0.05728 to 0.1677 |
| Source mix: outbound_sdr | +29% | 38.7% against 30.0% | 111 and 100 | move of +29.1% is inside the noise, z = 1.33 |

## 2. Stage funnel

Mature creation months 2025-12 to 2026-04. Conversion is deals that reached the next stage over deals that reached this stage. † marks a stage that fewer than 20 deals reached.

| Stage | Reached | Moved on | Conversion | Median days in stage | Lost here | Still open here |
|---|---|---|---|---|---|---|
| Discovery | 348 | 310 | 89.1% | 18 (348 passes) | 38 | 0 |
| Qualified | 310 | 263 | 84.8% | 25 (303 passes) | 40 | 7 |
| Solution Fit | 263 | 198 | 75.3% | 37 (249 passes) | 51 | 14 |
| Proposal | 198 | 127 | 64.1% | 29 (176 passes) | 49 | 22 |
| Negotiation | 127 | 39 | 30.7% | 33 (114 passes) | 75 | 13 |
| Closed Won | 39 |  |  |  |  |  |

Win rate (by count) over these months: 39 of 348 deals, 11.2%. Win rate (by value): 7.6%.

Open deals in these months: 56, of which 37 have had no stage change for 120 days or more. They stay open and count as not won. After the maturity age they are the part of the cohort that may never close.

Skipped stages: 0. Backward moves: 0. Repeated stages: 0. Deals with stage history out of time order: 0. These are counted from the stage history and never hidden. A skipped stage still counts as reaching the skipped stage.

![Stage funnel](charts/stage_funnel.png)

**By segment.** Win rate is by count. Total row is the funnel above.

| Segment | Deals | Won | Win rate (by count) | Discovery to Qualified | Qualified to Solution Fit | Solution Fit to Proposal | Proposal to Negotiation | Negotiation to Closed Won |
|---|---|---|---|---|---|---|---|---|
| Field Services Mid-Market | 69 | 8 | 11.6% | 91% | 87% | 69% | 55% | 38% |
| Field Services SMB | 60 | 12 | 20.0% | 87% | 81% | 79% | 67% | 55% |
| Healthcare Mid-Market | 26 | 1 | 3.8% | 85% | 91% | 90% | 61%† | 9%† |
| Logistics Enterprise | 53 | 2 | 3.8% | 85% | 73% | 76% | 64% | 12%† |
| Logistics Mid-Market | 80 | 10 | 12.5% | 94% | 89% | 72% | 75% | 28% |
| Retail Mid-Market | 60 | 6 | 10.0% | 88% | 87% | 78% | 58% | 29% |
| **All** | 348 | 39 | 11.2% | 89% | 85% | 75% | 64% | 31% |

**By source.** Win rate is by count. Total row is the funnel above.

| Source | Deals | Won | Win rate (by count) | Discovery to Qualified | Qualified to Solution Fit | Solution Fit to Proposal | Proposal to Negotiation | Negotiation to Closed Won |
|---|---|---|---|---|---|---|---|---|
| inbound | 140 | 27 | 19.3% | 96% | 91% | 80% | 74% | 37% |
| outbound_sdr | 146 | 6 | 4.1% | 79% | 76% | 68% | 54% | 19% |
| partner | 62 | 6 | 9.7% | 97% | 88% | 75% | 55% | 27% |
| **All** | 348 | 39 | 11.2% | 89% | 85% | 75% | 64% | 31% |

**By account executive.** Win rate is by count. Total row is the funnel above.

| Account executive | Deals | Won | Win rate (by count) | Discovery to Qualified | Qualified to Solution Fit | Solution Fit to Proposal | Proposal to Negotiation | Negotiation to Closed Won |
|---|---|---|---|---|---|---|---|---|
| Jonas Weiler | 49 | 4 | 8.2% | 94% | 78% | 69% | 76% | 21%† |
| Lucia Ferrer | 37 | 5 | 13.5% | 95% | 86% | 73% | 73% | 31%† |
| Mateusz Krol | 38 | 4 | 10.5% | 84% | 81% | 77% | 40% | 50%† |
| Sofie Dahl | 57 | 11 | 19.3% | 81% | 78% | 78% | 71% | 55% |
| Niamh Gallagher | 43 | 3 | 7.0% | 91% | 90% | 71% | 72% | 17%† |
| Pieter van Dalen | 27 | 2 | 7.4% | 96% | 73% | 79%† | 60%† | 22%† |
| Alina Rusu | 52 | 3 | 5.8% | 92% | 96% | 80% | 51% | 16%† |
| Hugo Lambert | 45 | 7 | 15.6% | 84% | 92% | 74% | 69% | 39%† |
| **All** | 348 | 39 | 11.2% | 89% | 85% | 75% | 64% | 31% |

## 3. Cohort view and the maturity point

Each row is a creation month. Each column is months since creation. A cell is the share of that month's deals that were won by the end of that month. Cells in italics are younger than the maturity age of 207 days, so they are still rising. Plain cells are past it. Blank cells have not happened yet.

| Creation month | Deals | M0 | M1 | M2 | M3 | M4 | M5 | M6 | M7 | M8 | M9 | M10 | M11 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2025-12 | 63 | *0.0%* | *0.0%* | *1.6%* | *1.6%* | *7.9%* | *9.5%* | *11.1%* | 11.1% | 12.7% | 12.7% | 12.7% | 12.7% |
| 2026-01 | 89 | *0.0%* | *0.0%* | *1.1%* | *2.2%* | *5.6%* | *7.9%* | *7.9%* | 7.9% | 7.9% | 7.9% | 9.0% |  |
| 2026-02 | 79 | *0.0%* | *0.0%* | *1.3%* | *8.9%* | *10.1%* | *11.4%* | *11.4%* | 11.4% | 11.4% | 11.4% |  |  |
| 2026-03 | 64 | *0.0%* | *0.0%* | *1.6%* | *1.6%* | *6.2%* | *9.4%* | *10.9%* | 10.9% | 12.5% |  |  |  |
| 2026-04 | 53 | *0.0%* | *0.0%* | *0.0%* | *3.8%* | *7.5%* | *9.4%* | *11.3%* | 11.3% |  |  |  |  |
| 2026-05 (not mature) | 38 | *0.0%* | *0.0%* | *5.3%* | *5.3%* | *7.9%* | *13.2%* | *13.2%* |  |  |  |  |  |
| 2026-06 (not mature) | 43 | *0.0%* | *0.0%* | *2.3%* | *4.7%* | *4.7%* | *11.6%* |  |  |  |  |  |  |
| 2026-07 (not mature) | 32 | *0.0%* | *0.0%* | *0.0%* | *9.4%* | *12.5%* |  |  |  |  |  |  |  |
| 2026-08 (not mature) | 25 | *0.0%* | *0.0%* | *8.0%* | *20.0%* |  |  |  |  |  |  |  |  |
| 2026-09 (not mature) | 37 | *0.0%* | *2.7%* | *5.4%* |  |  |  |  |  |  |  |  |  |
| 2026-10 (not mature) | 33 | *0.0%* | *0.0%* |  |  |  |  |  |  |  |  |  |  |
| 2026-11 (not mature) | 41 | *0.0%* |  |  |  |  |  |  |  |  |  |  |  |

![Cohort heat table](charts/cohort_heat.png)

**Worked example.** The last three creation months (2026-09 to 2026-11) hold 111 deals and 2 have been won, so the figure a dashboard would show today is 1.8%. The mature months (2025-12 to 2026-04) give 39 of 348, which is 11.2%. The gap is 9.4 points, and it is only age: the same formula, applied to deals that have had time to close.

Taking every month of the window together, as a naive report does, gives 10.1% (60 of 597). That is 1.2 points under the matured figure, and it moves every week as young cohorts age.

![Naive against matured win rate by creation month](charts/naive_vs_matured.png)

The maturity age is read from the data (the 90th percentile of days to close over deals that have closed). Open deals are missing from that sample, so the age is biased low. Check: 3 of the 39 won deals in the mature months took longer than the maturity age to win, so the matured figure still creeps up a little as late closers arrive.

## 4. Leak finder

Cells where conversion is furthest below the rest of the funnel, ranked by gap in points times the open pipeline now sitting there (EUR at stake). For a step, EUR at stake is the open value that would have moved one step further at the rate of the rest. It is not expected revenue. The end to end table is closer to revenue. A cell needs at least 20 deals reaching the step. 80 cells were too thin and are not ranked. 82 cells were tested.

**By segment, step by step.**

| Cell | Step | Moved on | Cell rate | Rest rate | Gap (points) | Open deals | Open value | At stake |
|---|---|---|---|---|---|---|---|---|
| Logistics Enterprise | Qualified to Solution Fit | 33 of 45 | 73% | 87% | 13 | 14 | EUR 2,546,000 | EUR 342,669 |
| Field Services Mid-Market | Proposal to Negotiation | 21 of 38 | 55% | 66% | 11 | 7 | EUR 375,094 | EUR 41,211 |
| Field Services Mid-Market | Solution Fit to Proposal | 38 of 55 | 69% | 77% | 8 | 12 | EUR 366,700 | EUR 28,721 |
| Logistics Mid-Market | Solution Fit to Proposal | 48 of 67 | 72% | 77% | 5 | 16 | EUR 574,300 | EUR 28,077 |
| Logistics Enterprise | Discovery to Qualified | 45 of 53 | 85% | 90% | 5 | 3 | EUR 455,700 | EUR 22,443 |

**By source, step by step.**

| Cell | Step | Moved on | Cell rate | Rest rate | Gap (points) | Open deals | Open value | At stake |
|---|---|---|---|---|---|---|---|---|
| partner | Proposal to Negotiation | 22 of 40 | 55% | 66% | 11 | 22 | EUR 2,011,077 | EUR 230,383 |
| outbound_sdr | Proposal to Negotiation | 32 of 59 | 54% | 68% | 14 | 17 | EUR 1,249,124 | EUR 176,227 |
| outbound_sdr | Solution Fit to Proposal | 59 of 87 | 68% | 79% | 11 | 22 | EUR 1,450,100 | EUR 161,848 |
| outbound_sdr | Qualified to Solution Fit | 87 of 115 | 76% | 90% | 15 | 16 | EUR 969,500 | EUR 141,588 |
| outbound_sdr | Negotiation to Closed Won | 6 of 32 | 19% | 35% | 16 | 9 | EUR 683,879 | EUR 109,331 |

**By segment and source, step by step.**

| Cell | Step | Moved on | Cell rate | Rest rate | Gap (points) | Open deals | Open value | At stake |
|---|---|---|---|---|---|---|---|---|
| Logistics Enterprise and outbound_sdr | Qualified to Solution Fit | 16 of 26 | 62% | 87% | 25 | 3 | EUR 606,800 | EUR 154,330 |
| Logistics Mid-Market and outbound_sdr | Solution Fit to Proposal | 13 of 24 | 54% | 77% | 23 | 9 | EUR 321,400 | EUR 74,691 |
| Logistics Enterprise and outbound_sdr | Discovery to Qualified | 26 of 32 | 81% | 90% | 9 | 2 | EUR 240,100 | EUR 20,705 |
| Retail Mid-Market and outbound_sdr | Discovery to Qualified | 23 of 29 | 79% | 90% | 11 | 3 | EUR 104,300 | EUR 11,117 |
| Field Services Mid-Market and inbound | Solution Fit to Proposal | 22 of 30 | 73% | 76% | 2 | 6 | EUR 262,200 | EUR 5,777 |

**End to end.** The same test on the whole funnel, Discovery to Closed Won.

| Cell | Won of created | Cell win rate | Rest win rate | Gap (points) | Open deals | Open value | At stake |
|---|---|---|---|---|---|---|---|
| Logistics Enterprise | 2 of 53 | 3.8% | 12.5% | 8.8 | 48 | EUR 9,122,422 | EUR 799,926 |
| outbound_sdr | 6 of 146 | 4.1% | 16.3% | 12.2 | 73 | EUR 4,799,803 | EUR 586,874 |
| Logistics Enterprise and outbound_sdr | 2 of 32 | 6.2% | 11.7% | 5.5 | 17 | EUR 3,253,676 | EUR 177,614 |
| partner | 6 of 62 | 9.7% | 11.5% | 1.9 | 66 | EUR 5,690,367 | EUR 105,900 |
| Logistics Mid-Market and outbound_sdr | 1 of 32 | 3.1% | 12.0% | 8.9 | 16 | EUR 643,168 | EUR 57,244 |
| Healthcare Mid-Market | 1 of 26 | 3.8% | 11.8% | 8.0 | 25 | EUR 622,369 | EUR 49,510 |
| Retail Mid-Market and outbound_sdr | 0 of 29 | 0.0% | 12.2% | 12.2 | 13 | EUR 388,583 | EUR 47,507 |
| Field Services Mid-Market and outbound_sdr | 0 of 22 | 0.0% | 12.0% | 12.0 | 13 | EUR 346,398 | EUR 41,440 |

Read the sample next to each row. A step with 20 deals moves by 5 points for every deal. Open deals and value are all new-business deals now sitting at that step, including deals created before the window.

## 5. Sources and their economics

Opportunities created, 2026-09-01 to 2026-11-30 against 2026-06-01 to 2026-08-31.

| Source | This period | Share | Prior period | Share |
|---|---|---|---|---|
| inbound | 46 | 41.4% | 54 | 54.0% |
| outbound_sdr | 43 | 38.7% | 30 | 30.0% |
| partner | 22 | 19.8% | 16 | 16.0% |
| Total | 111 | 100.0% | 100 | 100.0% |

Economics use mature creation months 2025-12 to 2026-04 with exactly one valid spend row. Payback uses a gross margin of 75% (an assumption). Spend is channel spend only, with no sales pay, tools or overhead, so cost per won deal and payback are lower than a fully loaded figure. The spend file is generated for this build from deal volumes, so cost per opportunity follows the volumes by construction. † marks fewer than 10 won deals.

| Source | Months used | Spend | Opportunities | Cost per opportunity | Won | Cost per won deal | Average won deal | Payback |
|---|---|---|---|---|---|---|---|---|
| inbound | 2025-12, 2026-01, 2026-02, 2026-03, 2026-04 | EUR 100,990 | 140 | EUR 721 | 27 | EUR 3,740 | EUR 16,525 | 3.6 months |
| outbound_sdr | 2025-12, 2026-01, 2026-03, 2026-04 | EUR 152,480 | 114 | EUR 1,338 | 4† | EUR 38,120 | EUR 151,523 | 4.0 months |
| partner | 2025-12, 2026-01, 2026-02, 2026-04 | EUR 56,780 | 51 | EUR 1,113 | 4† | EUR 14,195 | EUR 34,047 | 6.7 months |

Spend problems found: inbound 2026-08 (the spend row is negative); outbound_sdr 2026-02 (repeated with different values); partner 2026-03 (no spend row); partner 2026-09 (the spend row is not a number). Months inside the mature window that were dropped: outbound_sdr 2026-02, partner 2026-03.

Rows repeated with the same value and counted once: inbound 2026-01.

## 6. Definitions used

Full text, with populations and exclusions, in [METRIC_DICTIONARY.md](METRIC_DICTIONARY.md).

| Metric | Definition | Owner |
|---|---|---|
| `opportunities_created` | Number of new-business deals created in the period. | RevOps Lead |
| `pipeline_created` | Annual recurring amount on the first stage-history row of the deals created in the period. | VP Sales |
| `stage_conversion` | Deals that reached the next stage divided by deals that reached this stage. "Reached" is the highest stage ever recorded, so a skipped or repeated stage cannot push a figure past 100 percent. The last step is Negotiation to Closed Won. | Sales Manager |
| `win_rate_count` | Won deals divided by all deals created in the cohort. A deal that is still open counts as not won. | VP Sales |
| `win_rate_value` | Amount of won deals divided by amount of all deals created in the cohort. Amount is the latest amount on the deal. | Head of Finance |
| `cohort_won_share` | Deals created in a month that were won by the end of a later month, divided by deals created in that month. Not a win rate. It exists for the cohort table and for showing why an immature cohort looks poor. | RevOps Lead |
| `average_deal_size` | Mean annual recurring amount of won deals. | Head of Finance |
| `sales_cycle_days` | Median days from creation to close of won deals. | Sales Manager |
| `pipeline_coverage` | Open pipeline with an expected close date in the next calendar quarter divided by one quarter of the annual quota. | VP Sales |
| `sales_velocity` | Opportunities created per day, times win rate by count, times average deal size, divided by median cycle days. | RevOps Lead |
| `source_mix` | Share of opportunities created by source. | Marketing Lead |
| `cost_per_opportunity` | Channel spend divided by opportunities created from that source, over the same months. | Marketing Lead |
| `cost_per_won_deal` | The same spend divided by deals won from those creation months. | Head of Finance |
| `payback_months` | Cost per won deal divided by the monthly gross profit of an average won deal (average annual amount over 12, times the gross margin in config.yaml). | Head of Finance |
| `maturity_age_days` | The 90th percentile of days from creation to close over resolved new-business deals. A creation month is mature when its last day plus this age is on or before the as-of date. | RevOps Lead |
| `time_in_stage_days` | Median days spent in a stage over completed passes, from the stage history. | Sales Manager |
| `stage_moves_out_of_order` | Moves that skip a stage, go back, or repeat the same stage, counted from the stage history and shown in the funnel. | RevOps Lead |

## Data quality

Rows quarantined (see `out/quarantine.csv`): 4. By file: channel_spend_monthly.csv 4.

Freshness check passed: latest snapshot 2026-11-23, 52 weekly snapshots, none missing.
