# Assumptions

Every assumption in the plan, its value, where it came from and how far it moves the plan. Sensitivity is measured as the change in the EUR shortfall of capacity against target, with the base hiring plan held fixed. The base shortfall is EUR 793,761.

| Assumption | Value | Config key | Source | Swing in shortfall | Range tested |
|---|---|---|---|---|---|
| Growth on baseline | 25% | `target.growth_rate` | Policy input. Baseline is the data window. | EUR 422,983 | 20% to 30% |
| Segment split of the target | LOG_MM 17%, LOG_ENT 50%, FS_SMB 4%, FS_MM 17%, RET_MM 11%, HC_MM 1% | `target.segment_share` | Policy input. Last year's mix is in `out/baseline_segments.csv`. | EUR 112,792 | 45% to 55% |
| Productivity per slot | FY2026 level: LOG_MM EUR 533k, LOG_ENT EUR 1.55m, FS_SMB EUR 149k, FS_MM EUR 413k, RET_MM EUR 268k, HC_MM EUR 26k | `from data` | Segment bookings divided by AE slots, `out/baseline_segments.csv`. | EUR 735,093 | 110% to 90% |
| Thin-segment blend | under 15 won deals, pseudo-weight 5 | `baseline.thin_segment_won_deals, thin_segment_blend` | Segments under 15 won deals are blended toward the company figure and never credited above their own. | EUR 96,979 | as built to off (use raw segment productivity) |
| Ramp for new hires | 0%, 0%, 25%, 50%, 75%, 100% | `capacity.ramp` | Brief default. | EUR 285,857 | one month faster to one month slower |
| Annual attrition | 10% | `capacity.attrition_annual` | Assumption. No attrition data exists. | EUR 423,263 | 5% to 20% |
| Seasonality by quarter | index 0.94, 0.95, 1.07, 1.04 | `capacity.seasonality, seasonality_shrink` | Quarter shares of baseline bookings, shrunk halfway to flat. | EUR 40,517 | on (as built) to off (flat quarters) |
| New-business win rate | LOG_MM 15.4%, LOG_ENT 9.4%, FS_SMB 19.5%, FS_MM 12.4%, RET_MM 12.9%, HC_MM 7.8% | `from data` | Won over closed, matured in-window new-business deals, shrunk toward the company rate. | EUR 1,178,583 | +2 points to -2 points |
| Hire start | March 2027 | `hiring.earliest_start_month` | Assumption: time to recruit after sign-off. | EUR 501,198 | as planned to 3 months later |
| Over-assignment | 10% | `quota.over_assignment` | Policy input. | Moves the quota total one for one. Does not touch capacity. | not tested |
| Quota band | +/-50% | `quota.band` | Policy input. | Decides which quotas are clamped. Does not touch capacity. | not tested |
| Territory tolerance, move cap, hire weight | 15%, 25%, 0.4 | `territory.*` | Policy inputs. | Change the moves and each AE's quota, not capacity. | not tested |
| Hire floor and territory support floor | EUR 100,000, 35% | `hiring.min_hire_contribution, territory.support_floor` | Assumptions. | Decide whether a segment gets a hire. The hire count moves with the floor: see the table below. | not tested |

## Sensitivity, largest first

| Rank | Assumption | Low case | High case | Shortfall, low | Shortfall, high | Swing | Swing in total capacity |
|---|---|---|---|---|---|---|---|
| 1 | New-business win rate | +2 points | -2 points | EUR 500,747 | EUR 1,679,330 | EUR 1,178,583 | EUR 1,771,139 |
| 2 | Productivity per slot | 110% | 90% | EUR 554,701 | EUR 1,289,794 | EUR 735,093 | EUR 992,067 |
| 3 | Hire start | as planned | 3 months later | EUR 793,761 | EUR 1,294,959 | EUR 501,198 | EUR 501,198 |
| 4 | Annual attrition | 5% | 20% | EUR 660,499 | EUR 1,083,762 | EUR 423,263 | EUR 430,754 |
| 5 | Growth on baseline | 20% | 30% | EUR 600,942 | EUR 1,023,925 | EUR 422,983 | EUR 0 |
| 6 | Ramp length | one month faster | one month slower | EUR 676,897 | EUR 962,753 | EUR 285,857 | EUR 334,149 |
| 7 | Logistics Enterprise share of target | 45% | 55% | EUR 984,487 | EUR 871,695 | EUR 112,792 | EUR 0 |
| 8 | Thin-segment blend | as built | off (use raw segment productivity) | EUR 793,761 | EUR 696,782 | EUR 96,979 | EUR 727,571 |
| 9 | Seasonality by quarter | on (as built) | off (flat quarters) | EUR 793,761 | EUR 834,278 | EUR 40,517 | EUR 40,517 |

The shortfall is counted per segment and never below zero, so a segment that moves into surplus hides part of the change. The last column is the plain change in total capacity and is not clipped. It is the fairer size for the thin-segment blend and for productivity.

![Sensitivity](charts/sensitivity.png)

## Territory support floor and the hire count

The hiring plan is capped by how much account potential a segment holds per slot. The table re-plans the hires at other floors, with the same targets and the same capacity rules.

| Floor | Hires planned | Segments hired into | Capacity with hires | Shortfall |
|---|---|---|---|---|
| none | 6 | FS_MM, LOG_ENT, LOG_MM, RET_MM | EUR 5,685,845 | EUR 215,232 |
| 25% | 4 | FS_MM, LOG_ENT, LOG_MM, RET_MM | EUR 5,323,090 | EUR 431,006 |
| 30% | 3 | FS_MM, LOG_ENT, LOG_MM | EUR 5,180,460 | EUR 573,636 |
| 34% | 3 | FS_MM, LOG_ENT, LOG_MM | EUR 5,180,460 | EUR 573,636 |
| 35% | 2 | LOG_ENT, LOG_MM | EUR 4,960,335 | EUR 793,761 |
| 45% | 1 | LOG_ENT | EUR 4,676,011 | EUR 1,078,085 |

The floor used in the plan is 35%. Hires added at lower floors go to segments whose accounts already hold less potential per AE than the company average, so a new hire there would start with a thin book.

## Seasonality rests on one year

Raw quarter shares of baseline bookings, with a 90 percent bootstrap interval from 300 resamples of the 126 won deals (seed 20261211):

| Quarter | Raw share | Interval | Index used |
|---|---|---|---|
| Q1 | 22.0% | 10.4% to 36.1% | 0.94 |
| Q2 | 22.3% | 12.2% to 34.7% | 0.95 |
| Q3 | 28.7% | 13.1% to 40.6% | 1.07 |
| Q4 | 27.0% | 13.6% to 43.1% | 1.04 |

Every interval contains a flat 25 percent. One year of data cannot show a seasonal pattern, which is why the index is pulled halfway back to flat.

## Refinements compared

| Refinement | What it changes | EUR changed | Share of target |
|---|---|---|---|
| Seasonality by quarter | monthly phasing of capacity and the timing value of a hire | EUR 40,517 | 0.70% |
| Expansion potential score for customers | which accounts move and what each AE's quota is | EUR 58,756 | 1.02% |

Annual capacity differs by EUR 40517, shortfall by EUR 40517, hires the gap calls for: 6 with it, 6 without.
Quota worth EUR 58756 changes hands. 34 of 76 moves differ.

The refinement that changes the plan least is **Seasonality by quarter**.
