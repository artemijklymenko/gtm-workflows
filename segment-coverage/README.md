# Segment performance and coverage model

## Summary

This model helps a VP Sales and a CEO decide which account executives (AEs) cover which segments, and which segments are not earning their coverage.
It pulls every rate toward its segment average and recommends a change only when the evidence clears a stated bar.
On the synthetic data the default is no rep moves this cycle and one segment cut from 3 AEs to 2.
One year of data supports a segment-level finding and no rep-level finding: the watch list holds one cell, and shuffled owners produce a flag that often.

## Status

- The company, Nethbrook, is fictional. The data is synthetic, generated with behaviours planted on purpose.
- This is a planning model that runs once on a CSV export. It is not a live system and it claims no real-world result.
- The model was written without consulting the answer key (`data/PLANTED_PATTERNS.md`). That cannot be proven from git history, because the key was already in the repository when the build started. `config.yaml` did not change between the validation commit and the end of the first build. Every later change is in the change log.
- An independent review after the first build found that its headline exchange did not survive a check. A second review then found the watch list still read as near-certain next to a shuffle test that said it was barely above chance. This version is the result of those two rounds; the change log has each fix with before and after numbers.
- Python 3.12-compatible (run here on 3.13). Standard library plus PyYAML, matplotlib and pytest.

## Workflow

```mermaid
flowchart TD
  A["Closed deals and open pipeline"] --> B["Rep-by-segment cells with evidence labels"]
  B --> C["Mix-adjusted, shrunk rates (exact Beta)"]
  C --> D["Flags: both rates uncertain"]
  S["Bar chosen by a false-flag rule (shuffle test)"] --> D
  C --> E["Segment scorecard and sunset test"]
  D --> F["Watch list with counter-evidence"]
  D --> G["Optional line for managers"]
  E --> H["Segment action: 3 AEs to 2"]
  G --> I["Impact range (optional line only)"]
  D --> J["Checks: shuffled owners, colleague removed, mature deals, 72-setting grid, first three quarters"]
  F --> K["Decision memo"]
  H --> K
  I --> K
  J --> K
  K --> L["Review with the two sales managers"]
  L --> M["CRM changes: owner fields and routing rules"]
```

## Method

All thresholds live in `config.yaml`.

| Item | Rule |
|---|---|
| Deals that count | New business (inbound, SDR outbound, partner) created in the window and closed by 2026-11-30: 401 deals, 60 won. Pre-window deals are excluded because the lost ones are missing. Expansion is excluded. |
| Mix adjustment | Wins are scaled to what the rep would have won at the segment's average source mix. Source effects are estimated company-wide, not per segment. |
| Shrunk win rate | The cell is blended with its comparator as if 15 average deals were added (k = 15). A cell with 15 deals is half rep, half comparator. |
| Comparator | The segment's other reps, so the rep being judged is not part of the benchmark (leave-one-out). Their pooled record has its own uncertainty: their deals plus 10 pseudo-deals at the company rate. |
| Probability | The chance that the rep's true rate is above (or below) the other reps' true rate, with both rates uncertain, from an integration over the two Beta distributions. It describes the evidence, not the person. Shown as ">99%" or "<1%", never 100 or 0. |
| Evidence label | Strong: 25 or more closed deals. Moderate: 12 to 24. Thin: under 12. |
| Bar for a flag | At least 12 closed deals and 95 percent probability. The bar is the lowest of 80, 90, 95 and 97.5 percent at which shuffled owners flag at most 0.5 cells per run. A flag goes on the watch list. It moves nobody. |
| Sunset candidate | 80 percent or more probability that the segment is below the rate its source mix predicts (that rate is an estimate too), and bookings per slot under 60 percent of the company figure. |
| Constraints | 2 to 3 segments per AE, at least 2 AEs per kept segment, no AE on all three largest segments, manager teams within 2 slots of each other, at most 6 slot changes. These apply only to the optional line. |

Only 4 of 27 cells rest on 25 or more closed deals. In the heatmap, colour is the shrunk rate, the bar under each number is the evidence, and outlined cells are flagged.

![Heatmap of shrunk win rate](reports/charts/heatmap_shrunk_win_rate.png)

## Recommendation

1. No rep moves this cycle. 1 cell is flagged and it is a lead only.
2. Healthcare Mid-Market goes from 3 AEs to 2. It won 1 of 28 closed deals (3.6 percent, against 14.7 percent expected from its deal mix). The chance it is below that rate is 94 percent, counting the uncertainty in the expected rate.
3. Watch list: Sofie Dahl in Retail Mid-Market (9 of 23, above the other reps, more than 99 percent, still flagged without any one colleague). Judge it on new deals only, about 12 more closed deals.
4. No removal-side flag, so no optional line for managers.
5. No hiring call. The capacity view is descriptive.

Shuffling owners at random flags 0.2 cells per run with this rule; the real data shows 1. A shuffle flags at least one cell in 21 percent of runs, so the list is not distinguishable from chance and is shown only as things to watch.

The memo is `reports/COVERAGE_MEMO.md`. The detail is in `reports/PERFORMANCE_TABLES.md`.

## What breaks, and how it was found

The change log has the full list. The main findings:

- The first build's headline exchange was an artifact. It put an AE with no history in a segment on the strength of her overall record. 9 of her 16 wins are in one cell. Without it she has 7 wins against 6.5 expected. The "98 percent" behind it was an unshrunk one-sided figure. The independent review caught this. The inferred tier and the exchange are removed.
- The comparator included the rep being judged. A leave-one-out comparator fixed that.
- The first fix replaced one overconfident comparison with another. The other reps' rate was treated as a known number, although it rests on a few dozen deals. The shuffle test caught it: about 2.4 cells flagged by chance against 4 observed, and at least one flag in 92 percent of shuffles, yet the list printed 95 to 100 percent. Both rates are now uncertain. At the same 90 percent bar the list fell from 4 cells (Dahl, Ferrer, Krol, Lambert) to 3.
- The bar was a judgement call. It is now set by a stated target: at most 0.5 chance flags per shuffled run. Chance flags per run at 80, 90, 95 and 97.5 percent: 3.8, 0.8, 0.2 and 0.06. The rule picks 95 percent. The list falls to one cell (Dahl). Ferrer (92 percent) and Krol (93 percent) fall below the bar.
- A normal approximation understated the tails. Probabilities use the exact Beta distribution, tested against hand values and numerical integration.
- "No hire" was built into the calibration: capacity is each AE's own 75th percentile load in the same year, so loads sit near 1 by construction. The hiring call is removed.
- The first bar flagged noise: at an 80 percent bar, at least one flag in 95 percent of shuffles on the first comparison.
- Safeguards now: shuffled owners flag 0.07 cells below and 0.16 above per run (observed 0 and 1), and the full rule proposes a slot change in none of 400 shuffles (observed: none).
- The shrinkage strength is not pinned down. The likelihood scan over k peaks at 10 and fits 5 to 20 against the other reps. Against the whole segment it is flat from 10 upward.
- Sensitivity. 72 settings (shrinkage 5 to 60, false-flag target 0.25, 0.5 and 1.0, minimum deals 10 to 16, with and without leave-one-out). Dahl is flagged in 72, Krol in 25, Ferrer in 7, Lambert in 4. Any slot change appears in 7 of 72, all with the whole-segment comparator.
- Stability. On the first three quarters (275 of 401 deals) the sunset flag covered Healthcare Mid-Market and Logistics Enterprise. Only Healthcare Mid-Market holds for the full year. Dahl's flag holds on the first three quarters and on the mature cohort (deals created by 2026-03-31).
- Earlier build bugs: the first assignment rule found no valid move, the starved-segment test used EUR pipeline instead of the share of deals created, and two edge cases divided by zero in partial runs. All are logged.
- About 196 new-business deals are still open and excluded from every rate, so the closed sample leans toward faster deals.

## What was cut and why

- The inferred tier (adding an AE to a segment on a rep-level record). The record rested on one cell and the validation key shows no planted effect for that pair.
- The hiring call. The data has no quota, no forward pipeline and no deal-size weighting.
- The knock-on swap and the SDR outbound pause. Healthcare Mid-Market outbound won 1 of 13, above the company outbound rate.
- The cycle ratio, size-band comparison and average-deal-size shrinkage. No decision used them.
- Wilson intervals, the normal approximation, and a handful of wrappers.
- An optimisation solver, machine learning, and account-level territory balancing.

## Tests

137 tests, pytest, in `tests/`.

- Unit tests on small hand-made fixtures with hand-computed values: Beta probabilities, the mix adjustment, leave-one-out, the scorecard, each constraint, assignment, capacity, impact, the null test.
- Config tests: each setting (evidence bar, shrinkage, minimum deals, comparator) is changed on a fixture and the output must move.
- A test that a thin cell can never be part of a move, tests of the two-sided probability (identical distributions give 0.5, swap gives one minus, a huge comparator reproduces the one-sided answer), and tests of the bar-selection rule.
- Regression tests that pin headline numbers on the committed data.
- Report and chart tests: the memo starts with the recommendation, has no em dash, every chart link resolves, heatmap outlines equal the watch list.

## Validation scorecard

`VALIDATION.md` compares the model with the planted behaviours, written after the model was committed.

| Result at the stated bar (95 percent) | Pairs |
|---|---|
| Recovered | 1 |
| Not enough evidence | 15 |
| Wrong | 0 |

16 planted rep-by-segment pairs (10 strong, 6 weak). The one flagged cell (Dahl in Retail Mid-Market) is a planted effect in the flagged direction. At an 80 percent bar the model recovers 4 (adding Ferrer, Krol and Lambert), but that bar flags 3.8 cells per run by chance. Pooled, the strong pairs won 22.4 percent and the weak pairs 10.0 percent, so the effect is real but mostly invisible cell by cell. Healthcare Mid-Market, the weak segment, was recovered. For a true effect the model says "not enough evidence" rather than a wrong answer.

## Run it yourself

```
pip install pyyaml matplotlib pytest
python segment-coverage/run.py
python -m pytest segment-coverage/tests -q
python segment-coverage/validate.py
```

`run.py` rewrites `reports/` from `data/out/*.csv` and takes about 75 seconds (the shuffle tests). `validate.py` rewrites `VALIDATION.md`. The data files and `company/` are not modified.

| File | Purpose |
|---|---|
| `DESIGN.md` | The design page, with dated amendments |
| `config.yaml` | Every threshold |
| `segcov/` | The model: statistics, cells, scorecard, assignment, checks, null test, charts, reports |
| `reports/` | Memo, tables and charts, generated |
| `VALIDATION.md` | Comparison with the planted behaviours |
| `CHANGELOG.md` | Every change in order, including what broke |

Built with an AI coding assistant. The change log lists every change in order.
