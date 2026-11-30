# Change log

One entry per piece or fix, in order.

## 1. Design page
Wrote `DESIGN.md` before any code and committed it. No tests. Decisions that later changed are logged below.

## 2. Pieces a, b, c: loader, rep-by-segment table, mix adjustment
Added `config.yaml`, `segcov/load.py`, `segcov/stats.py`, `segcov/mix.py`, `segcov/cycle.py`, `segcov/cells.py`.
- Scope on the committed data: 597 in-window new-business deals, 401 of them closed, 60 won (company win rate 15.0 percent). 27 rep-by-segment cells have at least one closed deal or are covered today.
- Tests: hand-computed shrunk rate (3 of 10, segment 20 percent, k 15 gives 24 percent), Wilson interval, mix adjustment (an inbound-heavy rep with 4 of 10 and an outbound-heavy rep with 1 of 10 both adjust to the segment average of 2.5 wins), cycle ratio on a three-deal fixture.
- What broke: the first size-band cut used `int(q * n)` and `0.3333 * 6` gave index 1, not 2, so the hand-computed test failed. Switched to `round`.
- Learned: win rates are low (15 percent) and cells are tiny. The median cell has 14 closed deals and 2 wins. Only a handful of cells clear 25 deals. Healthcare Mid-Market has 28 closed deals and 1 win, so every rep there is judged against a segment average near 4 percent.
