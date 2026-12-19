# Data quality: state on 2026-11-30 and the 45-day trend

All data is synthetic and the company is invented. The three worlds below receive the same new records and edits each day. Nothing here is a real-world result.

## Score on the last day

Score = share of records with no open finding, in percent. Accounts: all. Contacts: all. Deals: open deals only. Overall = 0.3 accounts + 0.2 contacts + 0.5 deals. Possible-duplicate findings do not count.

| World | Overall, day 1 | Overall, day 45 | Accounts, day 45 | Contacts, day 45 | Deals, day 45 |
|---|---|---|---|---|---|
| A. No monitor | 72.38 | 59.65 | 60.12 | 89.99 | 47.22 |
| B. Automatic fixes only | 76.14 | 63.71 | 70.94 | 94.06 | 47.22 |
| C. Full monitor | 76.14 | 79.80 | 84.44 | 97.74 | 69.84 |

- Automatic fixes alone move the day-45 score by +4.06 points against no monitor.
- Owners acting on digests, and approved merges, add +16.09 points on top.
- Fixes that need a person: 235 owner edits applied and 31 merges applied. Automatic fixes applied: 188.

![Score over the 45 days](charts/score_over_time.png)

## Trend, every seventh day

| Day | A. No monitor | B. Fixes only | C. Full monitor |
|---|---|---|---|
| 2026-10-17 | 72.38 | 76.14 | 76.14 |
| 2026-10-24 | 71.36 | 75.32 | 85.88 |
| 2026-10-31 | 68.83 | 73.01 | 86.78 |
| 2026-11-07 | 61.07 | 64.68 | 77.13 |
| 2026-11-14 | 60.99 | 64.79 | 82.49 |
| 2026-11-21 | 60.06 | 64.10 | 81.09 |
| 2026-11-28 | 59.74 | 63.75 | 79.87 |
| 2026-11-30 | 59.65 | 63.71 | 79.80 |

The dip near day 22 is a planted event: one account executive leaves and their accounts and open deals stay with them until a manager reassigns.

## Open findings on the last day (full monitor)

| Rule | Severity | Open | What it breaks |
|---|---|---|---|
| ACC-OWNER-INACTIVE | high | 61 | buying-signal-routing: signals route to a person who no longer reads them; segment-coverage: coverage counts an owner who is gone |
| ACC-DUP-POSSIBLE | low | 55 | forecast-and-pipeline: a possible split of one customer |
| DEAL-OWNER-INACTIVE | critical | 25 | forecast-and-pipeline: nobody updates the deal, and quota attribution is wrong; buying-signal-routing: signals reach a person who is gone |
| DEAL-STALE | medium | 23 | forecast-and-pipeline: stale deals sit in Commit and Best Case |
| DEAL-CLOSE-DATE-PAST | high | 15 | forecast-and-pipeline: past close dates inflate this quarter |
| CON-PHONE-FORMAT | low | 11 | buying-signal-routing: phone follow-up fails |
| ACC-NAME-FORMAT | low | 10 | quote-approval-routing: quotes and order forms carry the name as typed |
| CON-NO-ACCOUNT | medium | 8 | buying-signal-routing: a signal on this person cannot be tied to an account; ai-account-scoring: engagement is missing from the account |
| ACC-CUSTOMER-NO-WON | medium | 7 | customer-health-and-solution-priority: a customer with no contract is scored for health; forecast-and-pipeline: expansion and new-business splits are wrong |
| CON-DUP-LIKELY | medium | 7 | buying-signal-routing: one person is contacted twice |
| CON-DUP-POSSIBLE | low | 7 | buying-signal-routing: one person may be contacted twice |
| CON-EMAIL-MALFORMED | medium | 6 | buying-signal-routing: outreach bounces; deal-to-invoice: an invoice contact with no deliverable address |
| DEAL-NO-NEXT-STEP | medium | 5 | forecast-and-pipeline: no basis for slippage review |
| ACC-DUP-LIKELY | high | 4 | forecast-and-pipeline: one customer is counted as two in pipeline coverage; ai-account-scoring: history is split, so both scores are weak |
| ACC-PHONE-FORMAT | low | 4 | buying-signal-routing: phone is a contact route for hot-signal follow-up |
| ACC-WON-NOT-CUSTOMER | medium | 4 | deal-to-invoice: billing set-up looks at the customer flag; customer-health-and-solution-priority: a paying customer is left out of health scoring |
| CON-DNC-IN-SEQUENCE | critical | 4 | buying-signal-routing: outreach goes to someone who opted out, a legal exposure |
| DEAL-NO-CLOSE-DATE | high | 4 | forecast-and-pipeline: the deal is left out of every period |
| ACC-COUNTRY-VARIANT | low | 3 | segment-coverage: territory and segment counts split one country into several |
| DEAL-AMOUNT-ABSURD | high | 3 | forecast-and-pipeline: one typing error swings the quarter; quote-approval-routing: wrong approval tier |
| DEAL-AMOUNT-ZERO | high | 3 | forecast-and-pipeline: pipeline is understated |
| DEAL-NO-AMOUNT | high | 3 | forecast-and-pipeline: the deal counts as zero in weighted pipeline; quote-approval-routing: approval tier cannot be chosen |
| ACC-INDUSTRY-VARIANT | low | 2 | ai-account-scoring: industry is a scoring input, so variants score as unknown; segment-coverage: accounts drop out of vertical counts |
| DEAL-NO-DECISION-MAKER | high | 2 | quote-approval-routing: no named approver on the buyer side; forecast-and-pipeline: Commit calls rest on an unnamed buyer |

![Open findings by rule on the last day](charts/findings_by_rule.png)

### What the open findings are waiting for

| Waiting for | Open findings |
|---|---|
| no owner action in the inputs | 197 |
| possible duplicate for review (no plan) | 62 |
| merge plan waiting for approval | 11 |
| owner fix is due but not yet seen in a digest or not yet due | 6 |

The digest cap is 12 lines per owner per day. Findings of one rule for one owner share a line once there are 8 of them. On the last day 93 open findings were outside the digest, and the mean over the run was 39.6 per day.

## How findings were closed

| Closed by | Findings |
|---|---|
| auto-fix | 188 |
| merge | 36 |
| other change | 10 |
| owner | 183 |

693 findings were opened in all. 379 were present on day 1 and 314 arrived later. 276 are open on day 45.

Age of the open findings on day 45: median 37 days, oldest 45 days.

## Duplicates and merges

- Account pairs flagged likely: 21. Possible or higher: 79.
- Merge plans written: 42. By status: applied 31, proposed 11.
- Merges applied: 31. Blocked by the post-merge check: 0. No plan was applied without an approved row.
