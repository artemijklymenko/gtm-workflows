# Validation against the answer key

The answer key (`data/PLANTED_PATTERNS.md`) was in the repository throughout. The first analysis was written before this page and without consulting the key; with the key in the repository, that is stated, not proven. This page compares what the reports show with what was planted. Planted values are copied by hand from the answer key. 'This build' numbers are computed by `python workflows/forecast-and-pipeline/validate.py` with the same library code that produces the reports.

Verdicts: **found** (the reports show it, with numbers close to the planted ones), **partly** (shown, but weakly, late, or only after a change) and **missed** (the reports did not show it).

## Summary

| Pattern | Verdict | One line |
|---|---|---|
| 1. Slippage (pushes cluster at quarter end, pushed deals win less) | found | Pushed share 27.7% against 28 percent planted; pushed deals won 5.4% against 5.4 percent planted. |
| 2. Rep forecast behaviour (R10 over-commits, R07 sandbags) | partly | The track record shows R10 clearly. R07's sandbagging was not visible in the first build and was added after validation. The first build's rep calibration under-corrected R10 (since removed). |
| 3. Stalled deals | partly | The first build's 2.0x stalled rule carried no signal (15.6% against 14.7% win rate). Changed to 3.0x after validation. |
| 4. Rep x segment fit | missed | Not analysed. Out of scope for the forecast. Rep records are descriptive only. |
| 5. Weak segment (Healthcare MM) | partly | Shown in the first build as 10.0 percent because expansion deals were mixed in. Fixed after validation. |
| 6. Source effects | found | Win rate by source, amount and stage time match the planted values. |
| 7 to 10. Account fit, customer health, solution demand, quote exceptions | not relevant | Outside this project. |

## 1. Slippage

| Measure | This build | Planted |
|---|---|---|
| Closed new-business deals with at least one push | 111 of 401 (27.7%) | 111 of 396, 28 percent |
| Win rate, pushed deals | 5.4% (111 deals) | 5.4 percent (111 deals) |
| Win rate, never-pushed deals | 18.6% (290 deals) | 18.9 percent (285 deals) |
| Pushes that start from a date in the last 28 days of a quarter | 53.1% | 55 percent (32 percent if spread evenly) |
| Push rate per deal-week, 13 to 6 weeks to go, against 4 to 1 | 3.8% against 38.0% | Base chance 4 percent; 85 percent inside the window. Not directly comparable: the planted chance is per deal, this build's is per week. |
| Quarter-end pushes landing 7 to 35 days after the next quarter starts | 84% (median 23 days); the rest land outside that range, not investigated | The planted quarter-end shift is 7 to 35 days |
| Most pushes on one deal | 3 | At most 4 |

What the reports show: the appendix of `BACKTEST.md` (section "How dates move") has the push counts and the clustering at quarter end. The win rate by push count is no longer in a report; the table above is computed by this script. The match on win rate is close once expansion deals are left out. The first build included them and showed 24.3 percent for never-pushed deals and 7.0 percent for pushed ones. That is a change made after validation (CHANGELOG 12): expansion deals win far more often and are pushed less, so they blur the comparison.

What the build could not see: the key separates a real slip (odds multiplied by 0.15) from a catch-up push by an over-optimistic rep (0.5). A snapshot shows only that the date moved, so the two cannot be told apart. The shift into the next quarter (median 23 days after it starts) is in the data but the build does not use it.

## 2. Rep forecast behaviour

| Measure | This build | Planted |
|---|---|---|
| R10 closed deals ever in Commit that won | 4 of 31 (13%) | 10 percent (59 deals) |
| Other reps, same measure | 30 of 46 (65%) | 69 percent (102 deals) |
| R10 Commit won in the same quarter (the build's own measure) | 4 of 67 (6 percent), team 51 of 148 (34 percent) | Same direction |
| Share of Negotiation snapshot rows in Commit, R10 / R07 / others | 88% / 4% / 26% to 41% | 88 percent / 4 percent / up to 41 percent |
| R07 wins since 2025-12-01 never in Commit | 30 of 32 (94%) | 94 percent |
| Other reps, same measure | 21% | 21 percent |
| Pushes per 100 deal-weeks, R10 / R07 / others | 6.5 / 1.3 / 1.6 to 2.6 | R10 expects dates too early and gets pushed; R07 too late |

What the build found: R10's Commit record (4 of 67) is the starkest line in the track record (REP_RECORDS.md reports it as a descriptive count). The date habit shows up as R10 having by far the highest push rate and R07 the lowest.

What it missed or did badly:

- **The first build's rep calibration under-corrected R10.** Her Commit record is 4 of 67 against 51 of 148 for the team, but the calibration factor was floored at 0.5. The rep-calibrated method was removed after an independent review (CHANGELOG 15) because it never beat the simpler version, so this no longer affects any number. Rep records are now descriptive only (`reports/REP_RECORDS.md`).
- **R07's sandbagging was invisible in the first build.** R07 has 3 Commit deals on record. Her Best Case record (5 of 15 won) did register it, but the review pack never said so. A sandbagger's wins mostly never pass through Commit, which no category track record can show. **Post-validation change:** the review pack got a 'wins never in Commit' column and a note per rep, and a pushes-per-100-deal-weeks column. The design page listed pushes per rep as a check, and the first build did not deliver it.
- A deal that never reaches Commit is only counted by a method that includes Best Case or Pipeline deals.

Where the date habits show up in the forecast error: the key says R07's close dates are 120 to 145 percent of the true cycle, so her deals close before the date she gives. Of the EUR 855,008 won across the three backtest quarters by deals that were open on the first Monday but not due that quarter, R07 accounts for EUR 595,438 (70%). That is the largest share of any rep. It belongs to the under-forecast described in `BACKTEST.md`. The build reported the effect without tracing it to a rep.

## 3. Stalled deals

| Measure | This build, 2.0x rule (first build) | This build, 3.0x rule (now) | Planted (5x usual) |
|---|---|---|---|
| Closed new-business deals with a stage longer than the multiple | 135 | 59 | 15 |
| Win rate of those deals | 15.6% | 6.8% | 6.7 percent |
| Win rate of all other closed deals | 14.7% | 16.4% | 15.3 percent |
| Open deals past the multiple on 2026-11-30 | 73 of 236 | 64 of 236 | 37 of 236 |
| Stalled flag in the early warning, at least 4 weeks ahead: flagged / precision / recall / lift | 90 / 91% / 36% / 1.17 | 36 / 97% / 15% / 1.25 | - |
| Memo: at the planted 5.0x, on this build's typical times | - | 21 closed, won 4.8%, 41 open | 15 closed, 6.7 percent, 37 open |

The planted stall is 6 to 12 times the usual stage time. The first build called a deal stalled at 2.0 times the typical and so flagged almost a third of open deals. On closed deals that rule separated nothing: deals past 2.0 times won as often as the rest. That is a miss the build could have caught without the key, by testing the rule on closed deals. **Post-validation change:** the multiplier is now 3.0. It was picked as the lowest multiple at which closed deals past it won less than half as often as the rest (multiples from 2.0 to 6.0 in steps of 0.5 were tried on the closed deals; 3.0 is the first with a gap that large). The choice uses outcomes of closed deals, which the build had from the start, but it was made after reading the key, so it is not an independent test.

## 4. Rep x segment fit

Not analysed. The key plants a win multiplier and a cycle multiplier for each rep in each segment, strong in some and weak in others. The forecast build has no rep by segment view. The effect is part of why reps' category records differ, but a rep who is strong in one segment and weak in another shows one record. Cells hold 7 to 30 closed deals, so a record per rep and segment would mostly sit under the small-sample threshold.

## 5. Weak segment

| Measure | This build | Planted |
|---|---|---|
| Healthcare MM share of new in-window deals | 8.7% | 8.7 percent |
| Healthcare MM win rate, new business only | 3.6% (28 closed) | 3.6 percent (28 closed) |
| All other segments | 15.8% | 15.8 percent |
| First build's table (expansion deals included) | 10.0 percent on 30 resolved, level with Logistics Enterprise | - |

The first build mixed expansion deals into the segment win rates. That hid the size of the gap and put Healthcare MM level with Logistics Enterprise instead of clearly last. Expansion deals win about half the time, so a segment with two or three of them looks better than it is. The tables here leave expansion deals out of the segment and push-count win rates (CHANGELOG 12); the same tables were later removed from the reports (CHANGELOG 15.7). The forecast was not affected: segment is not a forecast input.

## 6. Source effects

| Source | Win rate, this build | Planted | Reached Qualified | Planted | Median amount | Planted | Stage time vs all-source median | Planted factor |
|---|---|---|---|---|---|---|---|---|
| inbound | 23.8% (193) | 23.8% (193) | 92% | 94% | EUR 20,544 | EUR 20,544 | 0.86 | 0.85 |
| outbound_sdr | 5.0% (161) | 5.0% (161) | 78% | 74% | EUR 24,000 | EUR 24,000 | 1.21 | 1.10 |
| partner | 12.8% (47) | 12.8% (47) | 90% | 89% | EUR 32,232 | EUR 32,232 | 1.55 | 1.45 |
| expansion (not in the key's win table) | - | - | - | - | - | - | 0.54 | 0.55 |

Found. The win rates and amounts equal the planted values. The stage-time ratios are close to the planted source factors, which is why the typical time is split by source. The share reaching Qualified differs by a few points because this build counts all new in-window deals, open ones included.

## 7 to 10

Account fit, customer health, solution demand and quote exceptions have no forecasting content. Not examined.

## Misses, in one place

1. The stalled rule at 2.0x was too loose to mean anything. Found by the key, fixable without it. Changed after validation.
2. Sandbagging (R07) and date habits per rep were not reported. Added after validation.
3. Expansion deals were mixed into win-rate tables. Changed after validation.
4. The first build's calibration floor held R10 at 0.5 times the team rate. Rep calibration was removed after review.
5. Rep by segment fit was not analysed.
6. A real slip cannot be told from a catch-up push in snapshot data.
7. The under-forecast from deals that close earlier than their date was reported but not traced to its main source, R07's late dates.

## Choices made after reading the key

- Stalled multiplier 2.0 to 3.0, chosen on closed deals after the key was read. Tables that depend on it (stalled flags, stalled lists, early warning) are not independent tests, and the stalled precision is in-sample.
- Rep-habit thresholds (push-rate multiple, wins never in Commit) and the Commit-record limits were set after reading the key.
- Expansion deals were left out of win-rate tables after the key showed them distorting segment rates. Those tables were later removed from the build, so the exclusion no longer applies (CHANGELOG 15 and DESIGN Amendments).
- The forecast and backtest were changed later too, after an independent review rather than the key: see CHANGELOG 15 and DESIGN Amendments. This file was regenerated from the current code.
