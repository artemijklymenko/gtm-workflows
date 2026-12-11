# Early warning check

The early warning flags a customer whose lateness is rising: at least 4 settled invoices, a slope of at least 2.0 days per invoice and a latest lateness of at least 7 days. A second flag fires when an open invoice is already 14 days later than the worst of the customer's last 3. Flags are checked every Monday of the window. The answer key (the planted payer behaviour) and the churn data are used here only to score the flags. The pipeline never reads them. The data is synthetic.

| Measure | Count |
|---|---:|
| Customers flagged at some point | 10 |
| Planted deteriorating payers | 6 |
| Planted deteriorating payers flagged | 4 |
| Customers that churned or downgraded | 15 |
| Of those, with at least 4 invoices (enough history to see a trend) | 6 |
| Churned or downgraded customers flagged at any time | 3 |
| Flagged at least 30 days before the churn or downgrade date | 2 |
| Flagged only on or after the churn or downgrade date | 0 |
| False alarms (flagged, not planted deteriorating, no churn or downgrade) | 6 |

## Reading it

- Planted deteriorating payers: 4 of 6 flagged. Missed: C0002 (13 invoices), C0031 (5 invoices).
- Of the 15 customers that churned or downgraded, 2 were flagged at least 30 days ahead. 9 of the 15 had too few invoices for a trend to exist, so no lateness rule could flag them.
- Flags that came before a churn or downgrade: 2 of 10 flagged customers. False alarms: 6 of 10.
- False alarms by planted behaviour: early 1, typical 4, typical, partial payer 1.
- Steady late payers flagged: 0 of 21 chronic late payers. A rule that flags a steady late payer is wrong, because their lateness is not rising.
- Late payment warns of some churn and misses the rest. The generator plants deterioration with 70% probability for customers who churn, downgrade or show late invoices in their health data and 6% for the rest, so this check is partly circular. It shows the rule can find planted deterioration, not how often real churners pay later first.
