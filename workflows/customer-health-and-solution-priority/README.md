# Customer health and solution priority

*Customer health score and solution request prioritiser*

**From my work.** I built the customer heatmap customer success uses to spot churn risk, and a health dashboard of usage, payments, renewals and how fast customers pay.

## What this does for a revenue team

This build turns raw monthly customer signals into a readable health score, and ranks requested solutions by what they protect and what they grow. Customer success and product can decide which solutions to build, sell, verify or decline using health and contract revenue instead of request counts.

## In short

- Rule: six components (usage, usage trend, tickets, late invoices, executive contact, survey) make a 0 to 100 score. Green is 70 and above, amber 55 to 69, red under 55. Requests are ranked on a retention lens and an expansion lens, divided by effort.
- Boundary: nothing writes to a CRM and no code sets a request stage. A customer in its first 3 months gets no band ("too new to score"). There is no machine-learning model and no manual override.
- Decision for a team: the weights and band cut points, the build-now hurdles (priority 0.15, value 2.5, effort budget of 12 points) and who in product confirms release status.
- Result on the synthetic data: the red health band flagged all 15 churns or downgrades one month ahead, on an easy test.

## The workflow on one page

```mermaid
flowchart TD
  A["Monthly signals per customer"] --> B["Six components (0-100 each)"]
  B --> C["Weighted score and band: green / amber / red, or too new to score"]
  A --> D["Second opinion check for large accounts (usage fall)"]
  C --> E["At-risk list: open alerts first"]
  D --> E
  F["Requests with three scores and a stage"] --> G["Join health and contract revenue"]
  C --> W["Watch list: amber customers on no alert list"]
  C --> G
  D --> G
  G --> H["Retention lens and expansion lens"]
  H --> I["Roll up per solution, revenue counted once"]
  I --> J["Ranked lists and bubble chart"]
  J --> K{"Decision"}
  K -->|"build now or next"| L["Planned, not built: set stage to Committed"]
  K -->|"sell what is released"| M["Sales offers it to waiting customers"]
  K -->|"verify release status"| P["Product confirms whether it shipped"]
  K -->|"validate with the account owner"| N["Account owner confirms, then decides"]
  K -->|"decline"| O["Planned, not built: set stage to Declined"]
  K -->|"backlog"| Q["Stays in the tracker"]
  L -.-> R["Stage write-back to the CRM: planned, not built"]
  O -.-> R
```

## What it found

- Red flagged every churn or downgrade event one month ahead, on a backtest that is easier than real life. The signals are strong and clean by construction, so a real version should catch fewer and raise more false alarms.
- A simpler score (usage plus its trend) matched the full score at one month, caught more at two months, and fewer at three. The counts are 15 against 15 of 15 at one month, 14 against 12 of 14 at two, and 6 against 9 of 13 at three. The samples are very small, and the full score's counts at two and three months move with the cut points.
- Of 120 customers under contract, 74 are green, 6 amber, 15 red and 25 too new to score. The at-risk list has 16 customers, but only 10 are open alerts with a renewal still ahead.
- 36 of 99 red customer-months (36%) were followed by a churn or downgrade within three months.
- Only one of the three "build now" recommendations holds in every setting tested. It is Shift swap marketplace, which stays "build now" in all 12 sensitivity settings.
- Demand for one solution comes mostly from customers lost or at risk. For Offline mobile mode that share is 61%.

## Limits

- Synthetic data on an invented company. Nethbrook (B2B SaaS, EUR) has 131 customers, 955 customer-months and 220 solution requests. Behaviours were planted on purpose. The build claims no real-world result.
- Not connected to a CRM. Nothing writes stages back.
- Small samples. 15 churn or downgrade events (11 churned, 4 downgraded) and 16 renewals. One customer moves a rate by about 7 points.
- The band cut points were first 65/45 and were changed once, to 70/55, after the first results were seen. They are not a clean out-of-sample setting.
- The second opinion check for large accounts cannot be tested for false alarms on this data.
- The first analysis was written without consulting the answer file, which was in the repository throughout.

## In a real stack

Seat usage would come from product usage data (in BigQuery), tickets from the support desk, late invoices from the billing system, and executive contact and contract revenue from the CRM (HubSpot or Salesforce). Health score, band and top reasons would be company properties in the CRM, with solution requests as a custom object linked to companies, written by a monthly job. Customer success would own the score and product the ranked list, with revenue operations running the pipeline.

## Run it

```
python workflows/customer-health-and-solution-priority/run.py
python -m pytest workflows/customer-health-and-solution-priority -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code.
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result.
- [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md) and the [glossary](../../docs/GLOSSARY.md).
- [reports/HEALTH_REPORT.md](reports/HEALTH_REPORT.md), [reports/SOLUTION_PRIORITY.md](reports/SOLUTION_PRIORITY.md).
