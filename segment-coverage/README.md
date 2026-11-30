# Segment performance and coverage model

## Summary

This build answers three planning questions a VP Sales and a CEO ask once or twice a year: which account executives (AEs) should cover which segments, which segments are not earning their coverage, and what that does to capacity and hiring.
It makes coverage calls on performance data without over-reading small samples. Rates are pulled toward the segment average, every number carries an evidence label, and a change is recommended only when the evidence clears a stated bar.
On the synthetic data the default recommendation is that no rep moves this cycle. It recommends a cut-back (not a closure) of one segment, lists the flagged rep-by-segment cells on a watch list with the counter-evidence next to each, and offers one optional line for managers.

## Status

- The company, Nethbrook, is fictional. The data is synthetic, generated with behaviours planted on purpose.
- This is a planning model that runs once on a CSV export. It is not a live system and it claims no real-world result.
- The model was written without consulting the answer key (`data/PLANTED_PATTERNS.md`). That cannot be proven from the git history, because the key was already in the repository when the build started. `config.yaml` did not change between the validation commit and the end of the first build; every later change is in the change log. `VALIDATION.md` compares the model with the key.
- Written to be Python 3.12-compatible (run here on 3.13). Standard library plus PyYAML, matplotlib and pytest.

## Workflow

```mermaid
flowchart TD
  A[Closed deals and open pipeline] --> B[Rep-by-segment table with evidence strength]
  B --> C[Mix-adjusted, shrunk rates]
  C --> D[Segment scorecard and sunset test]
  C --> E[Proposed coverage map under constraints]
  D --> E
  E --> F[Capacity and hiring view]
  E --> G[Expected impact with a range]
  E --> H[Stability check: first three quarters only]
  F --> I[Decision memo]
  G --> I
  H --> I
  I --> J[Review with the two sales managers]
  J --> K[CRM changes: owner fields, routing rules, quotas]
```

## Measures and evidence method

All thresholds live in `config.yaml`.

| Item | Rule |
|---|---|
| Deals that count | New business (inbound, SDR outbound, partner) created in the window and closed by 2026-11-30: 401 deals, 60 won. Pre-window deals are excluded because the lost ones are missing. Expansion is excluded from rates. |
| Win rate | Wins over closed deals in the cell. |
| Mix adjustment | Wins are scaled to what the rep would have won at the segment's average source mix. Cost: source effects are estimated company-wide, not per segment. |
| Shrunk win rate | The rate is blended with the segment rate as if 15 average deals were added. A cell with 15 deals is half rep, half segment. |
| Interval and probability | From the same blend: an exact Beta interval and the probability that the rep is better or worse than the segment's other reps (leave-one-out comparator). |
| Cycle ratio | Time in each stage against the typical time for that stage, size band and source. |
| Evidence label | Strong: 25 or more closed deals. Moderate: 12 to 24. Thin: under 12. |
| Bar for a flag | At least 12 closed deals and 90 percent probability. A flag goes on the watch list; it does not move anyone. |
| Sunset candidate | Probability of 80 percent or more that the segment is below the rate its source mix predicts, and bookings per coverage slot under 60 percent of the company figure. |
| Constraints | 2 to 3 segments per AE, at least 2 AEs per kept segment, no AE on all three largest segments, manager teams within 2 slots of each other, at most 6 slot changes. |

## Charts

Heatmap of shrunk win rate by AE and segment. Deal counts are printed in each cell and thin cells are pale and hatched. Only 4 of 27 cells rest on 25 or more closed deals.

![Heatmap of shrunk win rate](reports/charts/heatmap_shrunk_win_rate.png)

Current coverage. The default recommendation changes no rep assignment.

![Current versus proposed coverage](reports/charts/coverage_current_vs_proposed.png)

## Recommendation

1. No rep moves this cycle. 4 cells are flagged as leads and none is acted on. The exchange an earlier version proposed came from the rule structure and its constraints.
2. Healthcare Mid-Market is the only sunset candidate: 1 win in 28 closed deals and 4 percent of company bookings per slot. The model recommends cutting it from 3 AEs to 2, not closing it. The anomaly is inbound conversion (0 of 14 won, about 3 expected); outbound won 1 of 13, above the company outbound rate, so pausing outbound is not supported.
3. Watch list: Sofie Dahl in Retail Mid-Market (above), Lucia Ferrer in Field Services Mid-Market (above), Mateusz Krol in Field Services Mid-Market (below), Hugo Lambert in Retail Mid-Market (below), each shown with the same person's other cells. Shuffling owners flags at least one cell in 92 percent of runs, so these are leads.
4. Optional, for managers: the two removal-side findings, with replacement candidates chosen by managers. No relocation satisfies the constraints on its own.
5. No hiring call. The capacity view is descriptive: capacity is calibrated on each AE's own load in the same year, so the model cannot say whether to hire.

The memo is `reports/COVERAGE_MEMO.md`. The detail is in `reports/PERFORMANCE_TABLES.md`.

## Design decisions and why

- Shrinkage over raw rates. The median cell has 13 closed deals and 1 win. A raw rate there is mostly noise. Shrinking costs some power and removes most false calls.
- A stated bar, not a ranking. The model does not sort AEs and reassign. A cell that clears the bar goes on a watch list with its counter-evidence; it does not move anyone.
- Evidence labels next to every number. A reader can see a 39 percent raw rate rests on 23 deals, and a 40 percent raw rate rests on 5.
- Moves limited to six slot changes. Each move costs relationships and ramp time.
- Alternatives to a sunset, costed from what covering AEs booked. A segment can be cut to the minimum for a kept segment or closed.
- No solver. The constraints are few and a greedy rule can be explained to the managers line by line.
- Everything is generated by one command, so the memo cannot drift from the numbers.

## What broke, and how it was found

Findings from the build and the validation. The change log has the full list.

- The first assignment rule found no valid move. A stronger AE was already at three segments and the weaker AE would have been left with one. The exchange step fixed it.
- The first evidence bar was too loose (first method: normal approximation, whole-segment comparator). A permutation test (shuffle deal owners within each segment, which removes any rep effect) showed that at an 80 percent bar the rule flagged about 3 cells by chance and at least one cell in 95 percent of shuffles. At 90 percent it flags 0.7 below and 0.15 above on average (200 shuffles) against 2 and 1 observed. The bar was raised before the answer key was opened.
- The starved-segment test used EUR pipeline and flagged a small-deal segment as starved. It now uses the share of deals created.
- Stability. On the first three quarters (275 deals) the sunset flag covered Healthcare Mid-Market and Logistics Enterprise. Only Healthcare Mid-Market held in the full year; Logistics Enterprise became a watch segment. (An earlier version of this README and of change log entry 5 named Retail Mid-Market as well. That was wrong and is annotated.)
- Sensitivity. The grid reruns the flagging rule for 72 combinations of shrinkage strength, evidence bar, minimum deals and comparator. Sofie Dahl in Retail Mid-Market is flagged in 69 of 72, Lucia Ferrer in Field Services Mid-Market in 51, Mateusz Krol in 48, Hugo Lambert in 28. The full rule proposes any slot change in 12 of 72 settings.
- The validation found two weaknesses. The "inferred" evidence tier assumes skill carries across segments, and in the planted data it does not. The segment test compared raw win rates and called Logistics Enterprise weak partly because of its cold-outbound mix. The second was fixed after validation and logged as such. The first stays, labelled, and is a decision for Artem.

## What was cut

- An optimisation solver. A greedy rule is easier to explain and the constraints are few.
- Machine learning. 401 closed deals cannot support it, and nobody could defend its output to a sales manager.
- Account-level territory balancing. It is a different project and would hide the AE-by-segment question.
- A rep-level skill model pooled across segments. The inferred tier (adding an AE to a segment on the strength of a rep-level record) was switched off and removed after an independent review: the record rested on one cell.

## Tests

105 tests, pytest, in `tests/`.

- Unit tests on tiny hand-made fixtures with hand-computed values: the shrunk rate, the Wilson interval, the mix adjustment, the cycle ratio, the scorecard, each constraint, the assignment (swap, exchange, outright drop, change limit), capacity and load, the impact estimate.
- A test that a thin cell can never trigger a move, on its own or as a replacement.
- Regression tests that pin headline numbers on the committed data: 401 closed deals, cell counts by label, no rep moves, Healthcare Mid-Market as the only sunset candidate, no hiring field in the capacity view.
- Report tests: the memo starts with the recommendation, contains no em dash, and every chart link resolves.

## Validation scorecard

`VALIDATION.md` compares the model with the planted behaviours, written after the model was committed.

| Result at the stated bar | Pairs |
|---|---|
| Recovered | 4 |
| Not enough evidence | 12 |
| Wrong | 0 |

16 planted rep-by-segment pairs (10 strong, 6 weak). All 4 cells the model flagged are planted effects in the flagged direction. 6 of the 12 missed pairs have under 12 closed deals. Pooled, the strong pairs won 22.4 percent and the weak pairs 10.0 percent, so the effect is real but mostly invisible cell by cell. The weak segment, Healthcare Mid-Market, was recovered. The model says "not enough evidence" for a true effect rather than stating a wrong one, which is the intended behaviour.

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
| `DESIGN.md` | The design page, written before the code |
| `config.yaml` | Every threshold |
| `segcov/` | The model: loader, statistics, cells, scorecard, assignment, capacity, impact, stability, null test, charts, reports |
| `reports/` | Memo, tables and charts, generated |
| `VALIDATION.md` | Comparison with the planted behaviours |
| `CHANGELOG.md` | Every change in order, including what broke |

Built with an AI coding assistant. The change log lists every change in order.
