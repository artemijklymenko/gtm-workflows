# Validation against the answer key

The analysis was written without consulting `data/PLANTED_PATTERNS.md`. This cannot be proven from the git history, because the key was already in the repository when the build started. What can be checked: no code or config changed between the last pre-validation commit (ae7a601, "Add charts, generated reports, run command and regression tests") and the validation commit (241f7b5, which added only VALIDATION.md). Anything changed after that is listed under "Post-validation changes" below and in CHANGELOG.md. Sections 8 and 9 of the key are the relevant ones.

## Summary

| Planted pattern | Result |
|---|---|
| Signals move before churn or downgrade (usage, tickets, late invoices, executive contact, survey) | Found. All five signals show up in the backtest. |
| Churn only at renewal | Found, with one exception the key explains (month-to-month customer). |
| Quiet at-risk large customers | Partly found. Three of four candidates were caught by the composite score, not by the silent decline flag. The flag missed one because of an ARR floor set too high. |
| Solution wanted mostly by at-risk customers (Offline mobile mode) | Found in ranking, understated in the revenue-at-risk figure. |
| Popular, cheap, low-value solution (Custom branding themes) | Found and kept out of "build now". |
| Popular and rare solutions | Found. |

## Customer health signals before churn (key section 8)

Planted: usage falls to 40-55% of normal over the last 4 months, tickets rise 3.5 times in the last 3 months, 70% of the last 4 months late by 8-40 days, no executive contact for 5 months, survey about 5. Only customers renewing in the window can churn.

What the reports show. Of the 15 customers that churned or downgraded (the key counts 13 with at least five months of data), the composite was red the month before for 15 of 15, two months before for 12 of 14, three months before for 9 of 13. Components scoring under 50 out of 100 in the month before the event: executive contact 15 of 15, usage share 14 of 15, usage trend 14 of 15, late invoices 10 of 15, tickets 9 of 13 measurable, survey 9 of 12 answered. Three months before: late invoices 11 of 13, executive contact 9 of 13, survey 8 of 12, usage trend 6 of 13, usage share 2 of 13, tickets 1 of 11 measurable. So late invoices and executive silence move first and usage moves last, which matches the plant (usage falls in the last 4 months, executive contact stops 5 months out, lateness covers 4 months). This is also why the composite beats usage share alone at three months (69% against 46%).

Found: 14 of 15 events fell on the contract anniversary. The exception, C0024, is a month-to-month customer, which the key lists as able to churn at any time.

Missed or weaker than it looks:
- The ticket spike (x3.5 in the last 3 months) barely shows at three months (1 of 11), because the tickets component compares 2 recent months with all earlier months and short histories have no baseline.
- The false alarm rate of 6% (1 of 16 renewed customers red the month before renewal) is flattering. The key says about 7% of loud at-risk customers survive renewal, so some "wrong" reds may be correctly red. C0003 and C0007 were red or amber before they renewed and are red again now.
- The key counts 14 renewed customers; this build counts 16 (a different definition of renewed). Rates differ by a few points for that reason.

## The quiet at-risk customers (key section 8)

Planted: 6 customers from the top quarter by ARR, renewing within 150 days after the window, at least 270 days of history; usage falls to 62-75% of normal over 6 months; tickets x0.8; little lateness; survey near 7.4; only a kick-off executive contact. The key's own simple search finds 3 of the 6.

What the reports show. The top quarter by ARR starts at EUR 40,128. Eight active customers at or above that ARR renew by 2027-04-29. Four of them show a clear usage fall in the data: C0003 (peak 73% to 41%), C0007 (55% to 32%), C0045 (70% to 45%) and C0052 (79% to 53%). The composite put three of them in red and one (C0052) in amber in November 2026. Silent decline flagged only C0007, and C0007 was already red.

Misses and why:
- The silent decline flag never fired on a customer who was not already red. Over the whole data it fired for three customers (C0007, C0017, C0018), all red in the flagged months. In this data the composite did the work, because a quiet customer's low and falling usage, plus an executive contact gap, was enough to score red. The flag added a reason line, not a catch.
- The ARR floor of EUR 50,000 was set from the design page without looking at the ARR spread. The top quarter starts at EUR 40,128, so C0003 (45,058), C0045 (40,128) and C0052 (44,939) were below the floor. C0052 is the one case that only the flag would have caught: amber from August to November, never red. Run as an experiment with a floor of EUR 40,000 (not committed, config unchanged), the flag also fires for C0003, C0045 and C0052, and for no customer that was green. The floor is a decision for Artem.
- The key says 6 customers were planted and this analysis can name at most 4 candidates. The other planted customers, if they match the key's criteria, either had too little history in the 12-month window or did not fall far enough to be seen. The hidden profiles are not available to check this.
- The false alarm cost of the flag could not be measured: no renewed large customer was flagged.

## Solution demand (key section 9)

Planted: Payroll export most popular (37 requests from 31 customers, EUR 2.7 million booked ARR), Route optimisation next (29). Four solutions with 3 or 4 customers. Offline mobile mode skewed to at-risk customers (61% of its requests against 20% overall). Custom branding themes cheap (effort 1), low value (average value to us 1.4), 16 requests.

What the reports show:
- Request counts in the data match: Payroll export 37 from 31 customers (EUR 2,710,872 booked ARR), Route optimisation 29. The report shows 33 live requests from 27 customers for Payroll export, because it leaves out churned customers, Declined and Sold requests. The ranking puts Payroll export first on the expansion lens and first on the mix.
- The four thin solutions (booking portal, fleet telematics, ERP connector, time-off sync, 3 or 4 customers each) are the four lowest on the mix and are marked Decline. Whether declining them is right is not something the key says; the fleet and ERP requests come from large customers (EUR 340k and EUR 268k behind them), so this is a judgement call to confirm.
- Offline mobile mode: using the key's definition of at-risk (churned, downgraded, or usage fall over 10 points), 11 of its 18 requests (61%) come from at-risk customers against 19.5% of all requests, which matches the key. In the reports it is first on the retention lens and has the highest at-risk revenue share (20%, against 8% or less for every other solution) and is marked Build now.
- Understated: the 20% figure is lower than the 61% because the report leaves out requests from churned customers, and six of the 19 requests from churned customers are for Offline mobile mode. The revenue at risk is measured on current customers only. The ranking is right, but the report's at-risk share undersells how lopsided the demand is. Showing "requests from customers who already left" per solution would fix this; it is not built.
- Custom branding themes: 16 requests in the data, average value to us 1.4, effort 1. The report marks it Backlog with a value floor, and not Build now. Without the floor (added during the build, before the key was read) the effort divisor would have put it fifth for building.

## Post-validation changes
One change was made with knowledge of the answer key: the silent decline flag now applies to the top quarter of customers under contract by revenue (EUR 40,128 or more in 2026-11) instead of a typed EUR 50,000 floor. The reason is that the design's wording was "high-revenue customers", and the typed figure was never derived from the data. This is the change the key pointed at (C0003, C0045 and C0052 sat below the old floor), so it is not a blind result. The change log lists it as a post-validation change (entry R9).

The other changes after this file came from an independent review of the finished build, not from the answer key. They are entries R1 to R13 in CHANGELOG.md. Two statements above describe the build as it stood at validation time and are kept as written: the flag floor of EUR 50,000 and the report's "red 16 of 120" counts, which changed in later fixes.
