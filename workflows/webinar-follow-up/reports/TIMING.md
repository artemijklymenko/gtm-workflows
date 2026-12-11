# Timing: event end to follow-up queued

All data here is synthetic and the company is invented. Nothing here is a real-world result. The clock is simulated. Working hours are Monday to Friday, 09:00 to 17:30. The export lands 20 minutes after the event ends and the pipeline runs on arrival. The later attendance reconciliation lands at 14:00 on the next working day. Working hours are counted until the task is visible to its owner, so a task queued overnight counts from the next opening.

Design target: AE and SDR tasks visible within 4 working hours of the event end. This is a target, not a measured result.

| Webinar | AE and SDR tasks | Within target | Share | Median working hours | Slowest working hours |
|---|---|---|---|---|---|
| logistics-overtime | 68 | 40 | 58.8% | 0.49 | 23.50 |
| healthcare-compliance | 54 | 45 | 83.3% | 0.47 | 10.00 |
| product-launch | 55 | 49 | 89.1% | 0.49 | 5.66 |
| all three | 177 | 134 | 75.7% | 0.49 | 23.50 |

## Two plainer views of the same tasks

- In clock hours, with no pause overnight, 115 of 177 tasks (65.0%) were queued within 4 hours of the event end. The working-hours count above is higher because the clock stops overnight.
- 40 of the 134 tasks that met the target were queued after 16:30, in the last hour of the working day. Their owner had at most an hour of the working day left to act on them. An event that ends near the close of the working day has all its first-run tasks queued in that last hour. They count as fast although they would be seen the next morning.
- Visible means queued where the owner can see it. It does not mean read or acted on. Nobody acts on a task in this build.

## By task type

| Task type | Tasks | Within target | Share |
|---|---|---|---|
| ae_task | 37 | 33 | 89.2% |
| sdr_task | 140 | 101 | 72.1% |

## Why tasks miss the target

- 21 AE and SDR tasks were first created from the later attendance file, because the first export showed the person as a no-show or had not yet listed them. 21 of them missed the target.
- 41 SDR tasks were moved to a later working day by the daily cap of 8 tasks per SDR. 22 of them missed the target. The clock stops overnight, so a move to the next morning costs about half an hour of working time and only longer moves miss. Overflow is ranked by engagement score.
- Nurture tracks are queued in a batch at 09:00 on the next working day. 227 nurture items were queued this way.

