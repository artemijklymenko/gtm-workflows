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
