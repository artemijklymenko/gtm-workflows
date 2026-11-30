# Where the weighted figure failed: Q3 2026, as of Monday 2026-08-10 (8 weeks to quarter end)

A short example from synthetic Nethbrook data, picked after looking at all thirteen Mondays of the quarter as the one with the largest shortfall of the challenge figure (selection after the fact, on purpose: the point is to show the failure). The figures before the final section are what the pack showed on 2026-08-10.

## The number that day

- Call (raw rep Commit): EUR 718,675.
- Challenge figure (team weights on Commit + Best Case + Pipeline): EUR 671,959, of which EUR 319,432 was already won.
- The weighted figure has run about 23% low at this horizon, in 2 of 2 finished quarters. Deals dated after the quarter that closed inside it anyway (pull-ins) were 62% of that average gap (13.9 of 22.6 points of final bookings, mean of 2026-Q1 and 2026-Q2 at this horizon; this is the average of earlier quarters, not the error on any one Monday).
- On this Monday itself the calculation is different: pull-ins EUR 577,054 / total error EUR 647,784 = 89%. The share in the line above is an average over earlier finished quarters at this horizon; this one is a single Monday, so the two measure different things.

## What happened

Q3 2026 finally booked **EUR 1,319,743**. The challenge figure was EUR 647,784 (49%) too low; raw Commit was EUR 601,068 (46%) too low.

Where the money that came after that Monday came from:

| Source on 2026-08-10 | Euros won later in the quarter | Share of final bookings |
|---|---|---|
| Already won | EUR 319,432 | 24% |
| (a) Open and due this quarter | EUR 423,257 | 32% |
| (b) Open but dated after the quarter (pull-ins) | EUR 577,054 | 44% |
| (c) Not yet created | EUR 0 | 0% |

Where the challenge figure's error came from:

| Part | Euros |
|---|---|
| Weighting of counted deals | EUR -70,730 |
| Categories not counted | EUR 0 |
| Pull-ins | EUR -577,054 |
| Created and closed in the quarter | EUR 0 |
| Total error | EUR -647,784 |

The weighted figure only counts deals dated inside the quarter, so the EUR 577,054 that closed from deals dated later was never in it. Pull-ins are lumpy, which is why this is shown as a disclosed bias on every pack and not corrected:

| Deal | Owner | Amount | Date it carried on the Monday | Closed |
|---|---|---|---|---|
| D00034 | R07 | EUR 332,880 | 2026-10-21 | 2026-08-11 |
| D00645 | R07 | EUR 165,888 | 2026-11-24 | 2026-09-23 |
| D00523 | R07 | EUR 43,277 | 2026-12-01 | 2026-09-10 |
| D00618 | R07 | EUR 26,604 | 2026-12-02 | 2026-09-24 |
| D00767 | R07 | EUR 4,560 | 2026-10-14 | 2026-09-19 |
| D00699 | R07 | EUR 2,117 | 2026-11-03 | 2026-09-19 |

Top 6 of 7 deals are listed above. 7 deals made up the EUR 577,054; the largest two carry 86% of it. See `BACKTEST.md` for the same split on every Monday and for the team-level pull-in term, and `REP_RECORDS.md` for who the pulled-in deals belong to.
