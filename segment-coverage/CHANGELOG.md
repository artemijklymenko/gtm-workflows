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
- Tests (21 new): each constraint on hand-made maps, thin cells never appear as drop or add candidates, a swap on direct evidence, an exchange when the strong AE is full, the change limit, an outright drop only when the capacity guard allows, the no-change list with reasons, hand-computed capacity and load on a two-week fixture.
- What broke, first: the first version only swapped one AE out and one in. On the committed data every move was blocked, because the stronger AE already covered three segments and the weaker AE would have been left with one. Added an exchange step (the strong AE hands one segment to the weak AE so both keep their counts) and an outright drop that needs the segment to keep its capacity.
- What broke, second: with a change limit of 1 the swap was blocked but the rule then fell back to an outright drop. That is correct behaviour but it hid the limit in the test. The test now passes a capacity guard that refuses the drop.
- Design change: capacity counts all open deals including expansion (DESIGN.md said new business only), because every open deal takes AE time.
- Learned: the evidence for moving an AE into a segment they do not cover is almost always indirect. Direct history in an uncovered cell is rarely 12 deals. Only rep-level evidence (inferred) is available, and it needs the higher bar. Capacity is read from the same year of data, so loads sit near 0.9 by construction. Only differences between segments carry information.
