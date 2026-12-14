# Design: one set of funnel numbers with one definition each

Written before any code. Later changes are recorded in the amendments section at the end.

## The business problem

1. Marketing, sales and finance each report a different win rate for the same quarter. Every pipeline review starts with ten minutes on whose number is right.
2. The data is not the cause. The definitions are: which deals count, from which date, and what "lost" means for a deal that is still open.
3. The most common funnel mistake is reading the win rate of deals created last month. Most of them have not closed yet, so the figure looks terrible and means nothing.
4. A head of revenue operations needs one weekly page where every number has exactly one definition, a change is only called a change when the sample supports it, and nobody can produce a second win rate from the same pack.
5. The build is a weekly funnel pack for an invented company (Nethbrook) on top of a metric dictionary. The dictionary is code. Every table in the pack reads from it, and a test fails if two tables disagree.

## The workflow on one page

```mermaid
flowchart TD
  A["Shared data: deals, stage history,<br/>weekly snapshots, reps, segments"] --> B["Freshness check:<br/>refuse to build if stale or a week is missing"]
  S["Channel spend by month<br/>(generated input)"] --> S2["Spend checks:<br/>quarantine bad rows"]
  B --> C["Load and validate rows,<br/>quarantine bad ones"]
  S2 --> D
  C --> D["Maturity rule from the<br/>observed cycle length"]
  D --> E["Metric dictionary:<br/>one function per metric"]
  E --> F["Stage funnel, cohort table,<br/>what changed, leaks, sources"]
  F --> G["Facts registry:<br/>each figure computed once"]
  G --> H["Weekly pack, charts,<br/>METRIC_DICTIONARY.md"]
  G --> I["Consistency checks:<br/>repeated figures, sums, stage counts"]
  I --> J["Pack is written only if checks pass"]
```

## Inputs and outputs

| Input | Where | Used for |
|---|---|---|
| `deals.csv` | `data/out/` | The population, outcomes, amounts, dates, owners |
| `deal_stage_history.csv` | `data/out/` | Stage reach, time in stage, skipped and backward moves |
| `deal_snapshots_weekly.csv` | `data/out/` | Freshness check, coverage as it stood 13 weeks ago |
| `reps.csv`, `segments.csv`, `accounts.csv` | `data/out/` | Quota, labels, segment check on each deal |
| `channel_spend_monthly.csv` | `inputs/` (generated here, own seed) | Cost per opportunity, cost per won deal, payback |

| Output | Where |
|---|---|
| Weekly pack for the last Monday in the window | `reports/FUNNEL_PACK_2026-11-30.md` |
| Metric dictionary | `reports/METRIC_DICTIONARY.md`, from `metrics.yaml` |
| Charts: stage funnel, cohort heat table, naive against matured win rate | `reports/charts/*.png` |
| Every displayed figure with its fact id | `out/pack_facts.json` |
| Rows refused with a reason | `out/quarantine.csv` |
| Reconciliation with two earlier builds, and the planted-pattern check | `notes/VALIDATION.md` |

## The population

New business: deals with `cohort = in_window` and `source` in inbound, outbound_sdr, partner. Reasons:

- Deals lost before the window are not in the data, so `pre_window` deals are survivors and would inflate every rate.
- `legacy_customer` rows are one won deal per old customer. They have no lost counterpart.
- Expansion deals sell to existing customers, win about half the time and carry no channel spend. Mixing them in hides the new-business rate. They are counted once in the pack (a footnote) and left out of every rate.
- The coverage metric is the exception. It looks at all open pipeline, because every open deal is competing for the same quota. The metric entry says so.

## The rules and their defaults

All values are in `config.yaml`. Each has a reason.

| Rule | Default | Reason |
|---|---|---|
| Maturity age | 90th percentile of days from creation to close over resolved new-business deals (207 days on this data) | A cohort should be called mature only when nearly every deal that will close has closed. The percentile is read from the data, not guessed. It is biased low, because deals still open are not in it. The pack says so. |
| A creation month is mature | Last day of the month plus the maturity age is on or before the as-of date | Every deal in the cohort is then at least as old as the maturity age. |
| Win rate (by count) | Won deals divided by all deals created in the cohort, mature cohorts only | One denominator for every cohort age. A deal that is still open counts as not won. This is also what the company's own 120-day rule would do to a deal with no reply. |
| Win rate (by value) | Amount of won deals divided by amount of all deals created in the cohort, mature cohorts only | The same population as the count version, so the two can be compared. Amount is the latest amount on the deal. |
| What "lost" means for an open deal | Nothing. An open deal is open. After 120 days with no stage change it is marked stale and counted in its own line | The recorded outcome is the only fact. A stale count shows how much of the open figure is dead weight without changing the rate. |
| Stage conversion | Reached the next stage divided by reached this stage, mature cohorts only. "Reached" means the highest stage ever recorded, so a skipped or repeated stage cannot break a count | A skipped stage would otherwise make the next conversion exceed 100 percent. |
| Period | Last 3 calendar months against the 3 before. For cohort-based metrics, the latest 2 mature creation months against the 2 before | Three months gives enough deals for creation counts. Cohort metrics can only use months that have matured, so they sit earlier. |
| Change guard | Called a change only if both periods have at least 20 deals, the relative change is at least 10 percent, and the difference clears 1.96 standard errors (counts and rates) or its 95 percent bootstrap interval excludes zero (means, medians, totals, ratios) | Stops small samples from raising false alarms. Otherwise the pack says "no clear change" and gives the reason. |
| Thin cell | Fewer than 20 deals entering the stage | Below this a conversion moves by 5 points per deal. Thin cells are shown in the funnel tables and left out of the leak finder. |
| Leak ranking | Gap to the rest of the funnel in points, times the open pipeline now sitting in that cell, in EUR | Ranks by money at stake, not by the size of a gap on few deals. |
| Pipeline created | Sum of the amount on the first stage-history row of deals created in the period | The amount at creation, so later revisions do not move old months. |
| Average deal size | Mean amount of won deals by close date in the period | Anchored on the close date because it describes what was sold. |
| Sales cycle length | Median days from creation to close for won deals closed in the period | A median, because a few long deals dominate a mean. |
| Pipeline coverage | Open pipeline (all open deals) with an expected close date in the next calendar quarter, divided by a quarter of the current annual quota | The quota file has no 2027 figures, so the 2026 quotas carry forward. Stated as an assumption. |
| Sales velocity | Opportunities per day in the period times matured win rate by count times average deal size, divided by median cycle days, in EUR per day | The standard form. It mixes date anchors, so it has no change call of its own. Its four inputs each have one. |
| Source mix | Share of opportunities created by source in the period | Anchored on creation. |
| Cost per opportunity | Spend divided by opportunities created, by source, over mature creation months with a clean spend row | Spend and opportunities must cover the same months. |
| Cost per won deal | The same spend divided by deals won from those creation months | Matured cohorts only, so wins are not missing. |
| Payback months | Cost per won deal divided by monthly gross profit of an average won deal (average won amount over 12, times a gross margin of 75 percent) | The margin is an assumption for decision, listed below. |

## What "working" means

Each item becomes a test.

1. The metric dictionary file has one entry per function in the code and one function per entry. No metric name is repeated.
2. Win rate by count and win rate by value are two names. No metric is called just "win rate".
3. The maturity age equals the 90th percentile of resolved cycle days, recomputed by a second implementation in the tests.
4. A cohort is mature exactly when its last day plus the maturity age is on or before the as-of date. Boundary days are tested.
5. Win rate for the mature cohorts equals a second, separately written calculation straight from the raw rows.
6. The naive win rate of the latest three creation months is lower than the matured rate, and the pack shows both figures and the difference.
7. Stage reach counts equal counts rebuilt from the raw stage history.
8. Skipped and backward moves are counted. A fixture with one of each shows them in the output, and a skipped stage does not push a conversion over 100 percent.
9. Counts by segment, by source and by rep each sum to the overall figure for the same stage.
10. The last observed cell of each mature cohort in the cohort table equals that cohort's win rate in the headline pool.
11. Cohort cells that sit before the maturity age are marked, and cells that have not happened yet are blank.
12. The change guard: a difference on fewer than 20 deals, or under 10 percent, or inside the noise, is reported as "no clear change" with its reason. A clear difference on a large sample is reported as a change. At least one real case on the data shows the guard stopping a false alarm, and the pack names it.
13. The leak finder never returns a cell below the minimum sample, and ranks by EUR at stake.
14. Source economics use only months with exactly one valid spend row. A missing, duplicated with different values, non-numeric or negative spend row removes that source-month and the pack lists it.
15. Every figure in the pack is registered once with a fact id. Every repeat of that id shows the same text. Every registered text appears in the pack.
16. The pack is not written when a consistency check fails, and the failing check is named.
17. The freshness check refuses a build when the latest snapshot is older than 7 days before the pack date, or when a Monday is missing between the first and last snapshot, and says which.
18. The pipeline never reads the `answer/` folder. A source scan and a run with the folder moved away both prove it.
19. Two runs give byte-identical files (charts excepted).
20. The README, the dictionary file and the pack agree: every number in the README comes from a file the run wrote.
21. The doc style rules hold: no em or en dashes, no first person, no real product names.

## When an input is missing, late, duplicated or malformed

| Situation | What happens |
|---|---|
| A shared file is missing or empty | Stops with one plain message naming the file. No traceback, no pack. |
| A required column is missing | Stops with the file and the column name. |
| A deal row has a bad date, a non-numeric or non-positive amount, an unknown stage, source, cohort or outcome | The row goes to `out/quarantine.csv` with the reason. The deal is out of every table. The pack shows the count. |
| A deal id appears twice | The first row stays. Later rows are quarantined. |
| A deal has no stage history, or the history ends in a stage that disagrees with the outcome | The deal is quarantined for the funnel and counted in the data-quality line. |
| A history row names an unknown deal, has a bad timestamp, or repeats a deal and sequence number | Quarantined with the reason. |
| Stage history timestamps go backwards in time | The deal is kept, the anomaly is counted. |
| Snapshots older than expected, or a Monday missing | The pack refuses to build and says what is wrong. |
| Spend file missing | The pack still builds. The source economics section says spend is unavailable. |
| Spend row missing, duplicated with different values, non-numeric or negative | The row is quarantined. The source-month is dropped from the economics and listed. |
| Spend row repeated exactly | Counted once. |
| A deal's segment disagrees with its account | Quarantined for the funnel. |

## Left out, and why

- Forecasting. `forecast-and-pipeline` does it.
- Rep and segment coverage decisions. `segment-coverage` does it.
- A win-rate projection for immature cohorts. It would be a second win rate. The pack shows the matured figure and says which cohorts have not earned one yet.
- Multi-touch attribution. The data has one source per deal.
- Currency conversion. All amounts are EUR.
- A change test for sales velocity and coverage. They are composites or points in time. Their inputs are tested.
- Weekly snapshots as a source of stage history. They are used for the freshness check and for coverage 13 weeks ago.

## Decisions a team would need to make

Collected in the README. The first list: the maturity percentile, whether stale open deals should be counted as lost, the gross margin, whether coverage should use the next quarter or the current one, and the thresholds of the change guard.

## Amendments made while building

Calls made without anyone to ask. Each is recorded here with its reason.

1. **Leak finder gained an end-to-end table.** The step-level test excluded the weakest segment, because its worst step (Negotiation to Closed Won) is reached by fewer than 20 deals. An end-to-end view (Discovery to Closed Won, same thin-cell rule) was added so a segment that fails late is still visible. It was added after the planted-pattern notes had been read, so the planted-segment check in `notes/VALIDATION.md` is not a blind test of the leak finder. The step-level thin rule was not relaxed.
2. **Pipeline coverage has no sample test.** Its prior figure is the weekly snapshot 13 weeks before the pack date, for the quarter that followed it. A point in time is not a sample, so the pack shows both levels and makes no change call.
3. **Sales velocity has no change call**, and the pack says why. It pools the win rate over all mature months for both periods so that the two figures differ only in volume, deal size and cycle.
4. **Win rate by value uses the latest amount on each deal**, not the amount at creation, so a lost deal is valued at the last estimate it had. Pipeline created uses the creation amount.
5. **A cell is "past the maturity age"** when the end of its age month is at least the maturity age after the end of the creation month. Cells inside that age are italic. This marks the rising part of each row. The matured figure is the last cell of a mature row.
6. **Spend is generated from deal volumes** (a fixed monthly part plus a cost per opportunity, with noise) so cost per opportunity looks plausible. The cost levels are invented and sit in `config.yaml`.
7. **The spend problems are planted inside the mature window** (a missing month, a conflicting duplicate) so that the economics have to drop months. Two more (a negative value, a non-numeric value) sit outside it, because the pack should still list them.
8. **Rows that fail a check go to `out/quarantine.csv`** and the pack builds on the rest. A whole input that is unusable stops the build instead.
9. **The pack refuses to write if a consistency check fails**, and the failing check is named. The check is run on the finished tables, not on the code that built them.
