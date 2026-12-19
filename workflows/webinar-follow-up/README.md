# Webinar follow-up

*Webinar registrants matched, classified and sent to the right person the same day*

**From my work.** I have built a webinar registrant enrichment chain much like this one.

## What this does for a revenue team

After a webinar, marketing exports a registrant list and it sits. The account executive (AE) with an open deal never hears that the buyer asked about price, and a customer's question never reaches their customer success manager (CSM). This build matches each registrant to an account within minutes of the event ending, sorts them into one of eight categories, scores engagement and queues the follow-up. That is a task for the deal's AE, a note for the CSM, a ranked task for a sales development rep (SDR), a nurture track, or a recorded reason for no outreach.

## In short

- Rule: match on business email domain first, then on company name. Attendees on an open deal go to the deal's AE, customers to the CSM, and the rest to an SDR ranked by engagement score.
- Boundary: a personal email address is never attached to an account without a human check. Unknown registrants get no owner, no task and no clock until a person reviews them.
- Decision for a team: how many tasks an SDR can take in a day (8 here), and whether the engagement score or attendance gates the SDR route.
- Result on the synthetic data: 134 of 177 AE and SDR tasks (75.7%) were queued within 4 working hours of the event end, and 191 of 875 registrants reached a named person with a task.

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

Registrants that cannot be matched with confidence wait in a review queue with a best guess.

## What it found

- 960 rows came in. 15 were rejected with a reason, 21 were internal staff and the rest merged to 875 people. 434 attended.
- 180 of 875 people stayed unknown and wait for a person. 94 of them were engaged attendees, and they have no owner, no task and no clock.
- 134 of 177 tasks met the 4 working hour target (75.7%). In clock hours it was 115 (65.0%), and 40 of the 134 were queued in the last hour of the working day.
- Name-only matches were right for 26 of 28 (92.9%, a small sample). The review queue showed a best guess for 34 people and was right for 29.
- The engagement score ranks simulated meetings at 0.709 against 0.691 for attended yes or no alone. The difference is 0.019 and its interval runs from -0.015 to 0.053, so it includes zero. The score is the step to cut.
- 66 meetings from 875 people (7.5%) are simulated from planted settings that were raised after a first run gave 31 meetings. They are not findings.

## Limits

- Synthetic data for an invented company. Nothing here is a real-world result.
- Meetings are simulated from a planted chance. The backtest can only find what was planted, and only 66 meetings exist.
- Nothing is connected. The webinar platform, enrichment provider and CRM are files, and the contact table is generated.
- The 695 of 695 classification match restates the generator's definitions. It checks for coding slips and says nothing about accuracy on real registrants.
- Deal owner and account owner are current-state fields with no history. The clock stops overnight.
- Nobody acts on a task here, so the speed figure measures queueing, not reaction.

## In a real stack

The registrant and attendance exports would come from a webinar platform, matching would run against account and deal records in the CRM (HubSpot or Salesforce), and gaps would be filled by an enrichment provider (Apollo, Clay or ZoomInfo). Tasks and notes would be written back to the CRM. Revenue operations would own it, with marketing for the events and sales for the follow-up.

## Run it

```
python workflows/webinar-follow-up/run.py
python -m pytest workflows/webinar-follow-up -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/OUTCOMES.md](reports/OUTCOMES.md), [reports/TIMING.md](reports/TIMING.md), [reports/VALIDATION.md](reports/VALIDATION.md)
