# Webinar registrants matched, classified and sent to the right person the same day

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
- **Matching.** 384 people were attached to an account and 382 were right (99.5%). Name-only matches were 26 right of 28 (92.9%). The two wrong ones typed a look-alike company on an unknown domain. 156 people went to the review queue, and 10 of them really sit on an open deal.
- **Classification.** 695 people got a category and all 695 were right. 180 stayed unknown and wait for a person. The rules and the generator share definitions, so the 100% mostly shows no coding slip.
- **Routing.** 191 people reached a named person with a task: 37 AE tasks, 140 SDR tasks and 14 CSM tasks.
- **Speed.** 134 of 177 AE and SDR tasks (75.7%) were visible within 4 working hours of the event end. The median was 0.49 hours. The 21 tasks created from the late attendance file all missed, and 22 of the 41 tasks pushed to a later day by the SDR cap missed.
- **Meetings, simulated.** 66 meetings from 875 people (7.5%). High engagement 16.3% (22 of 135), no-shows 2.3% (10 of 441). Tasks queued fast: 26.1% (35 of 134). Queued later: 4.9% (2 of 41), too small to conclude.

![Registered, attended and engaged by category](reports/charts/funnel_by_category.png)

![Where registrants were routed](reports/charts/where_registrants_were_routed.png)

![Simulated meetings by engagement band](reports/charts/meetings_by_engagement_band.png)

Reports: [event reports](reports/), [OUTCOMES](reports/OUTCOMES.md), [TIMING](reports/TIMING.md), [VALIDATION](reports/VALIDATION.md).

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

Every rule and threshold is in `config.yaml`. See the [glossary](../../docs/GLOSSARY.md), [running notes](../../docs/RUNNING.md) and [company brief](../../company/README.md).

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
- Classification accuracy mostly confirms that the rules match the planted definitions.

## Decisions a team would need to make

1. How many tasks an SDR can take in a day (8 here) and which SDR covers which segment (an assumption here).
2. Whether the score gates the SDR route or attendance does. The cut points are 60 and 35.
3. Whether a person on a personal email may ever be attached without a human check. Here they never are.
4. The company-name match threshold (0.90 with a gap of 0.08) and the review floor (0.70).
5. Whether an open deal outranks customer status. Here it does, and the CSM still gets a note.
6. What an open escalation blocks. Here it blocks sales and nurture and leaves the CSM note.
7. How long a recent touch by the same team suppresses a task (5 days here).
8. The speed target (4 working hours) and when the late attendance file should land.
9. Whether unknown registrants are held or nurtured while a person decides. Here they are held.

## What broke while building it

Filled in after the independent review.
