# Detection time

All data is synthetic. The billing gaps, CRM edits, baseline lag and finance faults were generated or simulated by the same build that handles them. Nothing here is a real-world result.

Detection times depend on the thresholds below and on the simulated clock. They are from one seed. They are not claims about a real system.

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
| Queue age first alert | 2026-06-23 17:00 |
| Error rate first alert | 2026-06-23 15:00 |
| Reconciliation gap first alert | 2026-06-24 19:00 |
| First monitor alert, hours after the first affected invoice was ready | 0.5 |
| First reconciliation finding at | 2026-06-24 18:15 |
| First reconciliation finding, hours after the first affected invoice was ready | 27.8 |
| Reconciliation read attempts that failed (it retries every tick until a read works) | 189 |

Reconciliation reads finance through the same API, so during the outage its read fails and it retries every tick. It sees the gap only after finance is back, which is why the monitor signals on queue age and error rate come first.

## Sender worker stopped, finance healthy

| Measure | Value |
| --- | --- |
| Window | 2026-10-16 08:00 to 2026-10-19 08:00 |
| Invoices that became ready inside the window | 1 (from 1 deal(s)) |
| First of them ready at | 2026-10-16 19:15 |
| Queue age first alert | 2026-10-16 22:00 |
| Error rate first alert | none |
| Reconciliation gap first alert | 2026-10-18 06:00 |
| First monitor alert, hours after the first affected invoice was ready | 2.8 |
| First reconciliation finding at | 2026-10-18 06:00 |
| First reconciliation finding, hours after the first affected invoice was ready | 34.8 |
| Reconciliation read attempts that failed (it retries every tick until a read works) | 0 |

Nothing is attempted, so the error rate has no calls to measure and stays quiet. Queue age and the reconciliation gap fire.

## Alert-hours over the whole default run

Hourly evaluations at which a signal was on. Inside means inside the injected outage or slow window, or within 3 days after it. Outside means everywhere else, where only the default random fault rates act. A count of 0 outside says the thresholds did not fire on those rates in this run. It does not show they would stay quiet on real traffic.

| Signal | Inside fault windows | Outside |
| --- | --- | --- |
| queue_age | 50 | 0 |
| error_rate | 10 | 0 |
| recon_gap | 35 | 0 |

![Queue age through the outage](charts/detection_outage.png)
