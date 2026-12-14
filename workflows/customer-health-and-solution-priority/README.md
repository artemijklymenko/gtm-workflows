# Customer health score and solution request prioritiser

## What this does for a revenue team

This build turns raw monthly customer signals into a readable health score, and ranks requested solutions by what they protect and what they grow. It shows how a CS and product team could decide which solutions to build, sell, verify or decline, using health and contract revenue instead of request counts.

The health score is meant for customer success managers and a Head of CS, and the ranked solution list for a product and CS meeting.

## Limits

- **Synthetic data on an invented company.** Nethbrook (B2B SaaS, EUR) has 131 customers, 955 customer-months and 220 solution requests. Behaviours were planted in the data on purpose. The build claims no real-world result.
- **Not connected to a CRM.** Nothing writes stages back.
- **Small samples.** 15 churn or downgrade events (11 churned, 4 downgraded) and 16 renewals. One customer moves a rate by about 7 points.
- The first analysis was written without consulting the answer file, but that cannot be proven from the git history, because the file was in the repository throughout. See [VALIDATION.md](notes/VALIDATION.md).
- Terms are explained in the [glossary](../../docs/GLOSSARY.md).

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

- **Red flagged every churn or downgrade event one month ahead, on a backtest that is easier than real life.** The signals are strong and clean by construction, so a real version should catch fewer and raise more false alarms.
- **On this data a simpler score (usage plus its trend) matched the full score at one month, caught more at two months, and fewer at three.** The counts are 15 against 15 of 15 at one month, 14 against 12 of 14 at two, and 6 against 9 of 13 at three. The samples are very small. The full score's two-month and three-month counts also move with where the red and amber cut points are set (from 8 to 14 of 14 at two months and from 2 to 10 of 13 at three, across the four settings tested), and those cut points were moved after the first results were seen.
- **The at-risk list separates customers where action is still possible from history.** Of 16 at-risk customers, only 10 are open alerts with a renewal still ahead. The rest already renewed and are red again, or already downgraded.
- **Only one of the three "build now" recommendations holds in every setting tested.** It is Shift swap marketplace, which stays "build now" in all 12 sensitivity settings.
- **Demand for one solution comes mostly from customers lost or at risk.** For Offline mobile mode that share is 61%.

An independent review found problems after the first version. They were fixed one at a time, and [CHANGELOG.md](notes/CHANGELOG.md) has the before and after numbers for each. The answer-key comparison is in [VALIDATION.md](notes/VALIDATION.md), with the top-level context under [What this is and is not](../../README.md#what-this-is-and-is-not).

The full numbers are in [reports/HEALTH_REPORT.md](reports/HEALTH_REPORT.md) and [reports/SOLUTION_PRIORITY.md](reports/SOLUTION_PRIORITY.md), and under "Results from this run" below.

## The health score

| Component | Weight | Scores 0 at | Scores 100 at |
|---|---|---|---|
| Usage share (active / bought seats) | 0.25 | 35% | 80% |
| Usage trend (3 month average, capped) | 0.20 | -15% | +5% |
| Tickets against the customer's own baseline | 0.15 | ratio 2.5 | ratio 1.0 |
| Invoice lateness (days) | 0.10 | 20 | 0 |
| Executive contact (days since) | 0.15 | 180 | 30 |
| Survey (0-10) | 0.15 | 4 | 9 |

Green is 70 and above, amber 55 to 69, red under 55. Each score keeps its six components, so a CSM can see why a customer is red.

The band cut points were first 65/45 and were changed once, to 70/55, after the first results were seen. They are not a clean out-of-sample setting. A table in the health report shows what moves when they move.

Missing data is left out and the other weights are rescaled. A fill of 50 would pull good customers down and bad ones up. What is handled: a missing survey, no ticket baseline, a stale survey. What is not: a customer in its first 3 months, or with data for under 50% of the weight, is "too new to score". It gets no band, is left out of band counts and heatmap colours, and is listed on its own with what is known so far. A customer past that point with a thin history is still scored on fewer components, so its band is less certain.

The "second opinion for large accounts" is a separate check, not part of the score. A large account is in the top quarter of customers under contract by current revenue (the same revenue the at-risk list and the lenses use), worked out from the data each month (EUR 40,128 or more in 2026-11).

It is flagged when usage share over the last 3 months is at least 12% below its own earlier average, with 6 months of history. It does not change the band. It flags 4 customers now and one of them, C0052, is not already red. False alarms cannot be measured on this data. It will fire on rollouts that settle and on seasonal dips. Its definition was changed after the review, with knowledge of the answer key (see `notes/CHANGELOG.md`, R9).

## The priority rule

| Lens | Question | Formula (divided by effort 1-5) |
|---|---|---|
| Retention | Which requests protect revenue at risk? | ARR (annual recurring revenue) x risk weight x value to customer / 5 |
| Expansion | Which requests grow healthy revenue? | ARR x healthy weight x sqrt(value to customer x value to the company) / 5 |

Risk weight: red 1.0, amber 0.4, green 0, second opinion at least 0.6. Healthy weight: green 1.0, amber 0.5, red 0. A too-new customer counts 0 on retention and 0.5 on expansion. The lenses use opposite weights, so an at-risk customer's request can matter more, not less.

Revenue is counted once per customer per solution. It does not add up across solutions.

- Released: at least 2 requests at stage Built. Sold never counts, because a signed order does not mean it shipped. Exactly one Built request gives "verify release status".
- Customers whose own request is Built or Sold are not still waiting. They are shown as "already have it".
- Build now: mix at least 0.15, value score at least 2.5 (a deliberate second gate), and inside an effort budget of 12 points, taken in mix order. Clears both hurdles but not the budget: "next".
- Never declined automatically when a request is Committed, a requesting customer holds EUR 100,000 or more, or the mix is within 0.05 of the decline line. These are labelled "validate with the account owner".

## The charts

![Health heatmap](reports/charts/health_heatmap.png)

Customers by month. The title states what this data shows. N cells are too new to score.

![Solution bubbles](reports/charts/solution_bubbles.png)

One bubble per solution: effort across, value up, size is revenue behind it, colour is the share at risk. Request-level dots would stack on the same grid points.

## Results from this run

- Health as of 2026-11-30: 120 customers under contract. 74 green, 6 amber, 15 red, 25 too new to score. The at-risk list has 16 customers holding EUR 365,224 of EUR 5.66 million ARR. Only 10 are open alerts with a renewal still ahead (EUR 233,465). 2 renewed and are red again, 4 already downgraded. A watch list shows the 5 other amber customers (EUR 165,076) that are on no alert list.
- Three-way comparison, red one, two and three months before an event, with baselines matched on alert volume and no lookahead: composite 15 of 15, 12 of 14, 9 of 13. Usage alone 14, 10, 3. Usage plus trend 15, 14, 6.
- Usage plus trend ties or beats the composite at one and two months. The composite's edge at three months is 3 customers. AUC (a score from 0.5, no better than chance, to 1, perfect separation of event customers from the rest) is 0.95 (0.93 to 0.98) for the composite and 0.94 (0.90 to 0.97) for usage plus trend. The difference, -0.001 to +0.036, includes zero. On this data the composite's value is earlier warning at three months from late invoices and executive silence, on a very small sample. A team short on time could start with usage plus trend.
- Alert volume: 8.2 red customers a month and 2.6 new reds a month on average. 26 customers were ever red: 15 ended in a churn or downgrade, 2 renewed, 9 are still open. 36 of 99 red customer-months (36%) were followed by a churn or downgrade within three months.
- False alarms: 1 of 15 renewed customers was red the month before renewal.
- Why this is easier than real life: signals are strong and clean by construction. One month before an event, event scores are 9 to 37 and renewed scores 53 to 91, with no overlap. The renewed group is 16 customers and is a survivor group, because customers whose renewal falls after the window are not in it. A real version should catch fewer and raise more false alarms.
- Cut points, events red at 1, 2, 3 months: 60/40 gives 15, 8, 2; 65/45 gives 15, 8, 6; 70/55 gives 15, 12, 9; 75/60 gives 15, 14, 10. The one-month result holds under every setting. The two and three month results move.
- Build now: Offline mobile mode, Shift swap marketplace, Route optimisation. Next: Overtime and labour-law alerts. Only Shift swap marketplace is build now in all 12 sensitivity settings. Sell what is released: Customer SMS notifications, Single sign-on. Verify release status: Payroll export, Skills and certification tracking, Multi-language mobile app, Custom report builder. Validate with the account owner: Fleet telematics, Time-off calendar sync, Booking portal. Backlog: ERP connector, Custom branding themes. Decline: none.
- Offline mobile mode: 6 of its 18 requests came from 5 churned customers (EUR 224,575 booked ARR), and 61% came from customers lost or at risk.
- Requests: 170 of 220 are ranked. Each of the other 50 is counted once in a fixed order: Declined 15, Sold 6, churned customer 16, already has it 13.
- Reports: [HEALTH_REPORT.md](reports/HEALTH_REPORT.md) for a Head of CS, [SOLUTION_PRIORITY.md](reports/SOLUTION_PRIORITY.md) for a product and CS meeting.

## What breaks, and how it was found

- New customers looked unhealthy. A EUR 166k customer with two months of data came out red. Every new customer ramps from about 30% usage. Fix: the onboarding rule. The review found a second form of the problem: one late invoice could swing a large new customer from 100 to red. Fix: "too new to score".
- The first baseline was unfair. It lacked the onboarding rule and scored AUC 0.74. Its cut points also used all months. A fair baseline (usage plus trend, no lookahead) ties or beats the composite at one and two months.
- A cheap, popular, low-value request reached "build now". Custom branding themes came fifth because dividing by effort 1 lifts it. Fix: a value hurdle. The top-5 rule was later replaced by hurdles and a budget.
- The reviewer found the cut points had been moved from 65/45 to 70/55 after first results, and that 70/55 scores well among nearby settings. The claim that they were set without reference to outcomes could not be verified. It was removed.
- Three of six "sell what is built" calls rested on a single Built request (four, counting Payroll export, which also had a Sold request). Sold never meant shipped. Fix: the release rule.
- A solution with a Committed request was marked decline (Booking portal). Two others had large requesting customers. Fix: never decline automatically in those cases.
- The silent decline flag caught nobody the score had not already caught. Its typed EUR 50,000 floor sat above the start of the top revenue quarter. Fix: the top quarter, made after the answer key was known.
- Revenue at risk ignored customers who had already left, which hid how lopsided the demand for Offline mobile mode was. Fix: columns for requests and booked revenue from churned customers.
- A first draft of the report claimed all churn fell on renewal dates. One of 15 did not (a month-to-month customer). The report now computes the count.
- A request from a customer with no health result for the current month crashed the run. Now the request stays in the ranking with the weights used for a customer too new to score, and the priority report lists such customers under "What is left out".

## What was cut

- A machine-learning churn model: 15 events are too few to train and test, and a CSM could not explain it.
- Sentiment analysis of request text: scores already exist, and free text adds noise.
- Per-segment weights: too few events per segment.
- Manual overrides of the score, so the score stays auditable.

## CRM later

Nothing writes back to a CRM today, and no code sets a request stage. The decision outcomes in the workflow diagram are a plan.

A custom object for solution requests linked to companies, with the three scores, stage and date. Health score, band, flag and top reasons as company properties. A monthly job writes them. Reports: at-risk companies by CSM, requests by solution with revenue. No CRM calls are made here.

## How it is tested

- 110 pytest tests in `tests/`. Unit tests use tiny hand-made fixtures with hand-computed values for every component, the score, banding, too-new customers, onboarding, the second opinion, both lenses, the release rule, the decline guards, the budget, the baselines and the at-risk statuses.
- No-lookahead checks: later rows do not change a score, and later months do not change a baseline band.
- Regression tests pin headline numbers from the committed data and check that the reports keep the sections the review asked for.
- Unit tests use their own fixed config, so tuning `config.yaml` keeps them passing. Three regression tests pin headline numbers from the committed data (health bands and at-risk counts, backtest hits and AUC, priority actions) and fail on any weight or threshold change, by design. When a setting is changed on purpose, those pins and the numbers in the documents are updated on purpose too.

## Validation

[VALIDATION.md](notes/VALIDATION.md) compares the build with the planted patterns: what was found, what was partly found and what was missed. `run.py` writes it, so its numbers follow the current run. One change was made after it with knowledge of the key.

## Run it yourself

```
pip install -r workflows/customer-health-and-solution-priority/requirements.txt
python workflows/customer-health-and-solution-priority/run.py
python -m pytest workflows/customer-health-and-solution-priority -q
```

Every weight, threshold and hurdle is in `config.yaml`. Files: `health_priority/` (loader, health, backtest, atrisk, priority, charts, reports, validation, pipeline), `DESIGN.md` with its decisions for the owner, `notes/CHANGELOG.md`, `notes/VALIDATION.md`, `reports/`.
