# Change log

One entry per piece or fix, in order.

## 1. Design page
DESIGN.md written and committed before any code. No tests (no code).

## 2. Piece a: config and loader
Added config.yaml, `acctscore/config.py`, `acctscore/data.py`. Training history = closed (won or lost) new-business deals (inbound, outbound_sdr, partner) from the `in_window` cohort. Expansions are excluded because they are not new accounts. `pre_window` is excluded because deals lost before the window are not in the data, so its win rate would be too high. Result: 401 deals, 49 won. Tests: 1 passed. Learned: the history is small (about 12 percent win rate), so most attribute values will have few wins.

## 3. Piece b: rubric derivation
Added `features.py` (labels per account) and `rubric.py` (wins versus wins expected from the segment base rate, shrinkage, small-sample guard, noise floor, tier cut-offs). Tests: 7 hand-computed tests passed, including one where the label equals the segment and must score 0.

## 4. Piece c: time-split evaluation
Added `evaluate.py`: derive on deals closed before 2026-07-01, test on later ones, compare with segment-only and no scoring. Tests: time-split test (flip every post-cut-off outcome, rubric unchanged) passed.
What broke: the first run of the time-split test crashed in the bootstrap (empty list when a tiny fixture had no tier A or C). Fixed: the bootstrap now returns None when a tier is empty.
First real result (not tuned afterwards): the rubric shows no lift on later deals. See reports/RUBRIC_REPORT.md.

## 5. Piece d: scorer
Added `scorer.py` and `derive_rubric.py`. The shipped `rubric/rubric.yaml` is derived from the same pre-cut-off deals that were evaluated, so the tested rubric is the one that runs. Tests: 5 passed.
