# Segment coverage: decision memo

For the VP Sales and the CEO. Nethbrook (fictional, synthetic data), 12 months to 2026-11-30, new-business deals only. This is a planning model run on invented data. It shows how the call would be made, not a real result.

## Recommendation

1. **No rep moves this cycle.** 4 rep-by-segment cells stand out from their colleagues. They are leads, listed below with each person's other results beside them.
2. **Healthcare Mid-Market: go from 3 AEs to 2, do not close it.** Win rate 3.6%, against 14.7% expected from its deal mix.
3. **Judge the watch list on new deals only,** after the next quarter closes. Each cell needs about 12 more closed deals first.
4. **Optional, for managers:** the weakest-looking cells are Mateusz Krol in Field Services Mid-Market and Hugo Lambert in Retail Mid-Market. Replacement candidates with direct history are listed below. The model does not choose one.
5. **No hiring call.** The data cannot support one (see Hiring below).

An earlier version of this model proposed an exchange between two AEs. That exchange came from the rule structure and its constraints, not from the data, and it is withdrawn.

## Watch list

| Cell | Won of closed | Shrunk rate against the segment's other reps | Direction | Probability | Without the colleague who helps the flag most | Same person, other cells | More closed deals before it can be judged |
|---|---|---|---|---|---|---|---|
| Sofie Dahl in Retail Mid-Market | 9 of 23 | 24% against 4% (other reps) | above | 100% | still flagged (100% to 100%) without Hugo Lambert | 6 of 30 in Field Services SMB; 1 of 10 in Logistics Enterprise; 0 of 6 in Healthcare Mid-Market | 12 (about 3 quarters) |
| Lucia Ferrer in Field Services Mid-Market | 5 of 18 | 20% against 8% (other reps) | above | 97% | still flagged (97% to 91%) without Mateusz Krol | 2 of 13 in Retail Mid-Market; 1 of 7 in Logistics Enterprise | 12 (about 3 quarters) |
| Mateusz Krol in Field Services Mid-Market | 0 of 19 | 7% against 17% (other reps) | below | 96% | still flagged (96% to 94%) without Lucia Ferrer | 8 of 28 in Field Services SMB; 0 of 5 in Logistics Mid-Market | 12 (about 3 quarters) |
| Hugo Lambert in Retail Mid-Market | 0 of 15 | 10% against 20% (other reps) | below | 95% | not flagged (95% to 86%) without Sofie Dahl | 7 of 28 in Logistics Mid-Market; 0 of 7 in Healthcare Mid-Market | 12 (about 3 quarters) |

Probability: given a starting assumption worth 15 average deals, the chance that the person's true rate is above or below the rate of the segment's other reps by any margin. It describes the evidence, not the person.

## Optional line for managers

- Mateusz Krol in Field Services Mid-Market: 0 of 19, 96% likely to be below the segment's other reps. Effect of a replacement is in the next section. Replacement candidates with direct history: Jonas Weiler (2 of 9). No relocation satisfies the constraints on its own: break a constraint.
- Hugo Lambert in Retail Mid-Market: 0 of 15, 95% likely to be below the segment's other reps. Effect of a replacement is in the next section. Replacement candidates with direct history: Alina Rusu (0 of 9). No relocation satisfies the constraints on its own: overload the segment.

## Expected effect of the optional line

- Mateusz Krol in Field Services Mid-Market replaced by an AE at the other reps' rate: point value EUR 76,645 a year, median EUR 68,727, 80% range -EUR 23,288 to EUR 191,062 (includes zero).
- Hugo Lambert in Retail Mid-Market replaced by an AE at the other reps' rate: point value EUR 30,363 a year, median EUR 28,178, 80% range -EUR 10,782 to EUR 76,777 (includes zero).

The point value (EUR 76,645) uses each cell's average rate; the median of 2,000 simulated draws (EUR 68,727) is lower because the rate estimates are skewed, so the middle draw sits away from the average.

Not included: ramp time and hand-over cost for a new AE, differences in deal size between AEs (average won deal size per segment is used), the effect on the AE's other segments, and relationships. Flow is the closed deals of the last twelve months only; open deals will also close, so flow and the effect are understated.

![Coverage](charts/coverage_current_vs_proposed.png)

## Healthcare Mid-Market

- **Where the shortfall is.** Inbound won 0 of 14 where about 3 were expected at the company inbound rate. SDR outbound won 1 of 13, against a company outbound rate of 5.0%. Outbound does not explain the segment's weakness, so the data do not support pausing it.
- **Bad segment or starved segment.** Deals created are 8.7% of the total against 15% of slots, which points to starvation. Losses tell a different part: 'No decision' is 41% of its 27 lost deals against 30% for the company, and 'Competitor' is 7% against 22%. Few losses go to competitors and more end in no decision, which fits buyers without a live need more than a product or price problem. With this few losses, treat that as a lead.
- **What the cut costs.** The segment booked EUR 13,056 from 1 won deal. The won deal was won by an AE who does not cover the segment. Bookings won by the AEs who cover it: EUR 0 from 0 won deals. So the 'bookings forgone' figure is not a real cost of cutting coverage. Open pipeline: 24 deals, EUR 586,000 at creation amount, worth about EUR 21,000 to EUR 86,000 at win rates between 3.6% and 14.7%. Open deals finish with their current owners.
- **Where the freed capacity could go.** Logistics Mid-Market (+0.13 AE short), Logistics Enterprise (+0.11 AE short): the segments with the largest gap between open deals and capacity. The gaps are small, and where the AE goes is a manager decision.

## Evidence

401 deals closed in the window, 60 won (15.0%). Across 27 rep-by-segment cells the median cell has 13 closed deals. 4 cells are strong (25 or more deals), 12 moderate, 11 thin. Every rate is pulled toward its segment's rate in proportion to how few deals it rests on.

A cell is flagged with at least 12 closed deals and 90% probability of being better or worse than the segment's other reps (exact Beta calculation). 4 cells clear the bar.

**How much to trust the flags.** With owners shuffled at random within each segment, the same method flags 1.3 cells below and 1.1 above on average (observed: 2 and 2), and at least one cell in 92% of shuffles. The full rule proposes a slot change in 13% of shuffles (observed: no). A flag is a lead for a closer look. 3 of 4 flags still hold without the colleague who helps them most, and 2 of 4 hold on the mature cohort.

**What the data cannot say.** The shrinkage strength (k = 15) is not pinned down: the data fit k from 5 to 20 equally well, so the size of true rep-by-segment differences cannot be estimated from one year (`SHRINKAGE_NOTE.md`). 196 new-business deals are still open and excluded from every rate, so the closed sample leans toward faster deals (mature cohort: deals created by 2026-03-31, 253 of 295 closed).

**Segments on watch rest on few deals.** Logistics Enterprise: EUR 666,676 of bookings from 3 won deals (229% of the company figure per slot), 6.8% win rate (3 of 44), so one deal moves it.

A rep-level record is not evidence unless it holds without the rep's best cell. Sofie Dahl: 16 wins against 10.2 expected overall, 7 against 6.5 without Retail Mid-Market (9 of 23 wins there).

![Scorecard](charts/segment_scorecard.png)

## Hiring: what this model cannot say

The capacity table is descriptive. Capacity is calibrated on each AE's own open-deal load in the same year, so loads sit near 1 by construction, and a small deal counts the same as a large one. A hiring call would need: a bookings plan and quotas to size capacity against, forward pipeline coverage rather than last year's open deals, workload weighted by deal size and stage, ramp time and attrition for the people already in seat, and cost per hire. None of these is in the data used here.

## Risks

- **Small samples.** The largest cell has 32 closed deals and the median cell 13.
- **Deal mix and best accounts.** Wins are adjusted for source mix. Account quality is not adjusted.
- **Pipeline generated** is pipeline in the cell, not pipeline the AE created; the data has no AE-sourced flag.

## What to re-check and when

- After the next quarter closes (end of February 2027): re-run with the new deals and read the watch list on the new deals only.
- Cells with fewer than 12 closed deals become eligible once they reach 12.
- Healthcare Mid-Market: check wins, deals created and open pipeline after one more quarter.

## What changes in the CRM

- Healthcare Mid-Market: one AE leaves the segment; managers pick which. Open deals stay with their current owner until they close.
- Update the segment coverage field and the lead-routing rule for the affected segment.
- Review with both sales managers before anything is changed.

## Open decisions

1. Which AE leaves Healthcare Mid-Market, and where the freed capacity goes.
2. Whether to act on the optional line at all.
3. The evidence bar, the shrinkage strength and the leave-one-out comparator.
4. Whether a rep-level record should ever count as evidence (it is not used now).
5. Whether the weak-segment action is a cut to two AEs or waiting one more quarter.
6. Which constraints to relax, if any, and what would settle each watch cell (about 12 more closed deals).

Detail: `PERFORMANCE_TABLES.md`. Method: `DESIGN.md`. Shrinkage note: `SHRINKAGE_NOTE.md`.
