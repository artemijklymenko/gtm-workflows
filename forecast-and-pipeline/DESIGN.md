# Design: forecast accuracy and pipeline governance

First written before the analysis code, then amended; every later change is listed under Amendments at the end, with a date. The answer key (`data/PLANTED_PATTERNS.md`) was in the repository throughout; the first analysis was written without consulting it, which git history cannot prove. Company: Nethbrook (fictional, EUR). Data: `data/out/*.csv`.

## 1. The problem in three lines

1. Forecast prep is manual: someone exports the CRM every week and rebuilds the number by hand.
2. The number is wrong for predictable reasons: reps are over-optimistic or over-cautious, close dates drift, and early quarters have no history to calibrate against.
3. Slipping deals are noticed at the last review, when nothing can be done about them.

## 2. The workflow on one page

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

The manager works through the flagged deals in the weekly pipeline review. Each deal ends with one of four outcomes: confirmed, date moved (with a reason), category lowered, or closed out. Those edits are the next snapshot.

## 3. Definitions (all live in `config.yaml`)

| Term | Definition |
|---|---|
| Quarter | Calendar quarter. Start and end dates are both inclusive. |
| Weeks to quarter end | Whole weeks from the snapshot Monday to the last day of the quarter, rounded up. Runs 13 to 1. |
| Forecast | Closed won this quarter so far, plus open deals with an expected close date in the quarter, each weighted by its chance of closing in the quarter. |
| Push | Expected close date moved later by 7 or more days between two consecutive snapshots in which the deal was open. |
| Stalled | Days in the current stage are more than 3.0 times the median days (2.0 in the first build, changed after validation) that deals spent in that stage before moving forward. The median uses only stays that ended before the snapshot date. It is split by segment size band, then by source, when that cell has 20 or more stays. |
| Pipeline coverage | Open pipeline with an expected close date in the quarter, divided by remaining quota (quarterly quota minus closed won so far). Quarterly quota is annual quota divided by 4. |
| Commit accuracy | Share of deals that were in Commit during the quarter and closed won in that same quarter. Counted per deal, by team and by rep. |

## 4. Decisions and why

- **Simple weights, not a model.** The forecast is a sum of amount times a win rate per category. A VP can check it with a calculator and a rep can see why a deal is weighted the way it is.
- **Weights come from history, in layers.** Cold-start prior, then team rate per category, then team rate per category and weeks-to-go bucket. Each layer starts from the one above and moves toward the data as samples grow. The priors are assumptions and are labelled as such.
- **(Superseded, see Amendments.) Rep calibration is a factor, not a new rate.** A rep's factor is their shrunk win rate in a category divided by the team's. A rep with fewer than 8 deals in a category gets factor 1.0 (the team rate).
- **No lookahead.** Every number for snapshot date S uses only rows dated before S. Weights come only from quarters that ended before S. A test changes later data and checks the forecast does not move.
- **(Superseded, see Amendments.) Risk adjustments are learned.** For each flag, the multiplier is observed wins divided by the wins the category weight predicted, over flagged deals in finished quarters. Fewer than 15 flagged deals means multiplier 1.0. Multipliers can only lower a weight.
- **(Superseded, see Amendments.) The range reflects two sources of doubt:** deal-by-deal chance (a deal either closes or it does not) and uncertainty in the win rates. It is an 80 percent range. The backtest reports how often the actual landed inside.
- **Rates count deals, not euros.** Deal counts give larger samples. The amounts enter when the weights are applied.
- **The 2026-11-30 state comes from `deals.csv`.** The last weekly snapshot is 2026-11-23. The pack uses `deals.csv` as the state at end of day 2026-11-30 and compares it with 2026-11-23.

## 5. What breaks first and how it would be found

| Failure | How it would show |
|---|---|
| Close dates bulk-edited at quarter end | Many pushes in one snapshot week. Count pushes per week and per rep against open deals in the quarter. |
| Categories not maintained | A category that never changes between snapshots, or Commit with no relation to outcome. Track record per category. |
| Stage definitions applied differently by rep | Typical time in stage differs a lot by rep. Compare rep medians with the team median. |
| Deals created late in a stage they are already in | Very short first stages or stage times of zero days. Check minimum durations. |
| Snapshot gaps | A deal open on both sides of a missing Monday. Check dates are weekly and deals do not vanish and reappear. |
| Quota changes mid-year | Coverage jumps without a pipeline change. The data holds one quota per rep, so this build cannot see it. |
| Tiny samples per rep | Wide gap between rep rate and team rate on a handful of deals. Rates under 20 deals are marked small sample and drawn muted; no rep factor is applied. |
| Open deals with a past close date | Expected date earlier than the snapshot date. Deals dated before the quarter began are stale: reported and left out of the forecast. Deals dated inside the quarter but already past are overdue: counted in the forecast and marked. |

## 6. What was cut and why

- **Machine-learning model.** 100 or so deals per quarter and three finished quarters is too little data. The result could not be explained in a pipeline review.
- **Deal-level win probability score.** Same reason. The flags give the manager a reason to look, which a score does not.
- **Forecast by segment.** Segment samples per quarter are too small. Segment is not a forecast input and no segment view is built.
- **Amount-weighted win rates.** Fewer deals per cell, noisier weights.
- **Quota changes over time.** The data has no quota history.
- **A per-rep close-date correction.** The idea: estimate how early each rep's deals close against the date entered, and shift that rep's open deals. What the data shows: one rep (R07) accounts for 14 of the 16 pull-in deals seen in 2025-Q4 (December only) to 2026-Q3, but two deals (EUR 332,880 and EUR 165,888) carry 78% of her EUR 635,394. Her rate (pulled-in deals among her deals open and dated after the quarter at any Monday) was 2 of 51 deals in 2025-Q4, 1 of 70 in Q1, 4 of 60 in Q2 and 7 of 56 in Q3, so it moved from 1.4% to 12.5% across quarters. A correction built on that would chase one rep's last quarter. What would make it defensible: deal counts per rep (at least the small-sample threshold of 20 pull-in deals), shrinkage toward the team rate, a euro cap per deal so two deals cannot set the rate, and more finished quarters (about eight). A team-level pull-in term is in the backtest instead, as a disclosed bias note.
- **A create-and-close term** (deals created and won inside the quarter after the forecast date). It is about zero in this data (-0.1 points of mean bias in the backtest) because sales cycles are long. In a business with short sales cycles it would matter and would be the first term to add.

## 7. How this maps into the CRM later

- Deal properties: expected close date, forecast category, stage, amount, owner (already standard).
- New deal properties written by a job: `push_count`, `last_pushed_date`, `days_in_stage`, `stalled` (yes/no), `risk_flags` (text), `forecast_weight`.
- Weekly snapshot job: every Monday 00:00, copy open deals into a snapshot table (a custom object, or a warehouse table). This is the one thing the CRM does not keep by itself.
- Reports it becomes: forecast by category with past errors at the same horizon, pushed deals this quarter, stalled deals by owner, coverage by rep and by week, Commit accuracy by rep.
- The review pack becomes a weekly dashboard plus a short list view of flagged deals for the manager meeting.

## 8. Open decisions (owner to confirm)

| Choice | Current value |
|---|---|
| The call and the challenge figure | The call is raw rep Commit. The challenge figure is team weights on Commit, Best Case and Pipeline. |
| The pull-in term (method 4) | Shown as a disclosed bias note, not as the call. It helped two of three backtest quarters and hurt one. |
| Flag definitions | Deal-level: pushed 2 or more times; stalled above 3.0 times the typical days in stage; expected close in the last 4 weeks while before Proposal. Owner-record: 20 or more deals in the category on record and a rate below 0.75 of the team's. |
| Thresholds set after reading the answer key | Stalled multiplier 3.0, rep-habit limits (push-rate multiple 2.0; at least half of 10 or more wins never in Commit), Commit-record limits (0.5 and 1.5 of the team rate) |
| Small-sample threshold | 20 deals. Below it a rate is marked and drawn muted. |
| Example dates | Worked example 2026-08-24; failure example 2026-08-10, chosen after looking at all 13 Mondays of the quarter |
| Push threshold | 7 days |
| Cold-start priors (Commit, Best Case, Pipeline) | 0.80, 0.30, 0.05. Assumptions, not learned. Prior strength 10 pseudo-deals. |
| Weeks-to-go buckets | 13-9, 8-5, 4-1 for the weights; finer in the last weeks for the pull-in rate |
| When to build a per-rep date correction | Not before about eight finished quarters (a judgment, not a computed figure) |
| Quarterly quota | Annual divided by 4, all 8 AEs |

## 9. Amendments

Dated list of changes after the first version of this page. The CHANGELOG has the numbers.

- First build (undated in the log, CHANGELOG 12): stalled multiplier 2.0 to 3.0, rep-habit thresholds added, and expansion deals left out of win-rate tables, all after the answer key was read. The win-rate tables by push count and by segment were removed later, so the expansion exclusion no longer applies.
- 2026-11-30 (CHANGELOG 15.1): the forecast call is raw rep Commit. The challenge figure is team weights on Commit, Best Case and Pipeline. The headline rule, the rep-calibrated method and the risk-adjusted method were removed. Three backtest methods remain, plus an optional fourth with a pull-in term.
- 2026-11-30 (15.2): no probabilistic range. The pack shows past signed errors at the horizon and a scenario band. A real range needs about eight finished quarters.
- 2026-11-30 (15.3): the decomposition of bias into weighting, categories not counted, pull-ins and created-and-closed deals. A team-level pull-in term is reported as a disclosed bias note. A per-rep date correction and a create-and-close term were cut (section 6).
- 2026-11-30 (15.4): early warning measured by miss class, with precision, recall, base rate and lift, deal-level flags kept apart from the owner-record flag, and weeks of warning.
- 2026-11-30 (15.5): rep track records are descriptive, with counts and a small-sample marker. No multipliers.
- 2026-11-30 (15.6): worked example, failure example and a short current call. The pipeline-health report was folded into the backtest appendix.
- 2026-11-30 (15.7): threshold footnotes and wording about the answer key corrected.
- 2026-11-30 (15.8): the no-lookahead test mutates the future. Observations take the amount from the snapshot row.
- 2026-11-30 (15.9): five charts; one-line titles; counts on rates.
- 2026-11-30 (15.10): README rewritten; unused code, tests and config keys removed; first-person wording removed.
