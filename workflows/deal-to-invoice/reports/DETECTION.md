# Detection time

All data is synthetic. The billing gaps, CRM edits, baseline lag and finance faults were generated or simulated by the same build that handles them. Nothing here is a real-world result.

Detection times depend on the thresholds below and on the simulated clock. Each scenario is a single injected event. The first table of each scenario is one run at one seed. The spread tables repeat the same event over the default seed and seeds 1 to 20, where the only thing that changes is which deals are ready inside the window (fix delays and random faults). They are small samples and not claims about a real system.

Two clocks are given. From the window start is how long the problem existed before anything fired. From the first affected invoice is how long after the first invoice that the problem touched. They differ because a monitor fed by traffic cannot see a fault before traffic arrives: with no invoice ready, the queue is empty and no call is made, so queue age and error rate stay quiet.

## Thresholds used

| Signal | Fires when |
| --- | --- |
| Queue age | 120 minutes or more |
| Error rate | 50% or more of calls in 60 minutes, with at least 4 calls |
| Reconciliation gap | 1 or more missing invoice(s) at the last daily run (grace 12 hours, run at 06:00) |

## Finance outage

| Measure | Value |
| --- | --- |
| Window | 2026-06-23 06:00 to 2026-06-24 18:00 |
| Invoices that became ready inside the window | 13 (from 1 deal(s)) |
| First of them ready at | 2026-06-23 14:30 |
| Hours from the window start to the first affected invoice (no traffic before it, so nothing to detect) | 8.5 |
| Queue age first alert | 2026-06-23 17:00 |
| Error rate first alert | 2026-06-23 15:00 |
| Reconciliation gap first alert | 2026-06-24 19:00 |
| First monitor alert, hours after the window start | 9.0 |
| First monitor alert, hours after the first affected invoice was ready | 0.5 |
| First reconciliation finding at | 2026-06-24 18:15 |
| First reconciliation finding, hours after the window start | 36.2 |
| First reconciliation finding, hours after the first affected invoice was ready | 27.8 |
| Reconciliation read attempts that failed (it retries every tick until a read works) | 189 |

Reconciliation reads finance through the same API, so during the outage its read fails and it retries every tick. It sees the gap only after finance is back, which is why the monitor signals on queue age and error rate come first. A half hour from the first affected invoice is also hours from the start of the outage, because nothing was sent in between.

### Finance outage, same window, over the default seed and seeds 1 to 20

| Measure | Over the runs |
| --- | --- |
| Runs with at least one invoice ready inside the window | 21 of 21 |
| Invoices ready inside the window | 13 to 13, median 13 |
| Hours from window start to the first affected invoice | 8.5 to 8.5, median 8.5 (n 21) |
| First monitor alert, hours after the window start | 9.0 to 9.0, median 9.0 (n 21) |
| First monitor alert, hours after the first affected invoice | 0.5 to 0.5, median 0.5 (n 21) |
| First reconciliation finding, hours after the window start | 36.2 to 36.2, median 36.2 (n 21) |
| First reconciliation finding, hours after the first affected invoice | 27.8 to 27.8, median 27.8 (n 21) |

The seeds change the random faults and the fix delays. They do not change which deal is ready inside this window, so the spread above is empty: it is one event repeated, not independent evidence.

### Finance outage, the same 36-hour window moved in steps of 14 days (20 windows, default seed)

| Measure | Over the runs |
| --- | --- |
| Runs with at least one invoice ready inside the window | 1 of 20 |
| Invoices ready inside the window | 0 to 1, median 0 |
| Hours from window start to the first affected invoice | 11.0 to 11.0, median 11.0 (n 1) |
| First monitor alert, hours after the window start | 13.0 to 13.0, median 13.0 (n 1) |
| First monitor alert, hours after the first affected invoice | 2.0 to 2.0, median 2.0 (n 1) |
| First reconciliation finding, hours after the window start | 36.2 to 36.2, median 36.2 (n 1) |
| First reconciliation finding, hours after the first affected invoice | 25.2 to 25.2, median 25.2 (n 1) |

Moving the window changes which deals are ready inside it. A window with no invoice ready inside it has no traffic and so nothing can fire: those runs are the blind spot, counted in the first row. They are small samples.

## Sender worker stopped, finance healthy

| Measure | Value |
| --- | --- |
| Window | 2026-10-16 08:00 to 2026-10-19 08:00 |
| Invoices that became ready inside the window | 1 (from 1 deal(s)) |
| First of them ready at | 2026-10-16 19:15 |
| Hours from the window start to the first affected invoice (no traffic before it, so nothing to detect) | 11.2 |
| Queue age first alert | 2026-10-16 22:00 |
| Error rate first alert | none |
| Reconciliation gap first alert | 2026-10-18 06:00 |
| First monitor alert, hours after the window start | 14.0 |
| First monitor alert, hours after the first affected invoice was ready | 2.8 |
| First reconciliation finding at | 2026-10-18 06:00 |
| First reconciliation finding, hours after the window start | 46.0 |
| First reconciliation finding, hours after the first affected invoice was ready | 34.8 |
| Reconciliation read attempts that failed (it retries every tick until a read works) | 0 |

Nothing is attempted, so the error rate has no calls to measure and stays quiet. Queue age and the reconciliation gap fire.

### Sender worker stopped, spread over runs

| Measure | Over the runs |
| --- | --- |
| Runs with at least one invoice ready inside the window | 17 of 21 |
| Invoices ready inside the window | 0 to 1, median 1 |
| Hours from window start to the first affected invoice | 1.5 to 55.2, median 24.8 (n 17) |
| First monitor alert, hours after the window start | 4.0 to 58.0, median 27.0 (n 17) |
| First monitor alert, hours after the first affected invoice | 2.0 to 2.8, median 2.5 (n 17) |
| First reconciliation finding, hours after the window start | 22.0 to 70.0, median 46.0 (n 17) |
| First reconciliation finding, hours after the first affected invoice | 12.2 to 35.8, median 25.2 (n 17) |

## Alert-hours over the whole default run

Hourly evaluations at which a signal was on. Inside means inside the injected outage or slow window, or within 3 days after it. Outside means everywhere else, where only the default random fault rates act. A count of 0 outside says the thresholds did not fire on those rates in this run. It does not show they would stay quiet on real traffic.

| Signal | Inside fault windows | Outside |
| --- | --- | --- |
| queue_age | 50 | 0 |
| error_rate | 10 | 0 |
| recon_gap | 35 | 0 |

![Queue age through the outage](charts/detection_outage.png)
