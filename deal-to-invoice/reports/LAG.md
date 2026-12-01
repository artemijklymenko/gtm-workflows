# Lag: closed-won to invoice issued

All data is synthetic. The billing gaps, CRM edits, baseline lag and finance faults were generated or simulated by the same build that handles them. Nothing here is a real-world result.

## What this report can and cannot show

It cannot show that the pipeline is faster than a manual process, and it says nothing about time saved. Both sides are simulated, and almost every figure below is set by a typed-in assumption.

- Ready at close: the lag is zero by construction. 126 of 126 close times fall exactly on the 15-minute tick, because the generator draws the minutes from 0, 15, 30 and 45. The simulation runs the gate and the sender on every tick from midnight and takes no processing time. So a deal ready at close is gated and sent in the tick of its close. 9 of 13 such deals have a lag of exactly 0 in the one-seed default run, and 13 of 13 with no faults. An earlier version of this report said the lag was bounded by waiting for the next tick. That was wrong: the wait is zero.
- Waited in the fix queue: the lag is the fix delay. Each fix row draws its delay from the ranges in `config.yaml` (hours: finance ops 24 to 96, sales ops 8 to 72, account manager 24 to 120), and the deal waits for its last row. The median and the 90th percentile of this group repeat those ranges. They are not findings.
- The baseline is generated on its own: a log-normal lag with median 6 days and sigma 0.6, floor 1 day, and 15% of deals delayed a further 14 to 35 days, drawn per deal without looking at readiness. Any difference between the baseline of two groups is chance. It is therefore shown for all deals with an accepted quote only, and no group is compared with it.
- What the numbers can show is the effect of the injected faults on deals that are ready at close, the one lag that config does not fix. See below.

## Pipeline lag in days, median / 90th percentile (nearest rank)

Lag is the time from the close time to the moment finance stamped invoice 1. A group of fewer than 50 deals is marked small sample: all three groups are. The pooled column repeats the default-fault simulation over seeds 1 to 20. Deals with no accepted quote are never invoiced and are not in this table.

| Group | Deals | Default faults, one seed | No faults | Default faults, 20 seeds pooled | Not issued by the end |
| --- | --- | --- | --- | --- | --- |
| Ready at close (small sample) | 13 | 0.00 / 0.01 | 0.00 / 0.00 | 0.00 / 0.01 | 1 |
| Waited in the fix queue (small sample) | 22 | 2.29 / 4.38 | 2.26 / 4.38 | 2.49 / 3.92 | 1 |
| All deals with an accepted quote (small sample) | 35 | 1.64 / 3.34 | 1.61 / 3.33 | 1.73 / 3.68 | 2 |

Deals not issued by the end are the deals whose invoices finance rejected. They sit in the dead-letter queue waiting for a person.

## What faults do to deals that are ready at close

In the one-seed default run, 3 of 13 ready deals were invoiced later than their close tick because a fault was active (delays in minutes: 15, 15, 2565), and 1 was not issued (a finance rejection). Over 21 runs (the default seed and seeds 1 to 20), 44 of 273 ready-deal runs were delayed and 9 not issued. This depends on the fault rates and windows in `config.yaml`, which are assumptions.

## The assumed manual baseline, all deals with an accepted quote

| Deals | Median / 90th percentile, days | Origin |
| --- | --- | --- |
| 35 (small sample) | 8.00 / 16.00 | assumption in `config.yaml`, not measured |

It is shown so that the assumption is visible. It is not set beside the pipeline figures above.
