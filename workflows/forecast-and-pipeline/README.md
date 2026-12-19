# Forecast and pipeline

*Forecast accuracy and pipeline governance*

**From my work.** I built a forecast for a sales team that had none, and the first one landed within 15 to 20% of actuals. Since then I have supported forecasting and pipeline reviews up to the board.

## What this does for a revenue team

A weekly snapshot of open deals goes in. A forecast call, a short list of Commit deals to inspect with the rep, and a review pack for a VP Sales come out. The forecast is replayed on three past quarters and the flags are scored on deals that later missed. The call stays the reps' own Commit, with a second figure beside it to challenge it, because no weighted method clearly beat raw Commit on three finished quarters.

## In short

- Rule: the call is raw rep Commit: closed won so far plus every open Commit deal due in the quarter at full value. A second figure, team win rates by category and weeks to go, sits next to it to challenge it.
- Boundary: a push is an expected close date moved later by 7 or more days. A deal is stalled above 3.0 times the median days in its stage. A rate on fewer than 20 deals is marked small sample.
- Decision for a team: whether the call stays raw Commit (it does here), whether the pull-in term (deals dated after quarter end that close inside it) becomes the call, and what counts as Commit.
- Result on the synthetic data: replayed on three finished quarters, raw Commit had a mean error of 22.7% and the three weighted methods 23.5%, 18.9% and 16.1%. The gaps are smaller than the differences between the quarters, so none is shown to beat the reps' number. Commit deals closed in the quarter 51 of 148 times (34%).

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

- No weighted method clearly beat raw rep Commit on three finished quarters, so the call stays the reps' own number. Raw Commit's average error was 22.7%. Two weighted methods show lower averages (18.9% and 16.1%), but the gaps between methods are smaller than the differences between the three quarters.
- The weighted methods run low mostly because some deals dated after the quarter end close inside it. A team-level correction for that helped in some quarters and made one worse.
- The early-warning flags rank loss risk inside Commit, on 20 deals for the deal-level flags and 46 for all flags together. They do not separate deals that will slip from deals that will not, and most misses are losses, not delays. Of the 230 missed deals that were in the forecast with four or more weeks to go, deal-level flags sat on 60 and no flag of any kind sat on 143.
- An early-warning result that looked strong fell apart when it was measured by lead time and by kind of miss.
- In this data the reps' Commit category closes in the quarter 34% of the time (51 of 148 Commit deals), and one rep holds 67 of those 148 deals with 4 closed.
- Of 303 forecast deals, 237 missed their quarter. 107 of those slipped, and only 6 of the 107 later won.

![Error by weeks to quarter end](reports/charts/backtest_error_by_week.png)

## Limits

- Synthetic data for an invented company (Nethbrook, EUR), with behaviours planted in it. Nothing here is a claim about a real company or a real result.
- Not connected to a CRM. The write-back step in the diagram is described in `DESIGN.md` and is not built.
- Three finished quarters are too few for a probability range: a real range needs about eight.
- Some thresholds were set after the planted list had been read; the validation page says which.
- Snapshots show only that a date moved, so a real slip cannot be told from a catch-up push.
- Rep track records rest on small samples, so they are shown as counts and not multipliers.

## In a real stack

Open deals, expected close dates and forecast categories would come from the deal records in the CRM (HubSpot or Salesforce), and each weekly snapshot would be kept as a dated copy so that past forecasts can be replayed. The review pack would be shared with the VP Sales, and the write-back of close date, category and next step would go to the CRM. Revenue operations would own it, with sales leadership and finance.

## Run it

```
python workflows/forecast-and-pipeline/run.py
python -m pytest workflows/forecast-and-pipeline -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code.
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result.
- [notes/FINDINGS.md](notes/FINDINGS.md), [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md) and the [glossary](../../docs/GLOSSARY.md).
- [reports/REVIEW_PACK.md](reports/REVIEW_PACK.md), [reports/BACKTEST.md](reports/BACKTEST.md), [reports/CURRENT_QUARTER_CALL.md](reports/CURRENT_QUARTER_CALL.md).
