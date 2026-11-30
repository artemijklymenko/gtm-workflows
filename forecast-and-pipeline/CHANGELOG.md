# Change log

One entry per piece or fix, in the order the work was done.

## 1. Design page
Wrote `DESIGN.md` before any code. Definitions and thresholds fixed in `config.yaml` at the same time.

## 2. Piece a: loader and quarter helpers
- Added `config.yaml`, `forecastlib/{config,quarters,loader,outcomes}.py`.
- Tests: 8 passed. Hand-computed weeks-to-quarter-end (for example Monday 2026-11-30 gives 5, Monday 2026-01-05 gives 13), quarter boundaries, a deal closing at exactly 00:00 on a Monday staying open in that snapshot, and the loader on tiny CSVs.
- Checked the committed data before building on it: final history amount equals `deals.csv` amount for all 958 deals; the stage in all 14,874 snapshot rows matches the stage history at that moment; no deal disappears and reappears between snapshots; all 51 gaps between snapshots are exactly 7 days.
- Learned: the history runs to 2026-11-30T21:48, so `deals.csv` is the state at the END of 2026-11-30. The last weekly snapshot is 2026-11-23. The review pack therefore builds a 2026-11-30 snapshot from `deals.csv` and treats its cutoff as the end of that day. Every other snapshot is taken at 00:00 of its Monday.
