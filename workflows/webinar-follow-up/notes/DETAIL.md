The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

After a webinar, marketing exports a registrant list and it sits. The account executive (AE) with an open deal never hears that the buyer asked about price, a customer's question never reaches their customer success manager (CSM), and students and competitors are passed to sales. This build reads the registrant and attendance files within minutes of the event ending. It matches each person to an account, sorts them into one of eight categories, scores their engagement and queues the follow-up. That is a task for the deal's AE, a note for the CSM, a ranked task for a sales development rep (SDR), a nurture track, or a recorded reason for no sales follow-up. Marketing gets a report in pipeline terms.

## The workflow on one page

```mermaid
flowchart TD
    A["Registrant and attendance exports"] --> B["Intake: reject bad rows, merge duplicates, drop staff"]
    B --> C["Match: business domain first, then company name"]
    C -->|"personal domain or weak match"| Q["Review queue with a best guess"]
    C -->|"no account"| E["Enrich from the stand-in table"]
    C --> D["Classify into eight categories"]
    E --> D
    D --> S["Score engagement, 0 to 100"]
    S --> X{"Suppressed?"}
    X -->|"yes"| Y["Recorded, no outreach"]
    X -->|"no"| R["Route"]
    R --> W["CRM stand-in: members, tasks, notes"]
    W --> K["Clock: event end to task queued"]
    K --> P["Event reports and outcome backtest"]
```

## See it run

An attendee on an open deal registers on 8 June and attends the healthcare session on 10 June. The export has one row for them. The company is typed with a stray full stop, which does not matter because the email domain is known to the CRM.

```
W2-0577,healthcare-compliance,timo.s@quillgateclinics.example,Timo S.,Quillgate Clinics.,Operations Director,2026-06-08T16:19:46,yes,11,legacy_scheduling_software,yes,within_3_months,"Hi, How does it handle sickness and absence at short notice? Thanks!",
```

The domain attaches the account. The deal stage and amount are read from the stage history as at the event end, so the person is a contact on an open deal. The score is 75.5 (high). The AE who owns the deal gets this task, 28 minutes after the event ended, with the question quoted:

```
healthcare-compliance|timo.s@quillgateclinics.example|AE,healthcare-compliance,healthcare-compliance|timo.s@quillgateclinics.example,AE,ae_task,R10,Alina Rusu,A0337,D00566,Buyer attended the webinar: Timo S. at Quillgate Clinics,"Timo S. (Operations Director) at Quillgate Clinics. Deal D00566, stage Qualified, EUR 30,000. Attended 11 of 60 minutes (18%). Asked: ""Hi, How does it handle sickness and absence at short notice? Thanks!"" Poll, replacing the current tool: yes. Poll, decision timeline: within_3_months. Poll, tool today: legacy_scheduling_software.",high,2026-06-10T16:28:19,2026-06-10T17:30:00,open,2026-06-10T16:28:19
```

The clock row, with 0.47 working hours against a target of 4:

```
healthcare-compliance,healthcare-compliance|timo.s@quillgateclinics.example,ae_task,AE,open_deal,high,2026-06-10T16:00:00,2026-06-10T16:28:19,2026-06-10T16:28:19,0.47,0.47,yes,yes
```

## Results on the test data

All results are on synthetic data for an invented company. Three webinars, files in `inputs/`, answer key in `answer/`.

- **Clean-up.** 960 rows came in. 15 were rejected with a reason, 21 were internal staff and the rest merged to 875 people. 434 attended.
- **Matching.** 344 of the 384 attached people matched on a known email domain, which is a lookup and was always right. The informative figures are the name-only matches, 26 right of 28 (92.9%, a small sample), and the 156 people sent to the review queue (personal address, weak or shared name). 10 of them really sit on an open deal. The review queue showed a best guess for 34 people and was right for 29.
- **Classification.** 180 of 875 people stayed unknown and wait for a person. 97 of them attended and 94 were engaged. They have no owner, no task and no clock. The other 695 all got the planted category, but the rules and the generator share their definitions, so that 100% checks for coding slips and says nothing about accuracy on real registrants.
- **Routing.** 191 people reached a named person with a task: 37 AE tasks, 140 SDR tasks and 14 CSM tasks.
- **Speed.** 134 of 177 AE and SDR tasks (75.7%) were queued within 4 working hours of the event end, counting only office hours. In clock hours it was 115 (65.0%). 40 of the 134 were queued in the last hour of the working day. Nobody acts on a task here, so this measures queueing, not reaction. The 21 tasks created from the late attendance file all missed.
- **Meetings, simulated.** 66 meetings from 875 people (7.5%). The rates by category and band come from planted settings, and those settings were raised after a first run gave 31 meetings, so they are not findings (see [OUTCOMES](../reports/OUTCOMES.md)). The score comparison is in the step to cut.

![Registered, attended and engaged by category](../reports/charts/funnel_by_category.png)

![Where registrants were routed](../reports/charts/where_registrants_were_routed.png)

![Simulated meetings by engagement band](../reports/charts/meetings_by_engagement_band.png)

Reports: [event reports](../reports/), [OUTCOMES](../reports/OUTCOMES.md), [TIMING](../reports/TIMING.md), [VALIDATION](../reports/VALIDATION.md).

## How the parts work

| Part | What it does | Where |
|---|---|---|
| Intake | Checks each row, merges duplicates, drops internal staff | `webinarflow/intake.py` |
| Matching | Domain first, then company name with a threshold and a gap | `webinarflow/matching.py` |
| Enrichment | Stand-in lookup for companies with no account | `webinarflow/enrich.py` |
| Classify and score | Eight categories with reason codes, score from config | `classify.py`, `score.py` |
| Routing | Suppression, owner, SDR daily cap, opening line | `route.py`, `compose.py` |
| Clock | Working hours, event end to task queued | `webinarflow/clock.py` |
| CRM stand-in | Upserts members, tasks and notes, so a re-run changes nothing | `webinarflow/crm.py` |
| Reports | Event reports, outcomes, timing, validation, charts | `analysis.py`, `reports.py`, `charts.py` |
| Test data | Generator and answer key, never read by the pipeline | `generate.py`, `answer/` |

## Run it

```
python workflows/webinar-follow-up/run.py
python -m pytest workflows/webinar-follow-up -q
```

Every rule and threshold is in `config.yaml`. See the [glossary](../../../docs/GLOSSARY.md), [running notes](../../../docs/RUNNING.md) and [company brief](../../../company/README.md).

## When it stops working

| Feed or write | How the build notices | What it does | Check first |
|---|---|---|---|
| Export file missing, empty or without its header | Read fails with a named file | Skips that webinar, other webinars run, exit code 2 | Did the platform export land? |
| Late attendance file missing | Read fails | Processes the first export only, warns | The reconciliation job |
| Malformed row (bad email, time, minutes) | Row check | Row goes to `out/rejects.csv` with a reason | The reject reasons |
| Webinar list missing, or a webinar outside the window | Read or date check | Message, nothing written | `webinars.csv` dates |
| Do-not-contact, escalation or touch list missing | Read fails | Empty list and a message in `out/run_messages.csv` | That list's export |
| Enrichment gap | Missing row or field | Person is unknown and queued with the gap named | The enrichment feed |
| CRM write | Upsert compares content | Writes only changed records, the same run twice writes nothing | `out/crm_write_log.csv` |

## The step to cut

The engagement score. Over all 875 people it ranks simulated meetings at 0.709 against 0.691 for attended yes or no alone. The difference is 0.019 and its interval runs from -0.015 to 0.053, so it includes zero. Among the 251 attendees in routable categories, share watched alone scores 0.576 and the score 0.526. As a gate for the SDR route it changes 14 of 875 people. The recommendation is to route on attended and order overflow by share watched. The generator ties interest to every signal, so even this small gain partly restates the generator.

## Limits

- Synthetic data for an invented company. Nothing here is a real-world result.
- Meetings are simulated from a planted chance. The backtest can only find what was planted, and only 66 meetings exist.
- Nothing is connected. The webinar platform, enrichment provider and CRM are files. The contact table is generated.
- Deal stage, amount and customer status are read as at the event end. The deal owner and account owner are current-state fields with no history.
- The clock stops overnight, so a task moved to the next morning costs about half an hour of working time.
- The review queue has no owner or clock, so 180 unknown people, 94 of them engaged attendees, wait for a person.

## Decisions a team would need to make

1. How many tasks an SDR can take in a day (8 here) and which SDR covers which segment (an assumption here).
2. Whether the score gates the SDR route or attendance does. The cut points are 60 and 35.
3. Whether a person on a personal email may ever be attached without a human check. Here they never are.
4. The company-name match threshold (0.90 with a gap of 0.08) and the review floor (0.70).
5. Whether an open deal outranks customer status. Here it does, and the CSM still gets a note.
6. What an open escalation blocks. Here it blocks sales and nurture and leaves the CSM note.
7. How long a recent touch by the same team suppresses a task (5 days here).
8. The speed target (4 working hours) and when the late attendance file should land.
9. Who owns the review queue and how fast it must be cleared. Here nobody does, and unknown registrants get no nurture track while they wait.

## What broke while building it

A separate review ran the build, broke it on purpose and read every figure against its file.

- The meeting chances in the generator had been raised after a first run gave 31 meetings, and nothing on the outcomes page or in the README said so. Both now say it, and the page states that the rates by category and band are planted settings, not findings.
- The 4-hour timing figure counted only office hours. 40 of the 134 tasks that met it were queued in the last hour of the working day, and in clock hours 115 of 177 (65.0%) met it. Both views are now in `reports/TIMING.md` and the README.
- The 695 of 695 classification figure was presented as a result. It restates the generator's definitions, so the README and `reports/VALIDATION.md` now lead with the 180 unknown people (94 of them engaged) who have no owner and no clock.
- Faults put into the code on purpose (suppression, escalation, name-match gap, freeze of queued tasks) were caught by unit tests, but suppression had no test on the full run and the name-match gap had none at all. Both tests were added.
- The suite took about 95 seconds on a busy machine. One session run on isolated inputs now serves most tests, and name matching indexes each account once. About 22 seconds of CPU, same assertions.
- A doc test held a list of real vendor names, spelled backwards. The list and the test were removed.
