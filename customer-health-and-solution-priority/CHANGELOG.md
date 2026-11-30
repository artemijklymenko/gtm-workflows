# Change log

One entry per piece or fix, in order.

## 1. Design page
Wrote DESIGN.md before any code. First draft had bands at 65 / 45.

## 2. Loader and health components (pieces a and b)
Added the loader, config.yaml, and `health.py` with the six components, the weighted score, bands, confidence, reasons and the silent decline flag.
- Tests: 30 unit tests on hand-made fixtures, including missing survey (score lies between survey=0 and survey=100), the quiet decline case (green band but flagged), and a no-lookahead test (rows after the scored month do not change the result).
- Learned: with the first-draft cut points (65 / 45) only 8% of customer-months were red and 15% amber. DESIGN.md said about one in six. Cut points were moved to 70 / 55 (13.5% red, 14.7% amber) by looking at the spread of scores only. Churn outcomes were not used. DESIGN.md was updated to match.
- Learned: the monthly usage trend value is very noisy (range -45% to +125%), so each value is capped at +/-15% before averaging.
