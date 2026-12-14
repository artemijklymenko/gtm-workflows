# Forecast accuracy and pipeline governance

## What this does for a revenue team

A weekly snapshot of open deals goes in. A forecast call, a short list of Commit deals to inspect with the rep, and a review pack for a VP Sales come out. The forecast is replayed on three past quarters and the flags are scored on deals that later missed.

The call stays the reps' own Commit, with a second figure next to it to challenge it, because no weighted method clearly beat raw Commit on three finished quarters. Two of the weighted methods show lower average errors, but the gaps between methods are smaller than the differences between the three quarters, so three quarters cannot rank them. The early-warning flags rank which Commit deals are most at risk of being lost, on a small sample, and they do not predict which deals will slip.

## In short

- Rule: the call is raw rep Commit: closed won so far plus every open Commit deal due in the quarter at full value. A second figure, team win rates by category and weeks to go, sits next to it to challenge it.
- Boundary: a push is an expected close date moved later by 7 or more days. A deal is stalled above 3.0 times the median days in its stage. A rate on fewer than 20 deals is marked small sample.
- Decision for a team: whether the call stays raw Commit (it does here), whether the pull-in term (deals dated after quarter end that close inside it) becomes the call, and what counts as Commit.
- Result on the synthetic data: replayed on three finished quarters, raw Commit had a mean error of 22.7% and the three weighted methods 23.5%, 18.9% and 16.1%. The gaps are smaller than the differences between the quarters, so none is shown to beat the reps' number. Commit deals closed in the quarter 51 of 148 times (34%).

## Limits

- Synthetic data for an invented company (Nethbrook, EUR), with behaviours planted in it. Nothing here is a claim about a real company or a real result.
- Not connected to a CRM. The write-back step in the diagram makes the next snapshot useful. It is described in `DESIGN.md` and is not built, because there is no CRM here.
- Three finished quarters are too few for a probability range: a real range needs about eight.
- The first analysis was written without consulting the answer file (the file that describes the planted behaviours), but that cannot be proven from the git history, because the file was in the repository throughout. Some thresholds were set after reading it and are footnoted where they matter. See [VALIDATION.md](notes/VALIDATION.md) and the top-level README section [What this is and is not](../../README.md#what-this-is-and-is-not).
- Terms are explained in the [glossary](../../docs/GLOSSARY.md).

## The workflow on one page

```mermaid
flowchart LR
    A["Weekly snapshot of open deals"] --> B["Definitions applied<br/>quarter, push, stalled"]
    B --> C["The call: raw rep Commit<br/>plus the challenge figure"]
    B --> D["Deal-level flags,<br/>Commit deals first"]
    C --> E["Review pack<br/>for the VP Sales"]
    D --> E
    E --> F["Manager inspects<br/>flagged deals with each rep"]
    F --> G["Write back to the CRM<br/>close date, category,<br/>next step, close-out"]
    G --> A
```

## What it found

- No weighted method clearly beat raw rep Commit on three finished quarters, so the call stays the reps' own number. Raw Commit's average error was 22.7%. Two weighted methods show lower averages (18.9% and 16.1%), but the gaps between methods are smaller than the differences between the three quarters, so three quarters cannot rank them.
- The weighted methods run low mostly because some deals dated after the quarter end close inside it. A team-level correction for that helped in some quarters and made one worse.
- The early-warning flags rank loss risk inside Commit, on 20 deals for the deal-level flags and 46 for all flags together. They do not separate deals that will slip from deals that will not, and most misses are losses, not delays.
- An early-warning result that looked strong fell apart when it was measured by lead time and by kind of miss.
- Rep track records are shown as counts, not multipliers, because most reps have too few Commit deals on record.

The full statistics, with every count and its base: [FINDINGS.md](notes/FINDINGS.md). The tables behind them: `reports/BACKTEST.md`.

## Definitions

Thresholds and definitions are in `config.yaml`. Presentation choices, such as how many deals a sentence names, are in the code.

| Term | Definition |
|---|---|
| Call | Raw rep Commit: closed won so far plus every open Commit deal due in the quarter at full value |
| Challenge figure | Team weights on Commit, Best Case and Pipeline deals due in the quarter, by weeks to go, learned from finished quarters only |
| Due this quarter | Open, with an expected close date inside the quarter (past dates inside the quarter count as overdue; dates before the quarter began are stale and left out) |
| Pull-in | A deal open and dated after the quarter that closed won inside it |
| Push | Expected close date moved later by 7 or more days between two snapshots |
| Stalled | Days in stage above 3.0 times the median for that stage (set after the answer key; see footnote in the reports) |
| Coverage | Open pipeline due in the quarter divided by remaining quota; shown as not meaningful when under 20% of quota remains |
| Small sample | A rate resting on fewer than 20 deals; marked and drawn muted |

## What it shows

The error depends mostly on how far from quarter end the call is made. Each thick line is the mean of three forecasts per week; the thin lines are single quarters.

![Error by weeks to quarter end](reports/charts/backtest_error_by_week.png)

Pull-ins explain most of the low bias; a team-level pull-in term takes mean bias from -17.5% to -6.6% and error from 18.9% to 16.1%, but it raised the error in one of three quarters.

![Bias by component](reports/charts/bias_by_component.png)

Deal-level flags sat on 60 of the 230 missed deals (those with 4 or more weeks of lead). No flag of any kind sat on 143 of them.

![Early warning](reports/charts/early_warning.png)

| Backtest, 39 forecasts | Mean abs. error | Mean signed error |
|---|---|---|
| 1. Raw rep Commit (the call) | 22.7% | -8.2% |
| 2. Team weights, Commit + Best Case | 23.5% | -23.2% |
| 3. Team weights incl. Pipeline (challenge figure) | 18.9% | -17.5% |
| 4. As 3, plus a team pull-in term (optional) | 16.1% | -6.6% |

Raw Commit has a small mean signed error (-8.2%) because three parts cancel, not because it is unbiased: over-weighting of the counted deals +25.0 points, categories not counted -15.2 points and pull-ins -17.9 points (created and closed in the quarter -0.1). Read the mean signed error with its parts, not alone. Mean of 39 forecasts.

Of 303 forecast deals (in Commit or Best Case with a date inside a quarter, any lead), 237 missed it. 107 of those slipped, meaning they missed without being lost inside the quarter, and only 6 of the 107 later won. Most misses are losses, not delays. The flag evaluation uses the 295 of the 303 deals with 4 or more weeks of lead (230 of them missed).

## Packs

- `reports/REVIEW_PACK.md`: Q3 2026, built as of Monday 2026-08-24 (six weeks to go) from data available that day, with the hindsight in a separate section. Call EUR 1,342,324, challenge figure EUR 1,322,914, final bookings EUR 1,319,743. The close hit came from two offsetting errors.
- `reports/EXAMPLE_FAILURE.md`: Monday 2026-08-10, challenge figure EUR 671,959 against EUR 1,319,743 (49% too low), mostly pull-ins; chosen after looking at all 13 Mondays.
- `reports/CURRENT_QUARTER_CALL.md`: Q4 as of 2026-11-30; quota is already met (EUR 1,209,205 won).

## Design decisions

- A simple weighted forecast, not a model: amount times a team win rate per category and weeks-to-go bucket, checkable with a calculator.
- Weights come in layers (assumed prior, team rate, team rate by horizon) and use only quarters that ended before the snapshot. Removing the horizon layer raised error for both weighted methods.
- Rates count deals, not euros, for larger samples.
- The call stays raw Commit. The challenge figure and the pull-in term are shown next to it with past errors at the same horizon, not as replacements.
- Flags rank loss risk inside Commit. They are not described as slip alarms.

## What breaks, and how it was found

- The old headline rule (lowest error at 6 to 4 weeks to go, written after the first backtest) picked team weights on Commit and Best Case, which is method 2 in the numbering above. Method 2 scored 23.5% against 22.7% for raw Commit, so the review found it did not beat the reps' number; the rule and the rep-calibrated and risk-adjusted methods were removed.
- The old 80% range held the actual 51% of the time for method 2 and 59% for method 3, and 38% for a removed risk-adjusted method (span 38% to 59%, three finished quarters). Removed; past signed errors are shown instead.
- The low bias was blamed on weights. Decomposing the error showed pull-ins (17.9 points of final bookings for method 3, over 2026-Q1 to Q3); in the wider window 2025-Q4 (December only) to 2026-Q3, one rep has 14 of the 16 pull-in deals and two deals carry 78% of her EUR 635,394. A per-rep correction would chase two deals.
- Early warning looked strong ("125 of 237 misses flagged"). Measured by miss class and lead, deal-level flags covered 21 of 124 moved-out deals (all forecast deals, any lead); the owner flag sat on every deal of a rep from week one and inflated lead time.
- Rep multipliers rested on small samples (the "four reps at 64 to 73%" claim had 11 to 13 deals each). Replaced by counts with a small-sample marker.
- The old no-lookahead test passed when a future stage end leaked (0 of 5 failed). The new test mutates the future and failed 10 of 10 on the same leak; it also found that observations used a deal's final amount.
- A chart axis rounded ticks onto other values, so dots sat away from their labels. Ticks now carry two decimals.
- Thresholds set after reading the answer key (stalled 2.0 to 3.0, rep-habit limits) are footnoted, and the stalled precision is marked in-sample.
- The pull-in term gives 4.3% error at week 1 even with finer buckets, and hurt Q2 (bias -3.3% to +9.9%).
- A missing weekly snapshot crashed the run. Now the run skips that week, names it in the console, in the data checks and in the backtest summary of `reports/BACKTEST.md`, and carries on. If the missing Monday is one named under `examples` in `config.yaml`, it stops and names that Monday.

## What was cut

- A machine-learning model and deal-level scores: about 100 deals a quarter and three finished quarters.
- A forecast by segment, and quota changes over time.
- A per-rep close-date correction and a create-and-close term (see `DESIGN.md` section 6).
- Telling a real slip from a catch-up push: snapshots show only that a date moved.

## How it is tested

- 113 tests: `python -m pytest workflows/forecast-and-pipeline`.
- Hand-made fixtures with expected values worked out by hand: pushes, time in stage (median against mean), quarters and weeks-to-go buckets, category track record, forecast maths, pull-in rates from finished quarters only, flags, miss classes, precision, recall and lift, and the lead window.
- No lookahead: everything after a cut-off is mutated or removed at five Mondays; forecasts, weights, typical stage times, stalled sets and flags must not change. Proven to fail with a leaked stage end.
- Regression tests pin the headline numbers and check the reports (no em dashes, five charts, every chart referenced).

## Validation against the planted behaviours

Full numbers in [VALIDATION.md](notes/VALIDATION.md); compared after the first build.

- Found: slippage (28% of closed new-business deals pushed; those won 5.4%) and source effects.
- Partly found: the sandbagging rep (R07's wins mostly never pass through Commit), the weak segment, the stalled rule.
- Missed: rep by segment fit; a real slip against a catch-up push.

## Decisions a team would need to make

1. The call is raw rep Commit and the challenge figure is team weights incl. Pipeline.
2. Whether the pull-in term stays a disclosed note or becomes the call (helped two of three quarters).
3. Flag definitions and thresholds, several set after the answer key.
4. Small-sample threshold of 20 deals.
5. Example dates (2026-08-24 and 2026-08-10).
6. When to build a per-rep date correction (not before about eight finished quarters).
7. What counts as Commit. In this data the reps' Commit category closes in the quarter 34% of the time (51 of 148 Commit deals, `reports/REP_RECORDS.md`), and one rep holds 67 of those 148 deals with 4 closed. At a real company the first fix would be the category definitions and exit criteria, written down and enforced, before any model is added.
8. Who rolls up and who may override. The pack has no manager roll-up and no override step. It gives one team-level call and challenge figure from the reps' own categories, and nothing in the code lets a manager adjust a rep's Commit before it is counted.

## Run it

```
pip install -r workflows/forecast-and-pipeline/requirements.txt
python workflows/forecast-and-pipeline/run.py        # writes the reports and charts
python workflows/forecast-and-pipeline/validate.py   # rewrites notes/VALIDATION.md
python -m pytest workflows/forecast-and-pipeline
```

Python 3.12 or later; standard library, PyYAML, matplotlib and pytest only. No network calls.
