# Chaos runs

All data is synthetic. The billing gaps, CRM edits, baseline lag and finance faults were generated or simulated by the same build that handles them. Nothing here is a real-world result.

The whole pipeline under each fault alone and under all six together, at the stress rates in `config.yaml`, with seeds [1, 2, 3, 4, 5, 6], twice: once against a finance stand-in that honors idempotency keys and once against one that ignores them.

## Finance honors idempotency keys

Invariants: every deal is in one named place; every invoiced deal has each key once in finance; no key appears twice; for invoiced deals finance equals the schedule built from the quote; no item sits pending after it used its attempts (it must be dead-lettered); reconciliation reports only missing invoices that sit in a named queue. Part of what holds here is the stand-in's own key handling, not the sender.

| Fault | Runs | Invariants held | Violations | Invoices created (min to max) | Timeouts, not created | Lost responses | Recovered by key lookup | Duplicate deliveries | Extra invoices the sender caused | Extra invoices from duplicate delivery | Extra invoices reconciliation reported | Rejected | Calls refused (outage) | Calls in slow period | Times an item was dead-lettered |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| timeout | 6 | 6 of 6 | 0 | 91 to 91 | 1612 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 |
| lost_response | 6 | 6 of 6 | 0 | 91 to 91 | 0 | 107 | 107 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| duplicate_delivery | 6 | 6 of 6 | 0 | 91 to 91 | 0 | 0 | 0 | 114 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| reject | 6 | 6 of 6 | 0 | 65 to 87 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 81 | 0 | 0 | 0 |
| outage | 6 | 6 of 6 | 0 | 91 to 91 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2850 | 0 | 234 |
| slow | 6 | 6 of 6 | 0 | 91 to 91 | 175 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 305 | 5 |
| all faults together | 6 | 6 of 6 | 0 | 65 to 87 | 1807 | 98 | 98 | 99 | 0 | 0 | 0 | 81 | 2850 | 379 | 255 |

Final deal states summed over all runs: invoiced 1412, fix_queue 3822, send_queue 0, dead_letter 58.

## Finance ignores idempotency keys

Invariants: the sender created no key twice (so a lost response never makes a duplicate); every extra invoice came from a duplicate delivery, which no sender can prevent; the extras are exactly what reconciliation reports as duplicates; finance equals the schedule built from the quote on the first invoice per key; no item sits pending after it used its attempts; reconciliation reports only duplicates and missing invoices that sit in a named queue.

| Fault | Runs | Invariants held | Violations | Invoices created (min to max) | Timeouts, not created | Lost responses | Recovered by key lookup | Duplicate deliveries | Extra invoices the sender caused | Extra invoices from duplicate delivery | Extra invoices reconciliation reported | Rejected | Calls refused (outage) | Calls in slow period | Times an item was dead-lettered |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| timeout | 6 | 6 of 6 | 0 | 91 to 91 | 1612 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 |
| lost_response | 6 | 6 of 6 | 0 | 91 to 91 | 0 | 107 | 107 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| duplicate_delivery | 6 | 6 of 6 | 0 | 104 to 119 | 0 | 0 | 0 | 114 | 0 | 114 | 114 | 0 | 0 | 0 | 0 |
| reject | 6 | 6 of 6 | 0 | 65 to 87 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 81 | 0 | 0 | 0 |
| outage | 6 | 6 of 6 | 0 | 91 to 91 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2850 | 0 | 234 |
| slow | 6 | 6 of 6 | 0 | 91 to 91 | 175 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 305 | 5 |
| all faults together | 6 | 6 of 6 | 0 | 81 to 100 | 1807 | 98 | 98 | 99 | 0 | 99 | 99 | 81 | 2850 | 379 | 255 |

Final deal states summed over all runs: invoiced 1412, fix_queue 3822, send_queue 0, dead_letter 58.

Dead-letter deals are the ones finance rejected. They wait for a person and are not redriven. Every fault in a row fired at least once in every run of that row.

Mutation tests keep the suite honest (`tests/test_chaos.py`): with the sender's lookup after an ambiguous result removed, the suite fails when finance ignores keys and still passes when it honors them, because the stand-in then hides the missing lookup. With retries made unlimited so that nothing is dead-lettered, the suite fails under both.
