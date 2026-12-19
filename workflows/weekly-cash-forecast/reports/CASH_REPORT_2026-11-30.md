# Cash report for Monday 2026-11-30

Collections forecast for the next 13 weeks, from 2026-11-30. It uses only rows dated before this Monday. Method C (own lateness plus trend), chosen because it has the lowest error over four weeks in the backtest. This is a collections forecast: cash from invoices and contracts. It has no costs, payroll or tax.

## The number

- Next 4 weeks: **€1,224,770**. On past Mondays this method was out by 25% over four weeks and ran 20% high. Read it with that range.
- Next 13 weeks: **€1,807,542**. The 13-week record is 21% error, 21% low (see BACKTEST.md).
- Of the 13-week figure, €51,460 is invoiced cash at risk, counted at 50% of its value.
- Last Monday's 13-week forecast was €1,879,878. The change is -€72,336. The bridge below shows why.

## Expected cash by week

| Week | Starts | Invoiced, expected | Invoiced, at risk | Scheduled, not yet invoiced | Renewals, weighted | Total | Cumulative |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 2026-11-30 | 114,149 | 0 | 0 | 0 | 114,149 | 114,149 |
| 2 | 2026-12-07 | 133,520 | 0 | 0 | 0 | 133,520 | 247,668 |
| 3 | 2026-12-14 | 508,126 | 0 | 0 | 0 | 508,126 | 755,794 |
| 4 | 2026-12-21 | 456,197 | 0 | 12,778 | 0 | 468,976 | 1,224,770 |
| 5 | 2026-12-28 | 95,446 | 51,460 | 0 | 0 | 146,906 | 1,371,676 |
| 6 | 2027-01-04 | 6,010 | 0 | 2,186 | 1,497 | 9,692 | 1,381,368 |
| 7 | 2027-01-11 | 1,473 | 0 | 32,545 | 33,660 | 67,677 | 1,449,045 |
| 8 | 2027-01-18 | 2,906 | 0 | 91,903 | 8,116 | 102,925 | 1,551,970 |
| 9 | 2027-01-25 | 11,935 | 0 | 39,000 | 0 | 50,935 | 1,602,906 |
| 10 | 2027-02-01 | 0 | 0 | 13,627 | 29,251 | 42,878 | 1,645,784 |
| 11 | 2027-02-08 | 0 | 0 | 2,470 | 0 | 2,470 | 1,648,253 |
| 12 | 2027-02-15 | 0 | 0 | 74,990 | 19,375 | 94,365 | 1,742,618 |
| 13 | 2027-02-22 | 0 | 0 | 54,266 | 10,658 | 64,923 | 1,807,542 |
|  | Total | 1,329,761 | 51,460 | 323,764 | 102,557 | 1,807,542 |  |

Euro amounts. Invoiced cash expected after week 13: €0.

## What moved since last Monday

| Step | EUR |
|---|---:|
| Last Monday's 13-week forecast | 1,879,878 |
| Less week 1, now past | -43,981 |
| Slipped in from last week | 29,079 |
| Pushed later than the window | -1,414 |
| Collected ahead of its forecast week | -121,708 |
| Written off or removed | 0 |
| Came into the window | 0 |
| New invoices and contracts | 7,216 |
| Re-estimated amounts | -6,452 |
| New week 13 | 64,923 |
| This Monday's 13-week forecast | 1,807,542 |

The walk adds up to this Monday's 13-week forecast.

Last Monday expected €43,981 for the week that just ended. €29,079 of that is still open and has moved to a later week. Cash actually received that week: €144,034.

Slipped in from last week, largest first: Pendle Ridge Courier (C0102) €27,740; Ambergate Ridge Field Services (C0028) €778; Rowanbank Cross Home Care (C0079) €398.

Pushed later than the window, largest first: Kestrel Maintenance (C0090) -€1,414.

Collected ahead of its forecast week, largest first: Stonebrook Freight (C0115) -€72,835; Umber Cross Cargo (C0111) -€41,472; Drummond Maintenance (C0088) -€4,190.

New, largest first: Fernhill Maintenance (C0129) €2,600; Fernhill Maintenance (C0129) €2,600; Cobalt Vale Maintenance (C0130) €2,016.

Largest items from last week's week 1 that are still open: Pendle Ridge Courier (C0102) €27,740, now expected 2026-12-07; Ambergate Ridge Field Services (C0028) €778, now expected 2026-12-07; Rowanbank Cross Home Care (C0079) €398, now expected 2026-12-07.

## Ageing of open invoices

| Days past due | Open EUR | Invoices | Share |
|---|---:|---:|---:|
| Current | 1,300,290 | 53 | 91% |
| 1-30 | 60,031 | 16 | 4% |
| 31-60 | 32,561 | 4 | 2% |
| 61-90 | 12,924 | 1 | 1% |
| 90+ | 26,875 | 2 | 2% |
| Total | 1,432,681 | 76 | 100% |

## Top late payers

Ranked by each customer's own typical lateness, among customers with at least 3 settled invoices.

| Customer | Typical days late | Last invoice days late | Settled invoices | Trend term (days) | Open EUR |
|---|---:|---:|---:|---:|---:|
| Thornbury Bay Logistics (C0009) | 39 | 39 | 6 | +0 | 9,828 |
| Rowanbank Cross Home Care (C0079) | 38 | 41 | 4 | +0 | 2,206 |
| Whitlock Cross Technical Services (C0046) | 33 | 33 | 3 | +0 | 1,285 |
| Drummond Gate Field Services (C0030) | 31 | 31 | 4 | +0 | 1,203 |
| Juniper Technical Services (C0055) | 28 | 34 | 7 | +0 | 3,600 |
| Oakhurst Field Services (C0041) | 27 | 27 | 9 | -4 | 724 |
| Kestrel Maintenance (C0090) | 27 | 27 | 3 | +0 | 2,827 |
| Ambergate Cross Technical Services (C0024) | 26 | 30 | 6 | +17 | 0 |

## Collections worklist, top 5

10 customers are on the full list (out/collections_worklist.csv).

| Rank | Customer | Overdue EUR | Days past due | Usual lateness | Owner | Reason |
|---:|---|---:|---:|---:|---|---|
| 1 | Lowmoor Field Services (C0015) | 25,399 | 117 | 5 | finance | Customer has churned and the invoice is unpaid. 117 days past due. |
| 2 | Cobalt Bay Transport (C0018) | 25,855 | 35 | 10 | finance | Customer has churned and the invoice is unpaid. 35 days past due. |
| 3 | Kingsmead Cross Logistics (C0017) | 12,924 | 70 | 2 | finance | Customer has churned and the invoice is unpaid. 70 days past due. |
| 4 | Linden Maintenance (C0096) | 2,953 | 98 | 8 | csm | Invoice INV-00263 disputed. 98 days past due. |
| 5 | Drummond Maintenance (C0088) | 4,190 | 31 | 5 | csm | Invoice INV-00342 disputed. 31 days past due. |

## Early warning for customer success

1 customer is flagged this Monday as paying later each time. 10 have been flagged at some point since 2025-12-01. The check against churn data is in EARLY_WARNING.md.
- Hollin Field Services (C0032), CSM R18: first flagged 2026-10-12, trend flag, slope 2.5 days per invoice, latest 10 days late.

## One late payer through the report

Hollin Field Services (C0032) is flagged as paying later each time.

- History: days late on the last settled invoices, oldest first: 1, 3, 4, 10.
- Typical lateness (weighted median, customer basis): 4 days. Trend term for method C: +8 days.
- Method A: INV-00426 (€1,752, due 2026-12-29) expected on 2026-12-29, week 5, counted at €1,752 as invoiced and expected.
- Method B: INV-00426 (€1,752, due 2026-12-29) expected on 2027-01-02, week 5, counted at €1,752 as invoiced and expected.
- Method C: INV-00426 (€1,752, due 2026-12-29) expected on 2027-01-10, week 6, counted at €1,752 as invoiced and expected.
- Worklist: not listed. Nothing is past due beyond the customer's own pattern.
- Early warning: first flagged 2026-10-12 (trend flag), flagged on 8 Mondays. Customer success owner: CSM R18.

## The three methods today

| Method | Week 1 | 4 weeks | 8 weeks | 13 weeks |
|---|---:|---:|---:|---:|
| A (due date) | 75,634 | 1,217,758 | 1,505,157 | 1,841,592 |
| B (own lateness) | 116,014 | 1,219,587 | 1,546,951 | 1,803,187 |
| C (own lateness plus trend) | 114,149 | 1,224,770 | 1,551,970 | 1,807,542 |
