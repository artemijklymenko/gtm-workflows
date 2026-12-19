# Buying signal routing

*Buying-signal routing*

**From my work.** I have built signal plays end to end: website visitor identification to outreach with a live Slack alert to the rep, and intent tracking on prospects from posts, hires, news and website visits in HubSpot.

## What this does for a revenue team

Sales reps get more buying signals than they can read: a new hire at a target account, a job advert, a website visit. This build decides which signals deserve a person's attention. For each one it writes an alert to the account owner, or a reason for dropping it, and a CRM update. RevOps can see why every signal was kept or dropped. The company is Nethbrook, a fictional B2B SaaS business.

## In short

- Rule: every signal ends in one place with one reason code. It is checked, matched to an account, deduplicated, suppressed (customer, open deal, do-not-contact, too old, alerted recently), scored and routed to the account owner. Alerts above a score of 50 go out, capped at 3 a rep a day.
- Boundary: nothing is connected. No CRM, chat tool, email or AI model is called, the alert text is a template and the CRM output is CSV files. No real rep saw an alert, and rep responses are simulated.
- Decision for a team: alerts per rep per day, the threshold and type points, whether website visits may alert on their own, the recently-alerted window (14 days) and who works the ambiguous queue.
- Result on the synthetic data: suppression removed 5,368 of 7,469 alerts (71.9%), and the score threshold added nothing measurable.

## The workflow on one page

```mermaid
flowchart LR
    A["Signal in: six feeds, one row per event"] --> B["Intake: check every row"]
    B -->|"bad row"| R["Reject file with a reason"]
    B --> C["Match the company to an account"]
    C -->|"not sure"| Q["Queue: needs a person"]
    C -->|"no account"| U["Unmatched file"]
    C --> D["Drop duplicates across feeds"]
    D --> E["Suppress: do-not-contact, customer, open deal, too old, alerted recently"]
    E --> F["Score: type, freshness, account fit, stacking"]
    F --> G{"Score at or above the threshold?"}
    G -->|"no"| L["Signal log only"]
    G -->|"yes"| H["Route: account owner, or cover if away"]
    H --> I{"Rep under the daily cap?"}
    I -->|"yes"| J["Message out: one alert from a template"]
    I -->|"no"| K["Message out: next-day digest"]
    J --> M["Response handled: acknowledged, acted, dismissed with a reason, expired"]
    K --> M
    M --> N["CRM updated: task, account note, signal log"]
    L --> N
```

## What it found

- Most signals never reach a rep. The year's signals become 1,256 alerts. In this simulation each rep gets 0.430 alerts a day against an assumed 2.899 items a day (the 2.899 is an assumption about the old process, not a measurement).
- Suppression accounts for 74.5% of the reduction from matched items to alerts, mostly because the account already has an open deal or is a customer.
- The scoring threshold adds nothing measurable here. Account-days scored below it opened a new deal 43.6% of the time, the alerted ones 42.8%. It is the step the build recommends cutting, for the team to confirm.
- Website visits are scored highest and look like noise. They make up 60% of the alerts and their lift is 1.04. 56 of the 89 tied rows suppressed as recently alerted sat behind an untied website visit.
- The backtest recovers what was planted and little else. 141 of 997 alerts with a full window sit on a planted signal and all 141 hit by construction. The other 856 hit at a lift of 1.03.

![Items per rep per day by stage](reports/charts/volume_by_stage.png)

## Limits

- Synthetic data on an invented company. The generator placed signals tied to deals 3 to 40 days before them, so the backtest can only recover what was planted. Nothing says that an alert causes a deal.
- No real rep saw an alert. Rep responses are simulated and marked `simulated` in every output file that carries one.
- Nothing is connected. The alert text is a template and the CRM output is a set of CSV files.
- The first analysis was written without consulting the answer file, which was in the repository throughout.
- The no-look-ahead test cannot protect account owner, segment, name or the fit fields, because they have no history. A leak through them would pass.
- Matching was worse on the website feed (91.4%) than the overall 96.5%, and 67 of 1,256 alerts (5.3%) sit on a wrong account or a company that is not an account.

## In a real stack

Signals would come from HubSpot Breeze signals, website visitor tracking and Exa for news. Account, owner, open-deal, customer and do-not-contact data would be read from the CRM (HubSpot or Salesforce), and alerts would reach reps as CRM tasks and notes. Sales development and marketing would use the alerts, and revenue operations would own the rules.

## Run it

```
python workflows/buying-signal-routing/run.py
python -m pytest workflows/buying-signal-routing -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code.
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result.
- [notes/FINDINGS.md](notes/FINDINGS.md), [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md) and the [glossary](../../docs/GLOSSARY.md).
- [reports/VOLUME.md](reports/VOLUME.md), [reports/BACKTEST.md](reports/BACKTEST.md), [reports/EXPERIMENTS.md](reports/EXPERIMENTS.md).
