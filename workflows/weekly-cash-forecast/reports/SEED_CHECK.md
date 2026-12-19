# Seed check: does the result survive another draw of the data?

The ledger is generated, so every number in BACKTEST.md and EARLY_WARNING.md rests on one random draw of payer behaviour. This page rebuilds the ledger with 4 other seeds, keeps every rule and threshold as it is, and repeats the backtest and the early-warning check. The data is synthetic.

| Seed | Draw | A, 4 wk error | B, 4 wk error | C, 4 wk error | Winner at 1, 4, 8, 13 wk | Margin at 4 wk | Deteriorating payers flagged | Churn or downgrade flagged 30+ days ahead | False alarms |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|
| 20261211 | build seed | 29% | 25% | 25% | C, C, A, A | 0.3 points | 4 of 6 | 2 of 15 | 6 of 10 flagged |
| 11 | other draw | 25% | 33% | 33% | C, A, A, A | 7.6 points | 10 of 11 | 6 of 15 | 12 of 22 flagged |
| 22 | other draw | 65% | 47% | 48% | B, B, B, A | 0.5 points | 5 of 8 | 6 of 15 | 7 of 13 flagged |
| 33 | other draw | 27% | 16% | 17% | B, B, B, A | 0.2 points | 4 of 5 | 3 of 15 | 8 of 12 flagged |
| 44 | other draw | 36% | 23% | 24% | B, B, A, A | 1.0 points | 6 of 8 | 5 of 15 | 8 of 15 flagged |

## Reading it

- The 4-week winner is A in 1 of 5 draws, B in 3 and C in 1. No method wins everywhere, so the winner in the report is a feature of one draw.
- Own lateness (B) beats the due date (A) at 4 weeks in 4 of 5 draws.
- Customers that churned or downgraded and were flagged at least 30 days ahead range from 2 to 6 of 15 across draws.
- Planted deteriorating payers flagged range from 4 to 10 across draws, and the number planted changes with the draw.
