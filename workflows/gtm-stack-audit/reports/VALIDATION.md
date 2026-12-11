# Validation: found against planted

The generator planted these problems on purpose and wrote them to `answer/`. The pipeline never reads that folder. This page compares what the pipeline found with what was planted. The same build made both, so finding them shows the code agrees with its own test data. It does not show the rules would work on a real stack.

## Planted problems

| Problem | Planted | Found | Missed | Extra | Missed items | Note |
|---|---|---|---|---|---|---|
| Seats never used | 16 | 16 | 0 | 0 | none |  |
| Seats that lapsed | 6 | 6 | 0 | 1 | none |  |
| Seats of leavers | 21 | 21 | 0 | 0 | none |  |
| New joiner inside grace, wrongly called unused | 3 | 3 | 0 | 0 | none | found means not flagged |
| Idle integration seat, wrongly called unused | 1 | 1 | 0 | 0 | none | found means not flagged |
| Admin seat, wrongly called unused | 15 | 15 | 0 | 0 | none | found means not flagged |
| Quarterly user, wrongly called unused | 3 | 3 | 0 | 0 | none | found means not flagged |
| Overlap pairs flagged | 2 | 2 | 0 | 0 | none |  |
| Retire direction of those pairs | 2 | 2 | 0 | 0 | none |  |
| Near-threshold decoy left unflagged | 1 | 1 | 0 | 0 | none | found means not flagged |
| Pair only the plain count flags | 1 | 1 | 0 | 0 | none |  |
| Notice already missed | 1 | 1 | 0 | 0 | none |  |
| Inside the window to act | 1 | 1 | 0 | 0 | none |  |
| Personal data with no CRM link or no write-back | 3 | 3 | 0 | 0 | none |  |
| CRM writer with no owner | 1 | 1 | 0 | 0 | none |  |
| Tools nobody administers | 3 | 3 | 0 | 0 | none |  |
| Administrator who left | 1 | 1 | 0 | 0 | none |  |
| Heavily used expensive tool left alone | 1 | 1 | 0 | 1 | none | extra is the system of record |
| Uplift clause found and priced | 1 | 1 | 0 | 0 | none |  |
| Large-rung replace candidate | 1 | 1 | 0 | 0 | none | thresholds were set after seeing the data |
| Bad input rows set aside | 3 | 3 | 0 | 0 | none | duplicate seat, unknown user, negative count |

Extra means flagged by the pipeline and not planted. Each one is checked here.

- Seats that lapsed: T06 F02 (generated as light)

- Heavily used expensive tool left alone: T01

## Intended seat behaviour against the class the pipeline assigned

Each seat was generated with a behaviour. Light users are generated to make a few key actions a month, so some land under the under-used line and some above it. That boundary case is noise on purpose.

Quarterly users are the planted false alarm. The two-month window alone cannot tell them from people who stopped, so a seat idle for two months but used within four is called quiet and is never cut. A user who comes back less often than every four months would still look unused.

| Intended | active | underused | quiet | unused_never | unused_lapsed | leaver | protected | grace |
|---|---|---|---|---|---|---|---|---|
| active | 141 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| active_or_underused | 29 | 14 | 0 | 0 | 1 | 0 | 0 | 0 |
| grace | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 |
| leaver | 0 | 0 | 0 | 0 | 0 | 21 | 0 | 0 |
| periodic | 0 | 0 | 3 | 0 | 0 | 0 | 0 | 0 |
| protected | 0 | 0 | 0 | 0 | 0 | 0 | 19 | 0 |
| unused_lapsed | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 0 |
| unused_never | 0 | 0 | 0 | 16 | 0 | 0 | 0 | 0 |

## What this does not show

- The large-rung thresholds (cover from 0.50, cost from EUR 10,000, under 65% of seats active) were set after seeing which tool they picked. Finding that tool is not independent evidence.
- The overlap threshold of 0.70 and the decoy at 0.69 were set together. A reader who moves the line moves the result. The line is in `config.yaml`.
- Usage is simulated from fixed behaviours. Real usage exports have gaps, renamed users and shared logins that are not modelled.
- Capability levels and usage shares were typed by the generator. In practice they would come from vendor documentation and event exports, and would be less clean.
