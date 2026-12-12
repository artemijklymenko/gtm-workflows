# Consistency checks

Run by `python workflows/annual-sales-plan/run.py` and by the test suite.

| Check | Result | Detail |
|---|---|---|
| Quotas sum to the stated figure to the euro | pass | sum of quotas EUR 6329506, stated EUR 6329506 (target 5754096 x 1.10) |
| Every quota is a whole number of euros | pass | 10 rows |
| Segment targets sum to the target | pass | EUR 5754096 against EUR 5754096 |
| Every account has exactly one owner after the rebalance | pass | 600 accounts, 600 owned after |
| Every owner covers the account's segment | pass | 0 violations |
| No move breaks a constraint | pass | 54 moves checked, 0 violations |
| Capacity by month sums to the annual figure | pass | annual EUR 4960335, largest difference EUR 0.0000 |
| Monthly target sums to the annual target | pass | EUR 5754096 |
| Manager quotas equal the sum of their team, and the VP row equals the total | pass | 2 manager rows |
| Every quota outside the band against last year carries a note | pass | 0 without a note |
| Every move has a reason | pass | 54 moves |
| The rebalance brings slots closer to their fair share | pass | squared distance EUR2 1.34e+12 before, 6.84e+11 after |
| The plan regenerates identically | pass | two full runs, 18 files compared |
