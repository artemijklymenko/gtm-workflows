# Lag: closed-won to invoice issued

All data is synthetic. The billing gaps, CRM edits, baseline lag and finance faults were generated or simulated by the same build that handles them. Nothing here is a real-world result.

Both sides are simulated. The manual baseline is an assumption typed into `config.yaml`: a log-normal lag with median 6 days and sigma 0.6, floor 1 day, and 15% of deals delayed a further 14 to 35 days. It was not measured. The pipeline side depends on the fix delays and fault rates in the same file. The comparison shows the mechanism (what waits, and where). It is not a real-world result and it says nothing about time saved.

Lag is days from the close time to the moment finance stamped invoice 1. For the baseline it is the days from the close date to the date a person issued the invoice. Median / 90th percentile (nearest rank), in days.

| Group | Deals | Manual baseline | Pipeline, default faults, one seed | Pipeline, no faults | Pipeline, default faults, 20 seeds pooled | Not issued by the end |
| --- | --- | --- | --- | --- | --- | --- |
| Ready at close (small sample) | 13 | 6.00 / 15.00 | 0.00 / 0.01 | 0.00 / 0.00 | 0.00 / 0.01 | 1 |
| Waited in the fix queue (small sample) | 22 | 8.00 / 16.00 | 2.29 / 4.38 | 2.26 / 4.38 | 2.49 / 3.92 | 1 |
| All deals in scope (small sample) | 35 | 8.00 / 16.00 | 1.64 / 3.34 | 1.61 / 3.33 | 1.73 / 3.68 | 2 |

For deals ready at close the pipeline lag is minutes when finance is up, because a deal is picked up on the next 15-minute tick: median 0.0 minutes in the one-seed default run. The longest is 2565.0 minutes, a deal that closed while a fault was active. The 0.00 days in the table is the minutes. The lag for the other group is the fix-queue wait, which comes from the assumed fix delays.

A group of fewer than 50 deals is marked small sample. The pooled column repeats the simulation over seeds 1 to 20; the baseline has one draw per deal and does not change with the seed.

Deals not issued by the end are the deals whose invoices finance rejected. They sit in the dead-letter queue waiting for a person.

![Lag by group](charts/lag_ecdf.png)
