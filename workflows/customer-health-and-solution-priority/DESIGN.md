# Design: customer health score and solution request prioritiser

First written before any code. It was edited later: every later change is listed, with its date, in section 11 (Amendments). The text below is the current wording. Every number below lives in `config.yaml` once built.

## 1. The problem in three lines
- Customer Success sees churn late, because risk is spread over usage, tickets, invoices, contacts and surveys that nobody reads together.
- Requests for new solutions are logged by CSMs with a 1-5 score or two, but nobody ranks them against who is asking and how healthy that customer is.
- This build scores health from raw monthly signals in a way a CSM can read, and ranks requested solutions for two questions: what keeps revenue, and what grows it.

## 2. The workflow
```mermaid
flowchart TD
  A["Monthly signals per customer"] --> B["Six health components (0-100 each)"]
  B --> C["Weighted score and band: green / amber / red, or too new to score"]
  A --> D["Second opinion check for large accounts (usage fall)"]
  C --> E["At-risk list for CSMs: open alerts first"]
  D --> E
  F["Requests logged with value to customer, value to the company, effort, stage"] --> G["Join customer health and contract revenue"]
  C --> W["Watch list: amber customers on no alert list"]
  C --> G
  D --> G
  G --> H["Request priority: retention lens and expansion lens"]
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

## 3. Health score design
Each component is scaled to 0 (bad) to 100 (good) with a straight line between a "bad" and a "good" point.

| Component | Measured as | 0 at | 100 at | Weight |
|---|---|---|---|---|
| Usage share | active seats / seats bought, latest month | 35% | 80% | 0.25 |
| Usage trend | average of the last 3 monthly trend values, each capped at +/-15% | -15% | +5% | 0.20 |
| Tickets vs own baseline | (recent 2 months avg + 1) / (earlier months avg + 1) | ratio 2.5 | ratio 1.0 | 0.15 |
| Invoice lateness | average days late, latest month | 20 days | 0 days | 0.10 |
| Executive contact | days from last contact to month end | 180 days | 30 days | 0.15 |
| Survey | latest answer in the last 6 months, 0-10 | 4 | 9 | 0.15 |

Tickets are compared with the customer's own past, not with other customers, because a 700-seat customer always logs more tickets than a 20-seat one. The "+1" stops one extra ticket from a quiet customer looking like a spike. At least 3 earlier months are needed for a baseline.

Bands: green at 70 and above, amber from 55 to under 70, red under 55. The cut points were first 65 / 45 and were changed once to 70 / 55 after the first results had been seen, so they are not a clean out-of-sample setting. With 70 / 55, 14.7% of customer-months that have a band are red (99 of 673, about one in seven) and 10.4% of all 955 customer-months. The health report has a sensitivity table (60 / 40 to 75 / 60).

A clean procedure would be one of two. (a) Fix the cut points in advance from a stated rule, for example the number of red accounts one CSM can work at a time. (b) Calibrate on the first half of the data window and test on the second half. Neither was done here.

Onboarding: new customers ramp up (usage share starts near 30% and reaches about 75% over three to four months). In the first 3 months after contract start the usage share and trend components are left out, and the silent decline check only uses months after the ramp. This rule was added after looking at the data (see CHANGELOG).

Too new to score: a customer inside the onboarding window, or with data for under 50% of the total weight (`too_new.min_weight_available`), gets no band. It is left out of the band counts and the heatmap colours, and listed on its own with what is known so far. In the priority lenses it counts with retention weight 0 and expansion weight 0.5. This was added after the review found that one late invoice could turn a large new customer from 100 to red.

Missing data: a component with no data is left out and the remaining weights are rescaled to add up to 1. It is not filled with 50, because 50 would pull a good customer down and a bad one up. This covers the survey (only 4 months a year, only if answered), short histories (no ticket baseline, no trend) and a survey older than 6 months. Each score carries a confidence figure: the share of the weight that was available. A non-answer is not scored. It is shown, so a CSM sees "no survey".

## 4. The hard case: quiet decline
A large customer, usage sliding a little each month, no tickets, no late invoices, decent survey. Every component except usage looks fine and usage moves slowly, so the composite stays amber or green. Fix: a separate check, not part of the score, shown in reports as the "second opinion for large accounts". A large account is one in the top quarter of customers under contract by current revenue, worked out from the data each month (no typed amount). A downgraded customer is judged on its lower revenue. For large accounts with at least 6 months of post-onboarding history, compare the average usage share of the last 3 months with the average of all earlier months. A fall of 12% or more (relative) raises the flag. The flag does not change the band. It puts the customer on the at-risk list with the reason. Cost: it will fire on seasonal dips and on customers who rolled out seats and then settled, and false alarms cannot be measured on this data.

The first build used a typed floor of EUR 50,000 instead of the top quarter. That floor was changed after the independent review (see Amendments).

Amber customers are not alerts and would appear only in the heatmap, so the health report has a short watch list after the open alerts: amber, scored (not too new), renewal ahead, not already on the at-risk list, sorted by revenue, with the reasons for amber.

## 5. Priority design
Per request, per lens. Value on a 1-5 scale is divided by 5. Revenue is the customer's current ARR.

- Retention lens: ARR x risk weight x (value to customer / 5). Risk weight: red 1.0, amber 0.4, green 0.0, silent decline at least 0.6.
- Expansion lens: ARR x healthy weight x sqrt(value to customer x value to the company) / 5. Healthy weight: green 1.0, amber 0.5, red 0.0.
- Both are divided by effort (1-5). Requests at a stage that is not live (Declined, Sold), requests from churned customers and requests from customers that already have the solution (their own request is Built or Sold) are out of the ranking. Each left-out request is counted once, under the first reason that applies, in that order, so the counts add up to all requests and match the stage chart. Requests from churned customers are shown beside it as win-back evidence.

Health does not multiply the score as one number, because an at-risk customer's request can matter more, not less. That is why the two lenses use opposite weights: the retention lens grows with risk, the expansion lens shrinks with it. Keeping them apart stops a red customer's request from being ranked down as "low health".

Revenue is counted once per customer per solution, even if the customer logged the request twice. A customer asking for three solutions counts in all three. Totals across solutions are therefore not additive, and the report says so.

Roll-up per solution: customers asking, requests, revenue behind it, revenue at risk (red or silent decline), averages of the three scores, stage mix, both lens scores. The recommended order mixes the two lenses (retention 0.5, expansion 0.5, each scaled to the best solution = 1).

A solution counts as released only if at least 2 requests for it are at stage Built (`min_built_requests`). Sold (a signed order) never counts, because an order does not mean it shipped. Exactly one Built request means "verify release status". Customers whose own request is already Built or Sold are not still waiting: they are removed from the demand scores and shown as "already have it". Rule: released means "sell what is already built"; an unbuilt solution is "build now" only if it clears a priority hurdle on the mix (0.15), clears a value hurdle (value score 2.5, a deliberate second gate) and fits an effort budget (12 effort points, taken in mix order and stopping at the first that does not fit); those that clear both hurdles but not the budget are "next"; scaled mix under 0.10 means "decline", except that a solution is never declined automatically when a request for it is Committed, when a requesting customer holds 100,000 EUR or more, or when its mix is within 0.05 of the decline line; those are labelled "validate with the account owner"; the rest is "backlog".

## 6. The chart problem and the fix
Scores are whole numbers 1-5 and effort is one value per solution, so request-level points sit on a grid and hide how many requests are behind each one. Fix: one bubble per solution. x = effort (1-5, with a small fixed offset per solution so equal efforts do not overlap), y = ARR-weighted value score (average of value to customer and value to the company, 1-5), size = revenue behind the solution, colour = share of that revenue at risk, plus a label and a marker shape for the top share group. Request-level view: a grid showing the count of requests per cell instead of points.

## 7. What breaks first and how it would be found
- Scores entered by different people mean different things: compare average scores per CSM; a CSM whose average is far from the rest is a calibration issue.
- Stale health inputs: the latest month per customer must be the as-of month; a check lists customers where it is not.
- Revenue double counting: a test pins "counted once per customer per solution".
- A popular, low-value request crowding the list: request count is not in the formula; the report shows count beside the score so a reader can see the difference.
- Survey non-response bias: unhappy customers may not reply. Report the answer rate and the score gap between answered and missing months.
- Short history: confidence figure; backtest shows how many events had no history.
- Churned customers with open requests: excluded from ranking and listed.

## 8. What was cut
- A machine-learning churn model: 131 customers and 15 churn or downgrade events (11 churned, 4 downgraded) are too few to train and test one, and a CSM could not explain it.
- Sentiment analysis of request text: scores are already given; free text adds noise.
- Per-segment weights: not enough events per segment.
- Changing the score by hand: no overrides, so the score stays auditable.

## 9. How this maps into the CRM later
A custom object "Solution request" linked to the company, with three score properties, stage and request date. On the company: health score, band, silent decline flag, top reasons, as-of month. A monthly job writes the company properties. Reports: at-risk companies by CSM, requests by solution with revenue, stage chart.

## 10. Open decisions (owner to confirm)
- Component weights and the 70 / 55 band cut points. Choose a clean procedure (rule fixed in advance, or calibrate on the first half and test on the second) and re-run.
- Too new to score: the 50% weight-available threshold, and the 3-month onboarding window. Also how a too-new customer's requests count in the lenses (now retention 0, expansion 0.5).
- The silent decline rule (second opinion for large accounts): large = top quarter of customers under contract by revenue, worked out each month; 12% fall; 6 months of post-onboarding history. The top quarter was chosen after the answer key was known. Is a quarter the right share?
- Both lens formulas, risk and healthy weights, and dividing by effort.
- Bubble size = revenue behind it; colour = share at risk.
- Stage meanings: Open (logged), Qualified (value and effort scored, customer confirmed), Committed (build decision taken), Built (shipped), Sold (a customer has bought it), Declined (decision not to build). Built needs a release; Sold needs a signed order.
- Build now rule: priority hurdle 0.15, value hurdle 2.5 and effort budget 12 points are typed choices. The report shows how the list moves with the effort exponent, the retention and expansion mix and the budget; only Shift swap marketplace holds in every setting tested.
- Auto-decline exceptions: a Committed request, a requesting customer at or above 100,000 EUR, or a mix within 0.05 of the decline line each turn "decline" into "validate with the account owner". Are the 100,000 EUR and 0.05 right?
- The built rule: a solution is released only with at least 2 requests at Built, and Sold never counts. Is 2 the right number, and who in product can confirm release status for the four solutions now marked "verify release status"?

## 11. Amendments
This page was first written before any code. It was edited later. Each later change is listed here, with its date. The sections above show the current wording.

- 2026-11-30 (during the build, commit b516874): band cut points changed from 65 / 45 to 70 / 55 after the first scores had been looked at, and the sentence about "one in six" red changed to "one in seven". Later corrected in review fix 4.
- 2026-11-30 (during the build, commit df2ff47): onboarding rule added (usage share and trend left out in the first 3 months) after a EUR 166k new customer came out red.
- 2026-11-30 (review fix 1): the backtest is described as an easy case. Alert volume is reported next to the hit rate.
- 2026-11-30 (review fix 2): the at-risk list has a status column (open, already downgraded, renewed and red again) and leads with open alerts.
- 2026-11-30 (review fix 3): new state "too new to score". A customer inside the onboarding window, or with data for under 50% of the weight, gets no band. In the priority lenses it carries retention weight 0 and expansion weight 0.5. Section 3 now describes the state.
- 2026-11-30 (review fix 4): the claim that cut points were set without reference to outcomes was removed. The text now says they were changed once after first results. Added a clean procedure to section 3 and a sensitivity table to the report. "About one in seven red" now states the measured shares.
- 2026-11-30 (review fix 5): the backtest compares three methods (composite, usage alone, usage plus trend) with baseline cut points computed only from months up to the month scored, and an AUC with a bootstrap interval. The "Yes" on whether the composite earns its complexity was replaced by what the numbers support.
- 2026-11-30 (review fix 6): the built rule changed from "any request Built or Sold" to "at least 2 requests at Built, Sold never counts"; a single Built request means "verify release status"; customers that already have the solution are removed from waiting and demand.
- 2026-11-30 (review fix 7): never auto-decline in three cases (Committed request, large requesting customer, close to the line); these are labelled "validate with the account owner".
- 2026-11-30 (review fix 8): "build top 5" was replaced by a priority hurdle, a value hurdle and an effort budget. Solutions that clear the hurdles but not the budget are "next". A sensitivity table was added to the solution report.
- 2026-11-30 (review fix 9, post-validation): the silent decline check now applies to the top quarter of customers by revenue instead of a typed EUR 50,000 floor, because the design said "high-revenue customers". It is labelled "second opinion for large accounts".
- 2026-11-30 (review fix 13): header corrected to say the page was edited later; "11 churn events" corrected to 15 events (11 churned, 4 downgraded); mermaid labels quoted; the Decisions list rewritten.
- 2026-11-30 (consistency pass, R14): diagram fixed (validate is not a decline; stage write-back marked planned, not built); Sold added to the stages left out of the demand scores; left-out requests counted once in a fixed order; large account uses current revenue; watch list added; notes/VALIDATION.md generated by `run.py`.
