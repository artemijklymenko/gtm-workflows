# Backtest: how wrong the Monday number has been

Every Monday from 2026-01-26 (after 8 weeks of warm-up) to 2026-11-30 was forecast again using only rows dated before that Monday, then compared with the cash that really arrived. 44 Mondays have at least one horizon that is fully observed. Cash is cumulative: the horizon of 4 weeks means the total over the next 4 weeks.

Error is the sum of absolute errors over the sum of actual cash (weighted absolute percentage error). Bias is the sum of forecast minus actual over the sum of actual: positive means the forecast ran high. The data is synthetic.

| Method | 1 wk error | 4 wk error | 8 wk error | 13 wk error | 1 wk bias | 4 wk bias | 8 wk bias | 13 wk bias |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A: due date | 110% | 29% | 13% | 20% | +98% | +26% | +2% | -20% |
| B: due date plus own lateness | 84% | 25% | 14% | 20% | -18% | +20% | +2% | -20% |
| C: B plus trend | 82% | 25% | 15% | 21% | -20% | +20% | +2% | -21% |
| B with renewals at 100% | 84% | 25% | 14% | 19% | -18% | +20% | +3% | -19% |
| Reference: trailing run-rate | 74% | 56% | 51% | 52% | -3% | -3% | -8% | -9% |
| Mondays scored | 44 | 41 | 37 | 32 |  |  |  |  |

## Which method wins where

- 1 week: C (own lateness plus trend) wins by 1.7 points over B (own lateness), at 82% error, 20% low. That is not good (above 15%). The trailing run-rate gets 74%.
- 4 weeks: C (own lateness plus trend) wins by 0.3 points over B (own lateness), at 25% error, 20% high. That is not good (above 15%). The trailing run-rate gets 56%.
- 8 weeks: A (due date) wins by 1.0 points over B (own lateness), at 13% error, 2% high. That is good. The trailing run-rate gets 51%.
- 13 weeks: A (due date) wins by 0.4 points over B (own lateness), at 20% error, 20% low. That is not good (above 15%). The trailing run-rate gets 52%.

Where the margin is under one point (4, 13 weeks) the methods are not separable on this sample.
No method is good at 1, 4, 13 weeks. The reasons are in the next section.

## Why the error is what it is

- Concentration: the 5 largest invoices are 23% of all invoiced value. One large customer paying 30 days off its pattern moves a 4-week figure a lot.
- The 3 worst Mondays at 4 weeks carry 36% of the total absolute error of method C: 2026-06-01 forecast €849,806, actual €282,871; 2026-05-18 forecast €499,437, actual €202,017; 2026-05-04 forecast €444,201, actual €154,435.
- Where the 4-week error sits, by invoice (share of summed absolute error, share of forecast cash): own history 9% of error, 18% of cash; segment or company figure 87% of error, 80% of cash; not yet invoiced 4% of error, 1% of cash. Invoices dated from the segment figure have no history of their own, mostly first invoices of new customers.
- New customers that sign after a Monday are not in that Monday's forecast, so long horizons run low. Customers who dispute or stop paying are only known once the dispute or churn date has passed.

## What each extra step buys

| Step | 1 wk | 4 wk | 8 wk | 13 wk |
|---|---:|---:|---:|---:|
| Trend term (error of B minus error of C, points) | +1.7 | +0.3 | -0.3 | -0.3 |
| Renewal weighting (error of B with renewals at 100% minus error of B, points) | +0.0 | +0.0 | -0.2 | -1.5 |

A positive number means the step lowered the error. A negative number means it raised it.

Summed over the four horizons the trend term is worth +1.5 points and the renewal weighting -1.7 points. The step that adds least is the renewal weighting.

![Four-week forecast against cash received](charts/forecast_vs_actual.png)

![Error by horizon](charts/error_by_horizon.png)
