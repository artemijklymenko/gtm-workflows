# Customer health score and solution request prioritiser

This build turns raw monthly customer signals into a transparent health score, and ranks requested solutions by what they protect and what they grow.
It shows how a CS and product team could decide which solutions to build, sell or decline, using health and contract revenue instead of request counts.
It runs on synthetic data and claims no real-world result.

## Status

- The data is synthetic. A fictional company (Nethbrook, B2B SaaS, EUR) has 131 customers, 955 customer-months and 220 solution requests. Behaviours were planted in the data on purpose.
- The build was done blind: the analysis was written and committed before the answer key was opened. `VALIDATION.md` compares the two and lists what was missed.
- It is not connected to a CRM. Section "CRM later" says how it would be.
- Samples are small: 15 churn or downgrade events and 16 renewals. Rates move 6 to 7 points per customer.

## Workflow

```mermaid
flowchart TD
  A[Monthly signals per customer] --> B[Six components, 0-100 each]
  B --> C[Weighted score and band]
  A --> D[Silent decline check]
  C --> E[At-risk list for CSMs]
  D --> E
  F[Requests with three scores and a stage] --> G[Join health and contract revenue]
  C --> G
  D --> G
  G --> H[Retention lens and expansion lens]
  H --> I[Roll up per solution, revenue counted once]
  I --> J[Ranked lists and bubble chart]
  J --> K{Decision}
  K -->|build now| L[Stage: Committed]
  K -->|sell what is built| M[Stage: Sold]
  K -->|decline| N[Stage: Declined]
```

## The health score

| Component | Weight | Scores 0 at | Scores 100 at |
|---|---|---|---|
| Usage share (active / bought seats) | 0.25 | 35% | 80% |
| Usage trend (3 month average, capped) | 0.20 | -15% | +5% |
| Tickets against the customer's own baseline | 0.15 | ratio 2.5 | ratio 1.0 |
| Invoice lateness (days) | 0.10 | 20 | 0 |
| Executive contact (days since) | 0.15 | 180 | 30 |
| Survey (0-10) | 0.15 | 4 | 9 |

Green is 70 and above, amber 55 to 69, red under 55. A component with no data is left out and the other weights are rescaled, so a missing survey is never read as good or bad. In the first 3 months of a contract usage is left out, because new customers ramp up from about 30% to about 75%. Each score keeps its six components, so a CSM can see why a customer is red.

A separate check, shown as the "second opinion for large accounts", covers the top quarter of customers by revenue (EUR 40,128 or more in 2026-11, worked out from the data each month): usage share over the last 3 months at least 12% below their own earlier average, with at least 6 months of history. It does not change the band. It flags 4 customers now and 1 of them (C0052) is not already red. False alarms cannot be measured on this data, and it will fire on rollouts that settle and on seasonal dips. The definition was changed after the independent review, with knowledge of the answer key.

## The priority formula

| Lens | Question | Formula (divided by effort 1-5) |
|---|---|---|
| Retention | Which requests protect revenue at risk? | ARR x risk weight x value to customer / 5 |
| Expansion | Which requests grow healthy revenue? | ARR x healthy weight x sqrt(value to customer x value to us) / 5 |

Risk weight: red 1.0, amber 0.4, green 0, silent decline at least 0.6. Healthy weight: green 1.0, amber 0.5, red 0. The two lenses use opposite weights, so health is not one multiplier: an at-risk customer's request can matter more, not less. Revenue is counted once per customer per solution. Totals across solutions are not additive: the per-solution revenue figures sum to EUR 14.4 million, but the 90 customers with live requests hold EUR 5.2 million.

## The two charts

![Health heatmap](reports/charts/health_heatmap.png)

Customers by month, coloured and lettered by band. The title states what this data shows, not a general rule.

![Solution bubbles](reports/charts/solution_bubbles.png)

One bubble per solution: effort across, value up, size is revenue behind it, colour is the share at risk. With whole-number scores, request-level dots would stack on the same grid points and hide the counts.

## Results from this run

- Health as of 2026-11-30: 120 customers under contract, 74 green, 6 amber, 15 red, 25 too new to score. The 15 red hold EUR 320,285 of EUR 5.66 million ARR (6%). Only 9 of the 15 are open alerts with a renewal still ahead; 4 already downgraded and 2 renewed and are red again.
- Backtest (band read before the event, no lookahead): red one month before for 15 of 15 events, two months before 12 of 14, three months before 9 of 13. First red came a median of 3 months ahead.
- Three-way comparison, matched on alert volume with no lookahead in the baselines (red one, two and three months before): composite 15, 12, 9 (of 15, 14, 13); usage share alone 14, 10, 3; usage share plus trend 15, 14, 6. The fairer baseline ties or beats the composite at one and two months. The composite's edge at three months is 3 customers (9 against 6). AUC is 0.95 (interval 0.93 to 0.98) for the composite and 0.94 (0.90 to 0.97) for usage plus trend; the difference interval, -0.001 to +0.036, includes zero. On this data the composite's value is earlier warning at three months, from late invoices and executive silence, on a very small sample. A team short on time could start with usage plus trend.
- False alarms: 1 of 16 renewed customers was red the month before renewal (4 of 16 amber or red).
- Recommended (first run after review fix 6; later fixes change this list): build now Offline mobile mode, Shift swap marketplace, Route optimisation (12 of 12 effort points). Next: Overtime and labour-law alerts. Backlog: ERP connector (just under the 0.15 hurdle), Custom branding themes (below the value hurdle). Sell what is built: Customer SMS notifications, Single sign-on. Verify release status: Payroll export, Skills and certification tracking, Multi-language mobile app, Custom report builder. Validate with the account owner (not declined): Fleet telematics, Time-off calendar sync, Booking portal. Decline: none.
- Reports: [HEALTH_REPORT.md](reports/HEALTH_REPORT.md) for a Head of CS, [SOLUTION_PRIORITY.md](reports/SOLUTION_PRIORITY.md) for a product and CS meeting.

## Design decisions and why

- Tickets are compared with the customer's own past. A 700-seat customer always logs more tickets than a 20-seat one.
- Missing data is dropped, not filled, and the other weights are rescaled. A neutral fill of 50 would pull good customers down and bad ones up. What is handled: a missing survey, no ticket baseline, a stale survey. What is not: a customer in its first 3 months, or with data for under 50% of the weight, is "too new to score". It gets no band, is left out of the band counts and is listed on its own with what is known so far. A customer past that point with a thin history is still scored on fewer components, so its band is less certain.
- Silent decline is a flag outside the score, so the score stays simple and the flag has its own false alarm cost.
- Two lenses, not one score, so retention and expansion are not mixed up.
- Build now needs a priority hurdle, a value hurdle and an effort budget, not a top-N cut. The value hurdle is a deliberate second gate: a cheap, low-value, popular request can score well on mix because effort divides the score. A sensitivity table shows that only Shift swap marketplace is build now under every setting tested (effort exponent, retention and expansion mix, budget).
- Band cut points were first 65/45 and were changed once, to 70/55, after the first results. They are not a clean out-of-sample setting. A sensitivity table in the health report shows what moves with them: the one-month result holds under every setting tested, the two and three month results do not.

## What broke, and how it was found

- New customers all looked unhealthy. A EUR 166k customer with two months of data came out red on the first at-risk list. Looking at the largest customers showed every one ramps from about 30% usage. Fix: the onboarding rule.
- The first baseline looked far too weak (AUC 0.74) because it lacked the onboarding rule. It was unfair. With the rule it scores 0.90. A second, fairer baseline (usage plus trend) then ties or beats the composite at one and two months.
- The first bubble chart had unreadable labels on overlapping bubbles. It now uses ids in the bubbles and a key.
- The top-5 "build now" rule put a solution with value score 2.0 and effort 1 fifth. Fix: the value floor.
- A first draft of the report claimed all churn fell on renewal dates. One of 15 did not (a month-to-month customer).
- From the validation: the silent decline flag never caught a customer that was not already red, and its EUR 50,000 floor was above the start of the top ARR quarter (EUR 40,128), so it missed one amber customer. The floor is left as built; changing it is a decision for the owner.
- From the validation: revenue at risk per solution ignores churned customers, so Offline mobile mode shows 20% at risk while 61% of its requests came from at-risk customers.

## What was cut

- A machine-learning churn model: 15 events are too few to train and test, and a CSM could not explain it.
- Sentiment analysis of request text: scores already exist, and free text adds noise.
- Per-segment weights: too few events per segment.
- Manual overrides of the score, so the score stays auditable.

## CRM later

A custom object for solution requests linked to companies, with the three scores, stage and date. Health score, band, flag and top reasons as company properties. A monthly job writes them. Reports: at-risk companies by CSM, requests by solution with revenue, stage funnel. No CRM calls are made here.

## How it is tested

- 61 pytest tests in `tests/`. Unit tests use tiny hand-made fixtures with hand-computed expected values for every component, the score, banding, missing survey handling, onboarding, silent decline, both priority lenses, the roll-up (including revenue counted once) and the recommendation.
- Backtest tests include a no-lookahead check: bad months after the scored month do not change the band.
- Regression tests pin headline numbers from the committed data.
- Unit tests use their own fixed config, so tuning `config.yaml` does not break hand-computed values.

## Validation

`data/PLANTED_PATTERNS.md` was read only after the build was committed. [VALIDATION.md](VALIDATION.md) lists what was found (signals before churn, solution demand, the low-value popular solution), what was partly found (quiet at-risk customers) and what was missed or understated.

## Run it yourself

```
pip install pyyaml matplotlib pytest
python customer-health-and-solution-priority/run.py
python -m pytest customer-health-and-solution-priority/tests -q
```

Every weight, threshold and band is in `config.yaml`. Files: `health_priority/` (loader, health, backtest, atrisk, priority, charts, reports, pipeline), `DESIGN.md`, `CHANGELOG.md`, `VALIDATION.md`, `reports/`.

Built with an AI coding assistant. The change log lists every change in order.
