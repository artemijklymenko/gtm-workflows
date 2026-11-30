# Change log

One entry per piece or fix, in order.

## 1. Design page
Wrote `DESIGN.md` before any code and committed it. No tests. Decisions that later changed are logged below.

## 2. Pieces a, b, c: loader, rep-by-segment table, mix adjustment
Added `config.yaml`, `segcov/load.py`, `segcov/stats.py`, `segcov/mix.py`, `segcov/cycle.py`, `segcov/cells.py`.
- Scope on the committed data: 597 in-window new-business deals, 401 of them closed, 60 won (company win rate 15.0 percent). 27 rep-by-segment cells have at least one closed deal or are covered today.
- Tests: hand-computed shrunk rate (3 of 10, segment 20 percent, k 15 gives 24 percent), Wilson interval, mix adjustment (an inbound-heavy rep with 4 of 10 and an outbound-heavy rep with 1 of 10 both adjust to the segment average of 2.5 wins), cycle ratio on a three-deal fixture.
- What broke: the first size-band cut used `int(q * n)` and `0.3333 * 6` gave index 1, not 2, so the hand-computed test failed. Switched to `round`.
- Learned: win rates are low (15 percent) and cells are tiny. The median cell has 13 closed deals and 1 win. Of 27 cells, 4 are strong, 12 moderate and 11 thin. Healthcare Mid-Market has 28 closed deals and 1 win, so every rep there is judged against a segment average near 4 percent.

## 3. Piece d: segment scorecard and sunset candidates
Added `segcov/scorecard.py`: status per segment (keep, watch, starved, sunset candidate) and costing of the three alternatives.
- Tests: a three-segment fixture with hand-computed company rate (9 of 50), bookings per slot, a starved segment and a sunset candidate (probability 0.99 below company, zero bookings). Committed-data regression: Healthcare Mid-Market is the only sunset candidate (1 win in 28 closed deals, 4 percent of company bookings per slot). Logistics Enterprise has a low win rate (3 of 44, probability 0.95 below company) but 2.3 times the company bookings per slot, so it is "watch", not a candidate.
- What broke, first: a fixture segment with zero wins crashed the average-won-size lookup (KeyError), then the posterior with a segment rate of 0 divided by zero. Fixed by falling back to the company average deal size, flooring the shrinkage target at 1 percent (`min_prior_rate`) and guarding the probability function. Real data could hit this too.
- What broke, second (design change made after seeing output): the "starved" test in DESIGN.md compared pipeline in EUR. That flagged Field Services SMB as starved only because its deals are small (2 percent of EUR pipeline, 15 percent of slots) and made Logistics Enterprise look 3.6 times oversupplied. The test now compares the share of deals created with the share of slots. EUR pipeline is still shown.
- Learned: Healthcare Mid-Market is the clear weak segment on every measure. The memo must not call Field Services SMB or Retail "bad" on EUR measures alone.

## 4. Pieces e and g: coverage map and capacity view
Added `segcov/assign.py` and `segcov/capacity.py`.
- Tests (17 new): each constraint on hand-made maps, thin cells never appear as drop or add candidates, a swap on direct evidence, an exchange when the strong AE is full, the change limit, an outright drop only when the capacity guard allows, the no-change list with reasons, hand-computed capacity and load on a two-week fixture.
- What broke, first: the first version only swapped one AE out and one in. On the committed data every move was blocked, because the stronger AE already covered three segments and the weaker AE would have been left with one. Added an exchange step (the strong AE hands one segment to the weak AE so both keep their counts) and an outright drop that needs the segment to keep its capacity.
- What broke, second: with a change limit of 1 the swap was blocked but the rule then fell back to an outright drop. That is correct behaviour but it hid the limit in the test. The test now passes a capacity guard that refuses the drop.
- Design change: capacity counts all open deals including expansion (DESIGN.md said new business only), because every open deal takes AE time.
- Learned: the evidence for moving an AE into a segment they do not cover is almost always indirect. Direct history in an uncovered cell is rarely 12 deals. Only rep-level evidence (inferred) is available, and it needs the higher bar. Capacity is read from the same year of data, so loads sit near 0.9 by construction. Only differences between segments carry information.

## 5. Piece f and h: expected impact, sensitivity, stability, and a null test
Added `segcov/impact.py`, `segcov/stability.py`, `segcov/nulltest.py`.
- Tests (11 new): impact point estimate on a hand-built one-segment fixture (3.0 expected wins now, 3.5 with an average-rate replacement, a difference of EUR 500 at a EUR 1,000 deal size), range ordering, narrower range with more evidence, fixed seed; stability call comparison and the held / new / vanished classification; the owner shuffle keeps outcomes and segment counts.
- What the stability run showed: on the first three quarters (275 closed deals) the rule proposed no slot changes. The exchange only appears with the full year, so it is flagged as not held. The sunset flag on three quarters covered Retail Mid-Market and Logistics Enterprise as well as Healthcare Mid-Market. Only Healthcare Mid-Market held.
- Unplanned addition, the null test (not in DESIGN.md): shuffle deal owners within each segment, which removes any rep effect, and count how many cells the rule would still flag. At the first bar (80 percent) the shuffle flagged 2.1 cells below and 1.2 above on average across 100 runs, against 3 and 2 observed, and found at least one flagged cell in 95 percent of runs. That is too close to noise.
- Design change made because of the null test, before opening the answer key: the evidence bar went from 80 to 90 percent, and the bar for an AE with no history in the segment from 90 to 95 percent. At 90 percent the shuffle flags 0.7 cells below and 0.15 above on average (200 runs) against 2 and 1 observed, and finds at least one in 57 percent of runs. Sensitivity grid is now 80, 90 and 95 percent. The exchange proposed is the same at 80 and 90 percent.

## 6. Piece i: reports, charts, run command
Added `segcov/pipeline.py`, `segcov/charts.py`, `segcov/report.py`, `run.py`, tests for pinned headline numbers.
- Tests (9 new, two of them in the assign tests): headline numbers pinned on the committed data, the proposed map obeys every constraint, no thin cell sits in any move, the stability flag, the memo starts with the recommendation and has no em dash, charts are written, every chart link resolves.
- What broke: heatmap x-axis labels overlapped (wrapped them); on the scorecard chart the company label collided with the title and the value labels sat on the dashed line (moved the label, added a white background); negative euro amounts printed as "EUR-30k" (now a minus sign before the euro sign); the memo had "Four slots change" hard-coded (now computed); the memo said 19 cells were left alone when 18 were, because the cell handed over in the exchange was still listed as "no change" (fixed, with a test); a supported drop with no valid move gave a vague reason (now names the blocker: constraint, change limit or capacity).
- Learned: the memo is more honest when it quotes the null test next to the cells that cleared the bar. The one proposed exchange has a range that includes zero, so the memo calls it a trial.

## 7. Validation against the answer key
Opened `data/PLANTED_PATTERNS.md` for the first time after commit `Add impact, stability, null test, reports, charts and run command`. Added `validate.py` and generated `VALIDATION.md`.
- Result: of 16 planted rep-by-segment pairs (10 strong, 6 weak), 3 recovered, 13 not enough evidence, 0 wrong at the 90 percent bar; 4 recovered, 12 not enough, 0 wrong at the original 80 percent bar. All 3 cells the model flagged are planted effects in the flagged direction. The weak segment (Healthcare Mid-Market) was recovered.
- What the key showed that the build did not: (1) the rep-level "inferred" tier assumes skill transfers between segments, and in the key skill belongs to the pair. The proposed exchange puts a rep with no planted effect into a segment, replacing a planted weak rep. It helps, but not for the reason the memo gives. (2) the segment test compared raw win rates and called Logistics Enterprise weak partly because of its cold-outbound mix.
- Not changed: the inferred tier stays, labelled, and is listed as a decision for Artem. No threshold was changed after reading the key.

## 8. Post-validation fix (prompted by the answer key)
This change was made after reading the key, so it is logged separately.
- The segment scorecard now compares each segment with the win rate its own source mix predicts (company rate times the source factors of the segment's deals), not the raw company rate. Probability of being below: Logistics Enterprise 95 percent to 80 percent; Healthcare Mid-Market 97 percent, unchanged. No segment status changed. The memo and tables show the predicted rate.
- Tests: a two-segment fixture where an all-outbound segment wins exactly what its mix predicts (hand-computed 10 percent) is no longer a candidate.
- Learned: a single comparison against the company rate hid a mix effect that the cell-level model already handled. The same adjustment belonged at segment level from the start.

## 9. Write-up
Added `README.md`. Checked every number in it against the final run (401 closed deals, 18 slots left alone, 75 tests, 3 recovered / 13 not enough evidence / 0 wrong, 9 of 12 sensitivity settings). Two sentences were corrected on that check: the exchange disappears in 3 settings, not only at the strictest, and the chart caption now says four slot changes between two AEs.

## 10. Review fix 1: the default output is "no rep moves this cycle"
Prompted by an independent review. Added `segcov/decision.py`; changed `assign.py`, `cells.py`, `impact.py`, `report.py`, `pipeline.py`.
- Before: one exchange (4 slot changes between two AEs). It rested on a rep-level record: 16 wins against 10.2 expected, shown as "98 percent better than average", an unshrunk one-sided figure in a model whose point is shrinkage. 9 of the 16 wins were in one cell (Retail Mid-Market). Without that cell the record is 7 wins against 6.5 expected, which is average.
- After: 0 dropped, 0 added, 20 slots unchanged for reps. The inferred tier and the exchange step were removed. The rep-level record stays in the tables as context, with the permanent check from the review: it counts only if it holds without the rep's best cell. Exact chance that an average rep with her deals wins 16 or more: 3 percent; wins 7 or more without Retail Mid-Market: 49 percent. No rep-level record holds without its best cell.
- New default: no rep moves; the segment-level action; a watch list (3 flagged cells, each with the same person's other cells and the closed deals still needed, 12 more, about 3 quarters); an optional line for managers (2 removal-side findings; no relocation satisfies the constraints on its own: Krol would be left with one segment, Lambert's drop would overload Retail Mid-Market).
- Slot arithmetic now reads "N dropped, N added, N unchanged" (segment action: 1 dropped, 1 added, 19 unchanged, where the added slot is the AE who leaves Healthcare Mid-Market taking another segment, chosen by managers).
- The memo says in one sentence that the earlier exchange came from the rule structure and its constraints.
- Tests: 75 to 80 (removed the exchange and inferred tests; added the best-cell check, the exact tail, watch list, slot arithmetic, deals needed, thin cells never on the watch list).
- Numbers in this entry come from the run after the fix. The normal approximation is still in use at this point; entry 11 replaces it.

## 11. Review fix 2: the statistics
Prompted by the same review. Changed `stats.py`, `mix.py`, `cells.py`, `nulltest.py`; added `checks.py`, `shrinkage.py`; config gains `leave_one_out`, `null_test`, `maturity`, `shrinkage_scan`.
- Exact Beta probabilities replace the normal approximation (incomplete beta by continued fraction, pure Python). Checked against hand values (Beta(2,3) at 0.4 is 0.5248; Beta(1,b) closed form) and against numerical integration. The approximation was not just rough: for a skewed posterior near zero (Beta(2.5, 30) above 0.2) it said 0.4 percent against an exact 1.75 percent.
- Leave-one-out comparator: each rep is compared with the segment's other reps. Before: 3 flagged cells (Sofie Dahl in Retail Mid-Market above, 97 percent; Mateusz Krol in Field Services Mid-Market below, 97 percent; Hugo Lambert in Retail Mid-Market below, 95 percent). After: 4 flagged cells: Dahl above 100 percent, Lucia Ferrer in Field Services Mid-Market above 97 percent (new), Krol below 96 percent, Lambert below 95 percent.
- Which flags survive: without the single colleague who helps the flag most, Dahl holds (100 to 100 percent), Ferrer holds (97 to 91), Krol holds (96 to 94), Lambert does not (95 to 86, without Sofie Dahl). So the review's "one strong colleague lifts the average" finding is reproduced for Lambert and not for the others. On the mature cohort (deals created by 2026-03-31, 253 of 295 closed), Dahl and Ferrer hold; Krol and Lambert are not flagged.
- Null test rerun with the new method (400 shuffles, was 200): 1.30 cells below and 1.14 above on average (was 0.7 and 0.15 under the old method), at least one watch-list entry in 92 percent of shuffles (was 57 percent), observed 2 below and 2 above. Move level, new: any removal-side flag in 79 percent of shuffles, any slot change from the full rule in 13 percent (observed: none). Checked separately: the exact Beta alone, with the whole segment as comparator, gives 0.58 below, 0.21 above and 53 percent (300 shuffles), close to the old method. The increase comes from the leave-one-out comparator: a rep is no longer compared with a rate that includes the rep's own deals, so the comparison is noisier and chance produces more flags. That is the price of not judging a rep against themselves. The bar was not changed. Because the default is no rep move, the watch list is read as a list of leads, and the memo says so.
- Segment test: Healthcare Mid-Market probability of being below its source-mix prediction is 95 percent (was 97 percent, normal); still above the 80 percent sunset bar. Logistics Enterprise 81 percent (was 80).
- Likelihood scan over k: with the other reps as comparator the best k on the grid is 10 and the data cannot rule out 5 to 20; with the whole segment as comparator the curve is flat from 10 to 1,000. k = 15 sits inside both. One year of data cannot size true rep-by-segment differences.
- Open deals: 196 new-business deals are open and excluded, stated once in the memo. Mature-cohort check added.
- Validation scorecard at the stated bar: 4 recovered, 12 not enough evidence, 0 wrong (was 3, 13, 0). Ferrer in Field Services Mid-Market, planted strong, is now recovered.
- Wording: probabilities are described as evidence ("given a starting assumption worth 15 average deals, about X percent likely to be above or below the segment's other reps by any margin"), in whole percent.
- Removed: the Wilson interval, the normal helpers. Tests: 80 to 96 (hand-checked Beta values, numerical integration, leave-one-out, null test counting, move-level rate, colleague check, mature cohort, k scan).
