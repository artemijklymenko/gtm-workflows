# Chaos runs

All data is synthetic. The billing gaps, CRM edits, baseline lag and finance faults were generated or simulated by the same build that handles them. Nothing here is a real-world result.

The whole pipeline under each fault alone and under all six together, at the stress rates in `config.yaml`, with seeds [1, 2, 3, 4, 5, 6]. Invariants: every deal is in one named place and each ready deal has every invoice once in finance or the missing ones in a named queue; no invoice appears twice; for invoiced deals the totals in finance equal the CRM side.

| Fault | Runs | Invariants held | Violations | Invoices created (min to max) | Timeouts, not created | Lost responses | Recovered by key lookup | Duplicate deliveries | Rejected | Calls refused (outage) | Calls in slow period |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| timeout | 6 | 6 of 6 | 0 | 91 to 91 | 1283 | 0 | 0 | 0 | 0 | 0 | 0 |
| lost_response | 6 | 6 of 6 | 0 | 91 to 91 | 0 | 98 | 98 | 0 | 0 | 0 | 0 |
| duplicate_delivery | 6 | 6 of 6 | 0 | 91 to 91 | 0 | 0 | 0 | 118 | 0 | 0 | 0 |
| reject | 6 | 6 of 6 | 0 | 65 to 87 | 0 | 0 | 0 | 0 | 81 | 0 | 0 |
| outage | 6 | 6 of 6 | 0 | 91 to 91 | 0 | 0 | 0 | 0 | 0 | 2850 | 0 |
| slow | 6 | 6 of 6 | 0 | 91 to 91 | 169 | 0 | 0 | 0 | 0 | 0 | 291 |
| all faults together | 6 | 6 of 6 | 0 | 65 to 87 | 1471 | 104 | 104 | 87 | 81 | 2850 | 300 |

Final deal states summed over all runs: invoiced 1412, fix_queue 0, send_queue 0, dead_letter 58.

Dead-letter deals are the ones finance rejected. They wait for a person and are not redriven. Every fault in a row fired at least once in every run of that row.
