# Segment performance and coverage model

## Summary

This model helps a VP Sales and a CEO decide which account executives (AEs) cover which segments, and which segments are not earning their coverage.
It pulls every rate toward its segment average and recommends a change only when the evidence clears a stated bar.
On the synthetic data the default is no rep moves this cycle, one segment cut from 3 AEs to 2, and a watch list of 4 rep-by-segment cells with the counter-evidence beside each.

## Status

- The company, Nethbrook, is fictional. The data is synthetic, generated with behaviours planted on purpose.
- This is a planning model that runs once on a CSV export. It is not a live system and it claims no real-world result.
- The model was written without consulting the answer key (`data/PLANTED_PATTERNS.md`). That cannot be proven from git history, because the key was already in the repository when the build started. `config.yaml` did not change between the validation commit and the end of the first build. Every later change is in the change log.
- An independent review after the first build found that its headline exchange did not survive a check. This version is the result of nine fixes; the change log has each one with before and after numbers.
- Python 3.12-compatible (run here on 3.13). Standard library plus PyYAML, matplotlib and pytest.

## Workflow

```mermaid
flowchart TD
  A["Closed deals and open pipeline"] --> B["Rep-by-segment cells with evidence labels"]
  B --> C["Mix-adjusted, shrunk rates (exact Beta)"]
  C --> D["Flags against the segment's other reps"]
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
| Comparator | The segment's other reps, so the rep being judged is not part of the benchmark (leave-one-out). |
| Probability | The exact Beta probability that the true rate is above or below the comparator. It describes the evidence, not the person. |
| Evidence label | Strong: 25 or more closed deals. Moderate: 12 to 24. Thin: under 12. |
| Bar for a flag | At least 12 closed deals and 90 percent probability. A flag goes on the watch list. It moves nobody. |
| Sunset candidate | 80 percent or more probability that the segment is below the rate its source mix predicts, and bookings per slot under 60 percent of the company figure. |
| Constraints | 2 to 3 segments per AE, at least 2 AEs per kept segment, no AE on all three largest segments, manager teams within 2 slots of each other, at most 6 slot changes. These apply only to the optional line. |

Only 4 of 27 cells rest on 25 or more closed deals. In the heatmap, colour is the shrunk rate, the bar under each number is the evidence, and outlined cells are flagged.

![Heatmap of shrunk win rate](reports/charts/heatmap_shrunk_win_rate.png)

## Recommendation

1. No rep moves this cycle. 4 cells are flagged and none is acted on.
2. Healthcare Mid-Market goes from 3 AEs to 2. It won 1 of 28 closed deals (3.6 percent, against 14.7 percent expected from its deal mix). Inbound won 0 of 14.
3. Watch list: Sofie Dahl and Lucia Ferrer (above their colleagues), Mateusz Krol and Hugo Lambert (below). Judge them on new deals only, about 12 more closed deals each.
4. Optional, for managers: the two below-side cells, with the replacement chosen by managers. No relocation satisfies every constraint on its own.
5. No hiring call. The capacity view is descriptive.

The memo is `reports/COVERAGE_MEMO.md`. The detail is in `reports/PERFORMANCE_TABLES.md`.

## What breaks, and how it was found

The change log has the full list. The main findings:

- The first build's headline exchange was an artifact. It put an AE with no history in a segment on the strength of her overall record. 9 of her 16 wins are in one cell. Without it she has 7 wins against 6.5 expected. The "98 percent" behind it was an unshrunk one-sided figure. The independent review caught this. The inferred tier and the exchange are removed.
- The comparator included the rep being judged. A leave-one-out comparator fixed that.
- A normal approximation understated the tails. Probabilities now use the exact Beta distribution, tested against hand values and numerical integration.
- "No hire" was built into the calibration: capacity is each AE's own 75th percentile load in the same year, so segment loads sit near 1 by construction. The hiring call is removed.
- The first bar flagged noise. A permutation test (shuffle owners within each segment) showed an 80 percent bar flagged at least one cell in 95 percent of shuffles. The bar was raised to 90 percent.
- The leave-one-out comparator raises chance flag rates again. With owners shuffled, the method flags 1.3 cells below and 1.1 above on average (observed: 2 and 2), and at least one cell in 92 percent of shuffles. The watch list is therefore weak evidence by itself. The full rule proposes a slot change in 13 percent of shuffles (observed: none). That move-level rate is the safeguard.
- Of the 4 flags, 3 still hold without the colleague who helps them most, and 2 hold on the mature cohort (deals created by 2026-03-31).
- The shrinkage strength is not pinned down. The likelihood scan over k peaks at 10 and fits 5 to 20 when each rep is compared with colleagues. Compared with the whole segment it is flat from 10 upward.
- Sensitivity. The grid reruns the rule for 72 settings (shrinkage 5 to 60, bar 80 to 95 percent, minimum deals 10 to 16, with and without leave-one-out). Sofie Dahl in Retail Mid-Market is flagged in 69, Lucia Ferrer in Field Services Mid-Market in 51, Mateusz Krol in 48, Hugo Lambert in 28. Any slot change appears in 12 of 72.
- Stability. On the first three quarters (275 of 401 deals) the sunset flag covered Healthcare Mid-Market and Logistics Enterprise. Only Healthcare Mid-Market held for the full year.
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

121 tests, pytest, in `tests/`.

- Unit tests on small hand-made fixtures with hand-computed values: Beta probabilities, the mix adjustment, leave-one-out, the scorecard, each constraint, assignment, capacity, impact, the null test.
- Config tests: each setting (evidence bar, shrinkage, minimum deals, comparator) is changed on a fixture and the output must move.
- A test that a thin cell can never be part of a move.
- Regression tests that pin headline numbers on the committed data.
- Report and chart tests: the memo starts with the recommendation, has no em dash, every chart link resolves, heatmap outlines equal the watch list.

## Validation scorecard

`VALIDATION.md` compares the model with the planted behaviours, written after the model was committed.

| Result at the stated bar | Pairs |
|---|---|
| Recovered | 4 |
| Not enough evidence | 12 |
| Wrong | 0 |

16 planted rep-by-segment pairs (10 strong, 6 weak). All 4 flagged cells are planted effects in the flagged direction. Pooled, the strong pairs won 22.4 percent and the weak pairs 10.0 percent, so the effect is real but mostly invisible cell by cell. Healthcare Mid-Market, the weak segment, was recovered. For a true effect the model says "not enough evidence" rather than a wrong answer.

## Run it yourself

```
pip install pyyaml matplotlib pytest
python segment-coverage/run.py
python -m pytest segment-coverage/tests -q
python segment-coverage/validate.py
```

`run.py` rewrites `reports/` from `data/out/*.csv`. `validate.py` rewrites `VALIDATION.md`. The data files and `company/` are not modified.

| File | Purpose |
|---|---|
| `DESIGN.md` | The design page, with dated amendments |
| `config.yaml` | Every threshold |
| `segcov/` | The model: statistics, cells, scorecard, assignment, checks, null test, charts, reports |
| `reports/` | Memo, tables and charts, generated |
| `VALIDATION.md` | Comparison with the planted behaviours |
| `CHANGELOG.md` | Every change in order, including what broke |

Built with an AI coding assistant. The change log lists every change in order.
