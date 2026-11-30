# Change log

One entry per piece or fix, in the order the work was done.

## 1. Design page
Wrote `DESIGN.md` before any code. Definitions and thresholds fixed in `config.yaml` at the same time.

## 2. Piece a: loader and quarter helpers
- Added `config.yaml`, `forecastlib/{config,quarters,loader,outcomes}.py`.
- Tests: 8 passed. Hand-computed weeks-to-quarter-end (for example Monday 2026-11-30 gives 5, Monday 2026-01-05 gives 13), quarter boundaries, a deal closing at exactly 00:00 on a Monday staying open in that snapshot, and the loader on tiny CSVs.
- Checked the committed data before building on it: final history amount equals `deals.csv` amount for all 958 deals; the stage in all 14,874 snapshot rows matches the stage history at that moment; no deal disappears and reappears between snapshots; all 51 gaps between snapshots are exactly 7 days.
- Learned: the history runs to 2026-11-30T21:48, so `deals.csv` is the state at the END of 2026-11-30. The last weekly snapshot is 2026-11-23. The review pack therefore builds a 2026-11-30 snapshot from `deals.csv` and treats its cutoff as the end of that day. Every other snapshot is taken at 00:00 of its Monday.

## 3. Piece b: push detection
- Added `forecastlib/pushes.py`: pushes between consecutive snapshots, push counts per deal (never counting pushes after a given date), push rate by weeks to quarter end, a bulk-edit detector, win rate by number of pushes.
- Tests: 7 new, 15 in total, all passed. Fixture of 5 deals over 3 snapshots with hand-computed answers. It checks that exactly 7 days counts as a push, 5 days does not, moving earlier does not, and a deal new in a snapshot cannot be pushed.
- First run on the committed data: 331 pushes on 291 deals. Win rate for resolved in-window deals is 24.3 percent with 0 pushes (334 deals), 7.2 percent with 1 (111) and 5.6 percent with 2 (18). The push rate of in-quarter deals rises from 2.5 percent a week at 13 weeks to go to 31.1 percent at 4 weeks to go and 76.9 percent at the last week.
- What broke: the bulk-edit threshold I wrote in the design (25 percent of in-quarter deals pushed in one week) fired in 16 of 52 weeks, almost all in the last 4 weeks of a quarter. By then few deals are still due in the quarter, so the share is naturally high. I raised the threshold to 50 percent. It is a reporting threshold only and no forecast number uses it.
- Learned: pushes are a late-quarter phenomenon, not a steady drip. Win rate by push count carries survivorship bias, since a deal that stays open longer has more weeks to be pushed. The report states this next to the table.

## 4. Piece c: typical time in stage and stalled deals
- Added `forecastlib/stages.py`: completed stays before a cutoff, typical (median of forward stays) at three levels of detail, stalled detection for any snapshot, stage summary.
- Tests: 6 new, 21 in total, all passed. Hand-computed: median of stays of 10, 20, 30 days is 20; a lost stay of 100 days is ignored; a stay that ended after the cutoff is ignored; 61 days against a typical of 20 is a ratio of 3.05 and stalled; exactly at the multiplier is not stalled.
- Design change made while building, before any forecast was run: the design said the typical would split by size band only. A first look at the history showed that source matters as much. At 2026-11-24, median days in Solution Fit before moving on: partner 49.6, outbound 38.5, inbound 26.9, expansion 16.5. By size band, Discovery takes 9.6 days for SMB and 29.5 for Enterprise. The lookup is now stage + size band + source, falling back to stage + size band, then stage, whenever a cell has fewer than 20 stays. `DESIGN.md` section 3 was updated.
- First run on the committed data, snapshot 2026-11-23: 74 of 238 open deals are stalled at 2.0 times the typical. That is 31 percent, which is a lot. Part of the reason is that the typical only uses stays that have finished, which are biased short (a stay that is still running cannot be counted yet). Whether the flag is useful is tested in piece g, not assumed here.

## 5. Piece d: forecast category track record
- Added `forecastlib/track.py`: observations (one deal, one finished quarter, one category), layered team rates (prior, then whole-quarter rate, then rate per weeks-to-go bucket), rep factors with the small-sample fallback, Commit accuracy by team, rep and quarter.
- Tests: 9 new, 30 in total, all passed. Hand-computed: with 1 win in 2 Commit deals and a prior of 0.80 at strength 10 the team rate is 0.75; a rep with no Commit deals gets factor 1.0 and is marked as a fallback; a rep with a 0 percent record is clipped at the minimum factor. A no-lookahead test changes the data of the next quarter and checks the observations do not move. A quarter that ends on 31 March is not "finished" as of 31 March.
- First run on the committed data, weights as of 2026-10-05 (four finished quarters, the first only partly observed): team Commit rate 37.3 percent (148 deals, 51 won), Best Case 9.5 percent (179, 15), Pipeline 4.4 percent (160, 7). Rates fall with weeks to go: Commit 42 percent at 13-9 weeks, 27 percent at 8-5 and 15 percent at 4-1, so a deal still in Commit with three weeks left is a weaker signal than one in Commit early. The weeks-to-go layer was in the design for this reason.
- Rep spread is wide. R10 has 67 Commit deals and 4 won (6 percent). R09 has 11 and 8 won (73 percent). R10's raw factor would be about 0.17, but the factor floor of 0.5 set in the design holds it at 0.5. I did not change the floor. A wider floor is tested as a sensitivity run in the backtest, and the headline uses the floor as designed.
- Cold start: as of 2026-01-05 the only finished quarter is 2025-Q4, observed for December only (5 snapshots). It gives 8 Commit deals, 0 won. The shrinkage pulls the Commit rate to 0.44 from the 0.80 prior. This is what Q1 2026 will be forecast with.

## 6. Piece e: the forecast
- Added `forecastlib/forecast.py` with five methods on the same footing: raw Commit (1), Commit and Best Case with team weights (2, `team_cb`), the same plus Pipeline (`team_all`, an ablation), rep-calibrated weights (`rep_cal`, an ablation) and rep-calibrated weights with risk adjustments (3, `rep_cal_risk`). Added `engine.py` to cache weights, typical stage times, flags and risk multipliers per snapshot date.
- Tests: 9 new. Hand-computed: Commit at face value, team weights (0.5 on 30,800 plus 0.2 on 40,000 gives 23,400), rep factors, risk multipliers by flag count, probability capped at 1, a deal closing at exactly 00:00 on the snapshot Monday still counted as open, the range staying between closed won and total pipeline.
- Decision: an open deal whose expected close date is earlier than the snapshot date but inside the quarter is counted (it is overdue, not gone). A deal whose expected date is before the quarter began is left out and counted as stale.
- The range: 80 percent, from deal-by-deal chance plus uncertainty in each win rate (see `DESIGN.md` section 4).

## 7. Piece g (code): flags and the early-warning evaluation
- Added `forecastlib/flags.py` and `forecastlib/warning.py`. Tests for each flag alone, for the fallback rule (a rep with too few deals is never flagged on record), for the last-4-weeks window edge (3 June is inside, 2 June is not for a quarter ending 30 June) and for precision, recall and lead time on a hand-made fixture of five deals.
- A first fixture test failed because my hand count of weeks to quarter end was wrong (Monday 13 April has 79 days left, which is 12 weeks, not 11). The code was right and the hand count was fixed.
- Extra, not in the design: a no-skill baseline ("flag every Best Case deal") and a version of the lead time that ignores the standing `rep_record` flag. Both were added after a first look at the numbers, because 48 of the first 86 flags fired at week 13 and the lead times looked too good. They are reported next to the headline numbers, not instead of them.

## 8. Piece f (code): backtest, and a fix to the risk multipliers
- Added `forecastlib/backtest.py`: forecast at each of the 13 Mondays of 2026-Q1, Q2 and Q3 against the final quarter bookings, error by weeks to quarter end, range coverage, and a split of where the late wins came from.
- Added `tests/test_no_lookahead.py`. It damages everything dated after a snapshot (later snapshots, later closes, later stage changes, deals created later) and checks forecasts for all five methods and the flags do not move, at three dates. I also checked that the test has teeth: an engine deliberately given future weights fails it.
- What broke: the first backtest had the risk-adjusted method (3) worse than plain Commit and Best Case (mean absolute error 24.9 percent against 23.5 percent, bias -24.8 percent). Cause: the risk multipliers were measured against the plain team rate, then applied on top of rep factors, and the rep-record flag is the rep factor in another form. The same risk was counted twice, and flags that overlap were multiplied together (two flags could give 0.2 x 0.25). The fix: multipliers are measured against the rep-calibrated probability the forecast starts from, and are grouped by number of flags (one, two or more) instead of per flag. After the fix, method 3 scored 23.8 percent. It improved but is still not better than method 2 with Pipeline or plain rep calibration (see the backtest report). The cause of the remaining gap is below.
- What I learned from the diagnosis: every weighted method under-forecasts (mean bias -17 to -24 percent), raw Commit does not (-8 percent). Part of the gap is deals that were not due this quarter at the snapshot but closed in it. In Q3, for example, 6 deals worth 572,494 EUR were open at the first Monday with an expected close after the quarter and closed within it. A date-based forecast cannot see those. They are reported in `BACKTEST.md` as a separate "not forecastable by date" line and are not hidden inside the error.

## 9. Piece h: coverage, stage conversion, time in stage by group
- Added `forecastlib/coverage.py`: coverage for the team or one rep, a series per quarter, stage conversion by source or segment, median time in stage by group.
- Tests: 6 new, 59 in total, all passed. Hand-computed: quarterly quota 300,000 from annual quotas of 400,000 and 800,000; coverage 600,000 / 250,000 = 2.4 after 50,000 won; a deal due next quarter is not counted; coverage is undefined once quota is met; a deal still open in a stage is left out of that stage's conversion denominator.
- Quarterly quota for the whole team is 1,100,000 EUR (annual 4,400,000 from the 8 AEs, divided by 4). The company brief states no other rule, so none was used.
- First run: coverage at the first Monday was 4.4x in Q1 and 5.5x in Q3. Q1 and Q2 still finished below quota. In Q4 the team has already won 1,209,205 EUR by 2026-11-30, 110 percent of quarterly quota, so team coverage against remaining quota is undefined for the review pack. The pack shows attainment and per-rep coverage instead.
- Learned: coverage as a ratio explodes when remaining quota is small (71.6x in Q3 week 6). The chart in the report stops before that point and the table says why.
