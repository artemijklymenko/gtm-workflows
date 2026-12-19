The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

This model helps a VP Sales and a CEO decide which account executives (AEs) cover which segments, and which segments are not earning their coverage. It separates what the numbers support from the judgment call a sales leader still has to make.

It pulls each rep's win rate toward the rate of the other reps in the same segment, and recommends a change only when the evidence clears a stated bar. The evidence bar is how sure the model must be before it recommends acting. Anything under the bar is shown as a lead or a watch item, not as a finding.

## Limits

- **Synthetic data on an invented company.** Nethbrook is fictional and the data was generated with behaviours planted on purpose. The model claims no real-world result.
- **A planning model, not a live system.** It runs once on a CSV export. Nothing is connected to a CRM.
- **One year of data is thin.** It points to one segment. One rep-by-segment cell is on a watch list and cannot be told apart from chance. Even the segment evidence stops just short of the bar. The rule that sets the bar was written after the answer key was read, so the bar was not fixed in advance of the key (see [VALIDATION.md](../notes/VALIDATION.md)).
- The first analysis was written without consulting the answer file, but that cannot be proven from the git history, because the file was in the repository throughout. See [VALIDATION.md](../notes/VALIDATION.md).
- Terms are explained in the [glossary](../../../docs/GLOSSARY.md).

## The workflow on one page

```mermaid
flowchart TD
  A["Closed deals and open pipeline"] --> B["Rep-by-segment cells with evidence labels"]
  B --> C["Mix-adjusted, shrunk rates (exact Beta)"]
  C --> D["Flags: both rates uncertain"]
  S["Rep bar chosen by a false-flag rule (shuffled owners)"] --> D
  C --> E["Segment scorecard and sunset test"]
  S2["Segment bar chosen by a false-flag rule (shuffled outcomes within source)"] --> E
  D --> F["Watch list with counter-evidence"]
  D --> G["Optional line for managers"]
  E --> H["Segment finding: a cut only if the bar is cleared, otherwise a lead"]
  G --> I["Impact range (optional line only)"]
  D --> J["Checks: shuffled owners, colleague removed, mature deals, 72-setting grid, first three quarters"]
  F --> K["Decision memo"]
  H --> K
  I --> K
  J --> K
  K --> L["Review with the two sales managers"]
  L --> M["CRM changes: owner fields and routing rules"]
```

## What it found

- **No rep move and no segment cut.** Every rep-by-segment comparison is either too thin or below the evidence bar, except one flagged cell that stays on a watch list.
- **One segment is a lead, not a finding.** Healthcare Mid-Market won 1 of 28 closed deals, against 14.7% expected from its deal mix. The chance that its true rate is below that is 94%, under the bar of 95%, so the model describes it in full and does not act on it.
- **The watch list holds one cell, and it is not distinguishable from chance.** Shuffling the deal owners flags at least one cell in about 1 of 5 runs (20%). It is shown as something to watch, and it moves nobody.
- **Most cells rest on little evidence.** Only 4 of 27 rep-by-segment cells have 25 or more closed deals.
- **The last step is a judgment call and stays with a person.** Reducing Healthcare Mid-Market from 3 AEs to 2 is cheap and reversible, and a VP could defensibly do it at a lower bar. The model does not make that call. It is set out below.

The memo is [reports/COVERAGE_MEMO.md](../reports/COVERAGE_MEMO.md) and the detail is in [reports/PERFORMANCE_TABLES.md](../reports/PERFORMANCE_TABLES.md). How the first headline was wrong and was removed is under "What breaks, and how it was found" below.

## How this version came about

- This is a planning model that runs once on a CSV export. `config.yaml` did not change between the validation commit and the end of the first build. Every later change is in the change log.
- An independent review after the first build found that its headline exchange did not survive a check. A second review then found the watch list still read as near-certain next to a shuffle test that said it was barely above chance. A shuffle test re-runs the rule after giving the deals to random owners, to count how many flags chance alone produces. A third pass (2026-12-01) found places where the documents, the memo and the code disagreed, and calibrated the segment-level test the same way as the rep-level one. That pass changed the segment recommendation, from a cut to a lead. This version is the result of those rounds; the change log has each fix with before and after numbers.
- Python 3.12-compatible (run here on 3.13). Standard library plus PyYAML, matplotlib and pytest.

## Method

All thresholds live in `config.yaml`.

| Item | Rule |
|---|---|
| Deals that count | New business (inbound, SDR outbound, partner) created in the window and closed by 2026-11-30: 401 deals, 60 won. The data holds 463 closed in-window deals across all sources; the other 62 are expansion deals and are excluded. Pre-window deals are excluded because the lost ones are missing. |
| Mix adjustment | Both sides of a comparison are put on the segment's average source mix: the rep's wins and the other reps' wins are each scaled to it. Source effects are estimated company-wide, not per segment. |
| Quota | `reps.csv` has an annual quota per AE and the loader reads it. This model does not use it: it judges win rates and coverage, not attainment. An attainment column was left out of the per-rep table, because from the in-scope deals it would understate bookings (no pre-window deals, no expansion) and the data does not say what the quota covers. |
| Shrunk win rate | The cell is blended with its comparator as if 15 average deals were added (k = 15). A cell with 15 deals is half rep, half comparator. |
| Comparator | The segment's other reps, so the rep being judged is not part of the benchmark (leave-one-out). Their pooled record has its own uncertainty: their deals plus 10 pseudo-deals at the company rate. |
| Probability | The chance that the rep's true rate is above (or below) the other reps' true rate, with both rates uncertain, from an integration over the two Beta distributions (the standard way to describe how uncertain a win rate is). It describes the evidence, not the person. Shown as ">99%" or "<1%", never 100 or 0. |
| Evidence label | Strong: 25 or more closed deals. Moderate: 12 to 24. Thin: under 12. |
| Bar for a flag | At least 12 closed deals and 95 percent probability. The bar is the lowest of 80, 90, 95 and 97.5 percent at which shuffled owners flag at most 0.5 cells per run (a false-flag rule: owners are shuffled at random and the rule is re-run, so the flags it raises are the ones chance alone produces). A flag goes on the watch list. It moves nobody. |
| Sunset candidate | The probability that the segment is below the rate its source mix predicts (that rate is an estimate too) reaches the segment bar, and bookings per slot are under 60 percent of the company figure. The segment bar is the lowest of 80, 90, 95 and 97.5 percent at which outcomes shuffled among closed deals of the same source flag at most 0.25 segments per run. It is 95 percent. A segment at 90 percent or more but under the bar is a lead: described in full, never acted on. |
| Bookings per slot | A description, and a second guard on the sunset test. It is not a trigger for "watch": it reflects deal size as much as skill (Field Services SMB and Retail Mid-Market book little per slot because their deals are small, while they win at or above their predicted rate). |
| Constraints | 2 to 3 segments per AE, at least 2 AEs per kept segment, no AE on all three largest segments, manager teams within 2 slots of each other, at most 6 slot changes. These apply only to the optional line. |

Only 4 of 27 cells rest on 25 or more closed deals. In the heatmap, colour is the shrunk rate, the bar under each number is the evidence, and outlined cells are flagged.

![Heatmap of shrunk win rate](../reports/charts/heatmap_shrunk_win_rate.png)

## Recommendation

1. No rep moves this cycle. 1 cell is flagged and it is a lead only.
2. The model does not recommend cutting any segment. Healthcare Mid-Market is a lead: it won 1 of 28 closed deals (3.6 percent, against 14.7 percent expected from its deal mix). The chance it is below that rate is 94 percent, counting the uncertainty in the expected rate, and the calibrated segment bar is 95 percent. A cut to 2 AEs would be 1 slot dropped and none added (each of its three AEs covers three segments, so each keeps two after leaving).
3. Watch list: Sofie Dahl in Retail Mid-Market (9 of 23, above the other reps, more than 99 percent, still flagged without any one colleague).
4. Check each quarter with a light re-run; make a judgment only once enough new closed deals exist: about 12 for the Dahl cell (about 3 quarters) and about 12 in Healthcare Mid-Market (about 2 quarters).
5. No removal-side flag, so no optional line for managers.
6. No hiring call. The capacity view is descriptive.

Shuffling owners at random flags 0.2 cells per run with this rule; the real data shows 1. A shuffle flags at least that many in 20 percent of runs, so the list is not distinguishable from chance and is shown only as things to watch.

JUDGMENT CALL, separate from the model's findings. The rule says the segment evidence (94 percent) is under the bar (95 percent), so the model does not recommend the cut. A VP could still reduce Healthcare Mid-Market from 3 AEs to 2, and that is defensible: an evidence bar should depend on what it costs to be wrong, and the two bars are each set by a false-flag rule and both land on 95 percent, and neither rule weighs what a wrong call costs.

The step is cheap and reversible. The three covering AEs won 0 of 25 closed deals; the segment's one win went to an AE who does not cover it; deals created are 8.7 percent of the total against 15 percent of slots; the 24 open deals are worth about EUR 21,000 to EUR 86,000 weighted and finish with their owners. Moving a person or closing the segment is not cheap or reversible.

A lower bar for a cheap, reversible step is a legitimate choice, but a person must make it and write it down; it is not in the model. What would settle it: about 12 new closed deals in the segment (about 2 quarters). Meanwhile watch inbound conversion (0 of 14 where about 3 were expected) and loss reasons. The model does not make this call.

The earlier recommendation, a cut of Healthcare Mid-Market from 3 AEs to 2, rested on a segment test of 80 percent that had never been checked against chance, while the rep-level bar had. With the segment test calibrated the same way (outcomes shuffled within source, at most 0.25 chance flags per run), the segment clears 94 percent against a bar of 95 percent. The finding does not hold at the calibrated bar. The model's evidence still points the same way (low win rate, thin pipeline, many "no decision" losses), so it stays a lead and the cut is an open decision.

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
- Safeguards now: shuffled owners flag 0.07 cells below and 0.15 above per run (observed 0 and 1), and the full rule proposes a slot change in none of 400 shuffles (observed: none).
- The segment test had no such calibration. Calibrating it the same way as the rep test removed the model's only action. What remains is a judgment call, made by a person (the VP), and the memo says so.
- (Details.) The segment test had no such calibration. A shuffle of outcomes within source (each deal keeps its segment and source, so every segment's expected rate stays its mix-predicted rate) flags 0.94, 0.32, 0.08 and 0.02 segments per run at 80, 90, 95 and 97.5 percent. At the target of 0.25 the rule picks 95 percent. Healthcare Mid-Market (94 percent) misses it. Logistics Enterprise (80 percent) is not close.
- The rep side of each comparison used mix-adjusted wins and the comparator side raw wins. Both sides now use the segment's average source mix. The watch list did not change, the rep-level chance flags per run moved by 0.1 or less (3.7, 0.9, 0.2 and 0.06), the validation scorecard did not change, and the sensitivity counts moved (below).
- The shrinkage strength is not pinned down. The likelihood scan over k peaks at 10 and fits 5 to 20 against the other reps. Against the whole segment it is flat from 10 upward.
- Sensitivity. 72 settings (shrinkage 5 to 60, false-flag target 0.25, 0.5 and 1.0, minimum deals 10 to 16, with and without leave-one-out). Every cell flagged in at least one setting: Sofie Dahl in Retail Mid-Market 72, Mateusz Krol in Field Services Mid-Market 26, Lucia Ferrer in Field Services Mid-Market 9, Hugo Lambert in Retail Mid-Market 7, Alina Rusu in Healthcare Mid-Market 1. Any slot change appears in 1 of 72 (Rusu out of Healthcare Mid-Market, with the whole-segment comparator, k = 30 and an 80 percent bar).
- Stability. On the first three quarters (275 of 401 deals) no segment is a sunset candidate: Healthcare Mid-Market is starved (under the lead level) and Logistics Enterprise is a lead. On the full year Healthcare Mid-Market is a lead and Logistics Enterprise is not. Dahl's flag holds on the first three quarters and on the mature cohort (deals created by 2026-03-31).
- Earlier build bugs: the first assignment rule found no valid move, the starved-segment test used EUR pipeline instead of the share of deals created, and two edge cases divided by zero in partial runs. All are logged.
- About 196 new-business deals are still open and excluded from every rate, so the closed sample leans toward faster deals.

## What was cut and why

- The inferred tier (adding an AE to a segment on a rep-level record). The record rested on one cell and the validation key shows no planted effect for that pair.
- The hiring call. The data has a quota per AE, which this model does not use (it judges win rates and coverage, not attainment). It has no forward pipeline and no deal-size weighting, and capacity is calibrated on each AE's own load in the same year.
- The knock-on swap and the SDR outbound pause. Healthcare Mid-Market outbound won 1 of 13, above the company outbound rate.
- The cycle ratio, size-band comparison and average-deal-size shrinkage. No decision used them.
- Wilson intervals, the normal approximation, and a handful of wrappers.
- An optimisation solver, machine learning, and account-level territory balancing.

## Tests

156 tests, pytest, in `tests/`.

- Unit tests on small hand-made fixtures with hand-computed values: Beta probabilities, the mix adjustment, leave-one-out, the scorecard, each constraint, assignment, capacity, impact, the null test.
- Config tests: each setting (evidence bar, shrinkage, minimum deals, comparator) is changed on a fixture and the output must move.
- A test that a thin cell can never be part of a move, tests of the two-sided probability (identical distributions give 0.5, swap gives one minus, a huge comparator reproduces the one-sided answer), and tests of the bar-selection rule.
- Regression tests that pin headline numbers on the committed data.
- Report and chart tests: the memo starts with the recommendation, has no em dash, every chart link resolves, heatmap outlines equal the watch list, no report prints a probability as 100 or 0 percent, the memo has no double full stop when an optional line exists, and the slot counts are computed (a cut of a segment whose AEs all cover three segments is 1 dropped and 0 added).
- Segment-level tests: the shuffle keeps each deal's segment and source and each source's number of wins, the segment bar table is repeatable and the rule picks the lowest candidate that meets the target, bookings per slot alone never sets a status.

## Validation scorecard

`notes/VALIDATION.md` compares the model with the planted behaviours, written after the model was committed.

| Result at the stated bar (95 percent) | Pairs |
|---|---|
| Recovered | 1 |
| Not enough evidence | 15 |
| Wrong | 0 |

16 planted rep-by-segment pairs (10 strong, 6 weak). The one flagged cell (Dahl in Retail Mid-Market) is a planted effect in the flagged direction. At an 80 percent bar the model recovers 4 (adding Ferrer, Krol and Lambert), but that bar flags 3.7 cells per run by chance.

Pooled, the strong pairs won 22.4 percent and the weak pairs 10.0 percent, so the effect is real but mostly invisible cell by cell. Healthcare Mid-Market, the planted weak segment, is found as a lead and not recovered at the calibrated segment bar (94 percent against 95 percent); at the earlier 80 percent test it would have been.

The bar rule that moved both bars stricter was introduced after the key had been read, so the bars are not fixed in advance of the key; `notes/VALIDATION.md` says so. For a true effect the model says "not enough evidence" rather than a wrong answer.

## Run it yourself

```
pip install -r workflows/segment-coverage/requirements.txt
python workflows/segment-coverage/run.py
python -m pytest workflows/segment-coverage/tests -q
python workflows/segment-coverage/validate.py
```

`run.py` rewrites `reports/` from `data/out/*.csv` and takes about 75 seconds (the shuffle tests). `validate.py` rewrites `notes/VALIDATION.md`. The data files and `company/` are not modified.

| File | Purpose |
|---|---|
| `DESIGN.md` | The design page, with dated amendments |
| `config.yaml` | Every threshold |
| `segcov/` | The model: statistics, cells, scorecard, assignment, checks, null test, charts, reports |
| `reports/` | Memo, tables and charts, generated |
| `notes/VALIDATION.md` | Comparison with the planted behaviours |
| `notes/CHANGELOG.md` | Every change in order, including what broke |
