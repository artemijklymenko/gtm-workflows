# Segment coverage: decision memo

For the VP Sales and the CEO. Nethbrook (fictional, synthetic data), 12 months to 2026-11-30, new-business deals only. This is a planning model run on invented data. It shows how the call would be made, not a real result.

## Recommendation

1. **One exchange, run as a trial.** Take Mateusz Krol off Field Services Mid-Market (0 wins in 19 closed deals; shrunk rate 5.7% against a segment rate of 12.8%; 97% probability of being below the segment). Put Sofie Dahl in. Sofie Dahl has no history in that segment, so the case rests on overall results (16 wins against 10.2 expected, 98% probability of being better than average). Sofie Dahl already covers three segments, so Mateusz Krol takes over Healthcare Mid-Market and both keep their segment counts. 4 of 20 coverage slots change.
2. **Cut Healthcare Mid-Market back, do not close it yet.** 1 win in 28 closed deals (3.6% against 14.7% that its source mix predicts and 15.0% for the company, 97% probability of being below the predicted rate), and 4% of company bookings per slot. Reduce from 3 AEs to 2 (forgoes about EUR 4,000 of observed bookings) and pause SDR outbound. A full sunset would forgo about EUR 13,000 and wind down about EUR 586,000 of open pipeline. Re-check after one more quarter.
3. **Keep everything else and re-check next quarter.** 18 covered rep-by-segment cells are left as they are, 3 of them because the evidence is thin. Protect Sofie Dahl in Retail Mid-Market (9 of 23): the one cell that clears the bar on the upside. Hugo Lambert in Retail Mid-Market clears the bar as below the segment (0 of 15), but no replacement clears the bar and dropping outright would overload the segment, so it is left as it is.
4. **No hire.** After the proposed map no segment is short by half an AE or more (largest gap +0.13 AE). Spare capacity sits in Healthcare Mid-Market.
5. **Expected effect, honestly framed:** about EUR 46,000 a year in new-business bookings (80% range -EUR 30,000 to EUR 162,000). The range includes zero. This is why the exchange is a trial.

![Coverage](charts/coverage_current_vs_proposed.png)

## Evidence

401 deals closed in the window, 60 won (15.0%). Across 27 rep-by-segment cells the median cell has 13 closed deals. 4 cells are strong (25 or more deals), 12 moderate, 11 thin. Every rate is pulled toward its segment's rate in proportion to how few deals it rests on, so a rep with 5 deals barely moves from the average.

A move needs at least 12 closed deals and 90% probability of being better or worse than the segment (95% when the AE has no history in the segment). 3 cells clear the bar: Sofie Dahl in Retail Mid-Market (above), Mateusz Krol in Field Services Mid-Market (below), Hugo Lambert in Retail Mid-Market (below).

**These are leads, not verdicts.** With owners shuffled at random, the same rule flags 0.7 cells 'below' and 0.1 'above' on average, and flags at least one cell in 57% of shuffles. Observed: 2 below, 1 above. The data lean toward real differences but do not prove them.

The Healthcare Mid-Market finding is different in kind: it rests on a whole segment (28 deals), not one rep, and it shows on win rate, bookings and share of deals created.

![Scorecard](charts/segment_scorecard.png)

Logistics Enterprise has a low win rate too (3 of 44, against 10.7% that its cold-outbound-heavy mix predicts) and books 229% of the company figure per slot, because deals are large. It stays on watch, not on the cut list. Field Services SMB and Retail Mid-Market book little per slot but win at or near the company rate; they are small-deal or pipeline questions, not coverage questions.

## Risks

- **Small samples.** The largest cell has 32 closed deals and the median cell 13. Calls are shrunk and labelled, and still noisy (null test above).
- **Replacement without history.** The exchange puts an AE into a segment they have not worked. Their overall record is the only evidence, and it assumes skill transfers between segments.
- **Stability.** On the first three quarters the rule proposed 0 slot changes. The exchange did not appear: the replacement's overall record did not clear the bar until the fourth quarter. The sunset flag on Logistics Enterprise on three quarters did not hold with the full year; Healthcare Mid-Market did.
- **Sensitivity.** The exchange appears in 9 of 12 tested settings of shrinkage and bar; in 3 of them nothing moves.
- **Deal mix and best accounts.** Wins are adjusted for source mix. Account quality is not adjusted: a rep handed better accounts looks better. `PERFORMANCE_TABLES.md` shows average deal size against the segment for each cell.
- **Pipeline generated** is pipeline in the cell, not pipeline the AE created; the data has no AE-sourced flag.
- **Cut short on purpose:** no optimisation solver, no machine learning, no account-level territory balancing.

## What to re-check and when

- After the next quarter closes (end of February 2027): re-run with the new deals. Trial passes if the incoming AE's results in the new segment are at or above its segment rate and the outgoing AE's old-segment cell does not recover to above average.
- Cells with fewer than 12 closed deals become eligible once they reach 12. Do not act on them before.
- Healthcare Mid-Market: check wins, deals created and open pipeline after one more quarter. Full sunset only if win rate stays under the company rate with the same probability and bookings per slot stay under 60 percent.
- Capacity: re-read weekly open deals per AE. A segment short by half an AE for two quarters is the trigger for a hire in that segment.

## What changes in the CRM

- Field Services Mid-Market: 26 accounts and 10 open deals owned by Mateusz Krol. Open deals stay with the current owner until they close. New accounts and new deals route to Sofie Dahl. Existing customers stay with their CSM.
- Update the segment coverage field on each AE record and the lead-routing rule for the affected segments.
- Quotas are not modelled here. Reset them by territory size after the managers agree the map.
- Review the map with both sales managers before anything is changed. Every slot change costs relationships and ramp time.

## Decisions needed

1. Run the exchange as a trial, or hold until the next quarter's data.
2. Cut Healthcare Mid-Market to two AEs and pause outbound, or wait one more quarter. Which AE leaves is a manager call; the data cannot separate them. The exchange hands this segment to one AE, so decide the two together.
3. Confirm the evidence bar (90 percent, 95 percent for an AE with no history) and the minimum of 12 deals.

Detail: `PERFORMANCE_TABLES.md`. Method: `DESIGN.md`.
