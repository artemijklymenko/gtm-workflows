# Forecast accuracy and pipeline governance

This build turns a weekly CRM snapshot into a forecast with a range, a list of deals to inspect and a review pack for a VP Sales. It also tests itself: the forecast is replayed on three past quarters, and the early-warning flags are scored on deals that later slipped or were lost.

- It replaces manual forecast prep with one command that reads the snapshots and writes the pack. Every number in the reports comes from code, and every threshold lives in `config.yaml`.
- Over 39 weekly replays, none of the three requested methods clearly beat raw rep Commit (mean absolute error 22.7 percent for raw Commit, 23.5 for team weights, 23.0 for rep calibration with risk adjustments). All the weighted methods forecast low. Adding Pipeline deals to the team-weight method gave 18.9 percent, the best of the five variants run.
- The risk flags marked 125 of the 237 forecast deals that missed their quarter, mostly in week 13. They are only a little more accurate than chance (precision 90 percent against a base miss rate of 78 percent).

## Status

Built on synthetic data for a fictional company (Nethbrook, EUR). The data has behaviours planted in it, and the file describing those behaviours (the answer key) was in the repository throughout. The first analysis was written without consulting it, which cannot be proven from git history. Nothing here is a claim about a real company or a real result. It is not connected to a CRM.

## The workflow

```mermaid
flowchart LR
    A[Weekly snapshot of open deals] --> B[Definitions applied<br/>quarter, push, stalled]
    B --> C[Forecast number<br/>low / expected / high]
    B --> D[Risk flags per deal]
    C --> E[Review pack<br/>for VP Sales]
    D --> E
    E --> F[Sales manager inspects<br/>flagged deals with each rep]
    F --> G[Write back to CRM<br/>close date, category,<br/>next step, close-out]
    G --> A
```

The write-back step is what makes the next snapshot useful. It is described in `DESIGN.md` and is not built, because there is no CRM here.

## Definitions

All of these are in `config.yaml`. None is hard-coded.

| Term | Definition |
|---|---|
| Quarter | Calendar quarter, start and end dates inclusive |
| Forecast | Closed won so far plus open deals due in the quarter, each weighted by its chance of closing in the quarter |
| Push | Expected close date moved later by 7 or more days between two consecutive snapshots |
| Stalled | Days in current stage above 3.0 times the typical for that stage. Typical is the median of completed forward stays, split by size band and source when a cell has 20 or more stays |
| Coverage | Open pipeline due in the quarter divided by remaining quota (annual quota divided by 4, less closed won) |
| Commit accuracy | Share of deals ever in Commit during a quarter that closed won in that same quarter |

## What it shows

The forecast error depends mostly on how far from quarter end the forecast is made. The three methods are close to each other at every horizon, and none is under 15 percent error until about five weeks out.

![Error by weeks to quarter end](reports/charts/backtest_error_by_week.png)

Reps use Commit in very different ways. One account executive closed 4 of 67 Commit deals in the quarter. Four others closed 64 to 73 percent of theirs. The team figure is 34 percent.

![Commit track record by rep](reports/charts/commit_by_rep.png)

Most of the deals that missed their quarter were flagged in the first week, not during the quarter. This is the main limit of the early warning as built.

![Lead time of the first flag](reports/charts/early_warning_lead_time.png)

The Q4 call as of 2026-11-30 is EUR 1,416,779, with a range of EUR 1,209,205 to EUR 1,651,670. EUR 1,209,205 is already closed won, 110 percent of quarterly quota. Raw rep Commit gives EUR 1,782,553. The pack is `reports/REVIEW_PACK.md`.

## The backtest in numbers

The forecast was produced at each of the 13 Mondays of 2026-Q1, Q2 and Q3 and compared with what each quarter finally booked (EUR 1.01M, 1.03M and 1.32M).

| Method | Mean absolute error | Mean signed error | Actual inside the range |
|---|---|---|---|
| 1. Raw rep Commit | 22.7% | -8.2% | no range |
| 2. Commit and Best Case, team weights | 23.5% | -23.2% | 51% |
| 2b. Method 2 plus Pipeline deals | 18.9% | -17.5% | 59% |
| 3a. Rep-calibrated, no risk adjustment | 20.8% | -20.6% | 49% |
| 3. Rep-calibrated with risk adjustments | 23.0% | -23.0% | 38% |

Q1 had one thin quarter of history (December 2025 only), so it leans on assumed priors. Without Q1, method 2 scores 21.7 percent against 23.0 for raw Commit and 22.3 for method 3. Two quarters is a small sample, so this is a weak preference at best. Rows 2b and 3a are ablations that show which part of method 3 helps. The Pipeline deals helped most, and the risk adjustment made method 3 slightly worse than 3a.

## How the early warning is scored

A deal counts if it was in Commit or Best Case with an expected close inside the quarter at some Monday. It missed if it did not close won in that quarter: lost, or slipped to a later date. A flag raised at least four weeks before quarter end is a flag with lead.

| Measure at 4 weeks of lead | Value |
|---|---|
| Deals in scope, and how many missed | 295, 230 |
| Flagged | 135 |
| Precision (flagged deals that missed) | 90% |
| Recall (missed deals that were flagged) | 53% |
| Miss rate with no flags | 78% |
| Flag every Best Case deal, for comparison | precision 84%, recall 71% |
| Within Commit deals only, lift over base rate | 1.33 |
| Within Best Case deals only, lift over base rate | 1.05 |

The flags help most inside the Commit list, which is where a manager has to decide what to believe. They add almost nothing inside Best Case, where most deals miss anyway.

## What the review pack contains

- The forecast call with its range, next to raw rep Commit and two other methods.
- Eight deals to inspect first, ranked by the euros resting on them, each with the reason in one sentence.
- A table per rep: attainment, pipeline, Commit record, calibration factor, push rate and the share of wins that never passed through Commit.
- Stalled deals worth closing out, against the company rule that no reply for 120 days means lost.
- What changed since the last snapshot: won, lost, pushed, newly flagged.

## Design decisions and why

- A simple weighted forecast, not a model. Amount times a win rate per category. A VP can check it with a calculator, and a rep can see why a deal has the weight it has.
- Weights come from history in layers. An assumed prior, then the team rate per category, then the team rate per category and weeks to go. Each layer starts from the one above and moves toward the data as samples grow. The weeks-to-go layer matters: removing it raised error for every method (for example method 2 from 23.5 to 28.6 percent).
- Rep calibration is a factor on the team rate. A rep with fewer than 8 deals in a category gets the team rate.
- No lookahead. Weights use only quarters that ended before the snapshot. A test damages everything dated after a snapshot and checks nothing in the forecast moves.
- Risk multipliers are learned, not set. They are measured against the same probability they adjust, and grouped by number of flags because the flags overlap.
- The range is honest about what it covers. It reflects deal-by-deal chance and rate uncertainty. It covered the actual in only 51 percent of method 2 forecasts, because it does not allow for the bias.

## What broke and how it was found

- The first risk-adjusted method was worse than doing nothing. Mean error 24.9 percent against 23.5. The multipliers had been measured against one baseline and applied on another, and the rep-record flag counted the same thing as the rep factor. They are now measured against the rep-calibrated probability and grouped by flag count.
- The forecast is biased low. Every weighted method comes out 17 to 23 percent below the final figure on average. The euros won by deals that were open but not due in the quarter explain much of it. The validation traced most of that to one rep whose close dates run late.
- The range is too narrow. Found by counting how often the actual landed inside it.
- The flags were early because they were static. Of 125 flagged misses, 81 were flagged in week 13. Part of the "lead time" is a rep with a poor record carrying a flag on every deal from day one. The report says so.
- The 2.0 times stalled rule meant nothing. On closed deals, those past it won 15.6 percent and the rest 14.7. It flagged 31 percent of open deals. Found after validation, and changed to 3.0 (see below).
- Pushes cluster at quarter end. The push rate of deals due this quarter is 2.5 percent a week at 13 weeks to go, 31 percent at 4 weeks and 77 percent in the last week. A "bulk edit" alarm set at 25 percent fired in 16 of 52 weeks, so it was raised to 50 percent.
- Expansion deals blurred two tables. Mixed into win rates, they hid the size of the push penalty and of one weak segment. Found after validation.
- Tool slips. A first chart used bars on a truncated axis, a table counted deals that had zero weight, and compiled files were committed by mistake. All three are in the change log.

## What was cut and why

- A machine-learning model and deal-level win scores. About 100 deals per quarter and three finished quarters is too little data, and a score does not tell a manager what to ask.
- A forecast by segment. Segment samples are too small. Segment appears in the coverage and conversion tables only.
- A per-rep correction for close dates. The validation shows it would remove the largest source of bias. It was not built.
- Quota changes over time. The data holds one quota per rep.
- Telling a real slip from a catch-up push. Snapshots show only that a date moved.

## How it is tested

- 74 tests, run with `python -m pytest forecast-and-pipeline/tests`.
- Unit tests on tiny hand-made fixtures with expected values worked out by hand: push detection, time in stage, category track record, the forecast maths, quarter boundaries, flags, coverage and the early-warning scores.
- A no-lookahead test on the real data at three dates, checked for teeth by running it against an engine given future weights on purpose.
- Regression tests pin headline numbers from the committed data (quarterly bookings, backtest errors, push counts, early-warning counts, the Q4 call) and check that the reports contain no em dashes and only link charts that exist.

## Validation against the planted behaviours

Compared with the answer key after the first build. Some thresholds were then set after reading it (see the footnote in the reports and CHANGELOG 12), so tables that depend on them are not independent tests. Full numbers are in [VALIDATION.md](VALIDATION.md).

- Found: slippage (28 percent of closed deals pushed, those deals won 5.4 percent), source effects (win rate, size and stage time match), and the over-committing rep (4 of 67 Commit deals closed).
- Partly found: the sandbagging rep and the weak segment were not visible in the first build and were fixed after validation. The stalled rule was too loose.
- Missed: rep by segment fit was not analysed, and a real slip cannot be separated from a catch-up push.
- Changes made after reading the key are listed in the change log under "Post-validation changes". The forecast and the backtest were later changed after an independent review, not because of the key (CHANGELOG 15).

## Run it

```
pip install pyyaml matplotlib pytest
python forecast-and-pipeline/run.py        # writes the three reports and the charts
python forecast-and-pipeline/validate.py   # rewrites VALIDATION.md
python -m pytest forecast-and-pipeline/tests
```

Python 3.12 or later. No other libraries and no network calls.

| File | What it is |
|---|---|
| `DESIGN.md` | The design page, written before any code |
| `config.yaml` | Every threshold and definition |
| `forecastlib/` | The code, one small module per job |
| `reports/REVIEW_PACK.md` | Weekly pack for 2026-11-30 |
| `reports/BACKTEST.md` | Method comparison and early-warning results |
| `reports/PIPELINE_HEALTH.md` | Pushes, stage times, conversion, track record, coverage, data checks |
| `VALIDATION.md` | Findings against the planted behaviours |
| `CHANGELOG.md` | Every change in order, including what broke |

Built with an AI coding assistant. The change log lists every change in order.
