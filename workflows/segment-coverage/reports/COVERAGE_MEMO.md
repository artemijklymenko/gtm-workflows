# Segment coverage: decision memo

For the VP Sales and the CEO. Nethbrook (fictional, synthetic data), 12 months to 2026-11-30, new-business deals only. This is a planning model run on invented data. It shows how the call would be made, not a real result.

## Recommendation

1. **No rep moves this cycle.** 1 rep-by-segment cell is flagged. It is a lead, not a finding to act on.
2. **Healthcare Mid-Market: no change this cycle, keep it as a lead.** Win rate 3.6%, against 14.7% expected from its deal mix. 94% likely to be below that rate, which is under the segment bar of 95% set by the shuffle test, so the cut to two AEs is not supported yet.
3. **Check each quarter, judge only on enough new deals.** A light re-run each quarter is enough to see what moved. A judgment waits for new closed deals only: the Sofie Dahl in Retail Mid-Market cell needs about 12 new closed deals, about 3 quarters at its flow; Healthcare Mid-Market needs about 12 new closed deals in the segment, about 2 quarters.
4. **No removal-side flag,** so there is no optional line for managers.
5. **No hiring call.** The data cannot support one (see Hiring below).

One year of data points to one segment. One rep-by-segment cell is on a watch list and cannot be told apart from chance. Even the segment evidence stops just short of the bar. The rule that sets the bar was written after the answer key was read, so the bar was not fixed in advance of the key (see notes/VALIDATION.md in the build folder).

**JUDGMENT CALL, not a model finding.** What the rule says: Healthcare Mid-Market is 94% likely to be below its predicted rate, under the 95% bar, so the model does not recommend cutting it from 3 AEs to 2. What a VP could still decide: make that cut anyway. It is defensible because it is cheap and reversible, and an evidence bar should depend on what it costs to be wrong, while the two bars are each set by a false-flag rule (rep level 95%, segment level 95%) and neither rule weighs what a wrong call costs. Facts from the run: the 3 AEs who cover it won 0 of 25 closed deals; the segment's one win went to an AE who does not cover it; deals created are 8.7% of the total against 15% of slots; 24 open deals are worth about EUR 21,000 to EUR 86,000 weighted, and open deals finish with their owners. Moving a person or closing the segment is not cheap or reversible. A lower bar for a cheap, reversible step is a legitimate choice, but a person has to make it and write it down; it is not in the model. What would settle it: about 12 new closed deals in the segment, about 2 quarters at 7 closed a quarter. In the meantime watch inbound conversion (inbound won 0 of 14 where about 3 were expected) and loss reasons ('No decision' 41% of lost deals against 30% for the company). The model does not make this call.

An earlier version of this model proposed an exchange between two AEs. That exchange came from the rule structure and its constraints, not from the data, and it is withdrawn.

## Watch list

| Cell | Won of closed | Shrunk rate against the segment's other reps | Direction | Probability | Without the colleague who helps the flag most | Same person, other cells | More closed deals before it can be judged |
|---|---|---|---|---|---|---|---|
| Sofie Dahl in Retail Mid-Market | 9 of 23 | 25% against 4% (other reps) | above | >99% | still flagged (>99% to 98%) without Hugo Lambert | 6 of 30 in Field Services SMB; 1 of 10 in Logistics Enterprise; 0 of 6 in Healthcare Mid-Market | 12 (about 3 quarters) |

Shuffling owners at random flags 0.2 cells per run on average with this rule; the real data shows 1. A shuffle flags at least that many in 20% of runs, so the list is not distinguishable from chance and is shown only as things to watch.

Probability: the chance that the person's true win rate is above (or below) the other reps' true win rate, counting the uncertainty in both. The person's rate starts from an assumption worth 15 average deals. It describes the evidence, not the person.

## Optional line for managers

No cell is flagged on the removal side at the 95% bar, so there is no optional line and no replacement is suggested.

![Coverage](charts/coverage_current_vs_proposed.png)

## Healthcare Mid-Market

- **How sure.** 94% likely to be below the rate its source mix predicts, counting the uncertainty in that predicted rate as well (it would be 95% if the predicted rate were known exactly). The test needs 95%, the bar the shuffle test picks for segments (see Evidence). It does not clear the bar, so the finding does not hold at the calibrated bar and the segment stays a lead.
- **Where the shortfall is.** Inbound won 0 of 14 where about 3 were expected at the company inbound rate. SDR outbound won 1 of 13, against a company outbound rate of 5.0%. Outbound does not explain the segment's weakness, so the data do not support pausing it.
- **Bad segment or starved segment.** Deals created are 8.7% of the total against 15% of slots, which points to starvation. Losses tell a different part: 'No decision' is 41% of its 27 lost deals against 30% for the company, and 'Competitor' is 7% against 22%. Few losses go to competitors and more end in no decision, which fits buyers without a live need more than a product or price problem. With this few losses, treat that as a lead.
- **What a cut would cost.** The segment booked EUR 13,056 from 1 won deal. The won deal was won by an AE who does not cover the segment. Bookings won by the AEs who cover it: EUR 0 from 0 won deals. So the 'bookings forgone' figure is not a real cost of cutting coverage. Open pipeline: 24 deals, EUR 586,000 at creation amount, worth about EUR 21,000 to EUR 86,000 at win rates between 3.6% and 14.7%. Open deals finish with their current owners.
- **Slots if the cut were made.** 1 dropped, 0 added, 19 unchanged. The 3 AEs who cover it cover 3, 3, 3 segments today and the minimum is 2, so whoever leaves keeps at least 2 and no slot is added.

## Evidence

401 deals closed in the window, 60 won (15.0%). Across 27 rep-by-segment cells the median cell has 13 closed deals. 4 cells are strong (25 or more deals), 12 moderate, 11 thin. Every rate is pulled toward its segment's rate in proportion to how few deals it rests on.

A cell is flagged with at least 12 closed deals and 95% probability of being better or worse than the segment's other reps (exact Beta calculation). 1 cell clears the bar. The bar is not a judgement call: it is the lowest of 80%, 90%, 95% and 97.5% at which shuffled owners flag at most 0.5 cells per run (`PERFORMANCE_TABLES.md`, section 8b).

The segment test (win rate against the rate the segment's source mix predicts) is calibrated the same way, with a stricter target because there are six segments and one test each: at most 0.25 chance flags per run. Outcomes are shuffled among closed deals of the same source, across segments, so each deal keeps its segment and source, every segment's expected rate stays its mix-predicted rate, and any segment effect is removed. Chance flags per run at 80%, 90%, 95%, 97.5%: 0.94, 0.32, 0.08, 0.02. The rule picks 95%. The two segments closest to the bar are Healthcare Mid-Market (94% likely below its predicted rate) and Logistics Enterprise (80% likely below its predicted rate).

**How much to trust the flags.** With owners shuffled at random within each segment, the same method flags 0.07 cells below and 0.15 above per run (observed: 0 and 1), and at least one cell in 20% of the shuffles. The full rule proposes a slot change in none of the 400 shuffles (observed: no). The flag still holds without the colleague who helps it most, and it still holds on the mature cohort.

**What the data cannot say.** The shrinkage strength (k = 15) is not pinned down: the data fit k from 5 to 20 equally well, so the size of true rep-by-segment differences cannot be estimated from one year (`SHRINKAGE_NOTE.md`). 196 new-business deals are still open and excluded from every rate, so the closed sample leans toward faster deals (mature cohort: deals created by 2026-03-31, 253 of 295 closed).

**Segments that rest on few deals.** Logistics Enterprise: EUR 666,676 of bookings from 3 won deals (229% of the company figure per slot), 6.8% win rate (3 of 44), so one deal moves it.

A rep-level record is not evidence unless it holds without the rep's best cell. Sofie Dahl: 16 wins against 10.2 expected overall, 7 against 6.5 without Retail Mid-Market (9 of 23 wins there).

![Scorecard](charts/segment_scorecard.png)

## Hiring: what this model cannot say

The capacity table is descriptive. Capacity is calibrated on each AE's own open-deal load in the same year, so loads sit near 1 by construction, and a small deal counts the same as a large one. A hiring call would need: a bookings plan and quotas to size capacity against, forward pipeline coverage rather than last year's open deals, workload weighted by deal size and stage, ramp time and attrition for the people already in seat, and cost per hire. None of these is in the data used here.

## Risks

- **Small samples.** The largest cell has 32 closed deals and the median cell 13.
- **Deal mix and best accounts.** Wins are adjusted for source mix. Account quality is not adjusted.
- **Pipeline generated** is pipeline in the cell, not pipeline the AE created; the data has no AE-sourced flag.

## What to re-check and when

- Each quarter (next: end of February 2027): a light re-run with the new deals, to see what moved. No call is made on a quarter's data alone.
- Sofie Dahl in Retail Mid-Market: judge on new deals only, once about 12 new closed deals exist (about 3 quarters at its flow).
- Healthcare Mid-Market: judge once about 12 new closed deals exist in the segment (about 2 quarters at 7 closed a quarter). Each quarter, read wins, deals created and open pipeline.
- Cells with fewer than 12 closed deals become eligible once they reach 12.

## What changes in the CRM

- Nothing this cycle. No owner field and no routing rule changes until a finding clears its bar.

## Open decisions

1. Judgment call, made by a person and not by the model: whether to cut Healthcare Mid-Market to 2 AEs now, although it is under the segment bar, or wait for the new deals (see the recommendation).
2. The segment false-flag target (0.25 per run) is stricter than the rep target (0.5), although the segment step is the cheaper one to reverse. The segment result depends on it: at a target of 0.5 the rule picks a 90% bar (0.32 chance flags per run) and Healthcare Mid-Market, at 94%, would clear it. The 90% lead level is not calibrated. "Cheap and reversible" is a judgment; nothing in the data prices the reversal.
3. The evidence bars (rep level and segment level, both set by a false-flag rule), the shrinkage strength and the leave-one-out comparator.
4. Whether a rep-level record should ever count as evidence (it is not used now).
5. Which constraints to relax, if any, and what would settle each watch cell (about 12 more closed deals).

Detail: `PERFORMANCE_TABLES.md`. Method: `DESIGN.md`. Shrinkage note: `SHRINKAGE_NOTE.md`.
