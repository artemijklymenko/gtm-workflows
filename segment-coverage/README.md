# Segment performance and coverage model

## Summary

This build answers three planning questions a VP Sales and a CEO ask once or twice a year: which account executives (AEs) should cover which segments, which segments are not earning their coverage, and what that does to capacity and hiring.
It makes coverage calls on performance data without over-reading small samples. Rates are pulled toward the segment average, every number carries an evidence label, and a change is recommended only when the evidence clears a stated bar.
On the synthetic data it recommends one trial exchange, a cut-back (not a closure) of one segment, and no hire. It leaves 18 of 20 coverage slots alone and says why.

## Status

- The company, Nethbrook, is fictional. The data is synthetic, generated with behaviours planted on purpose.
- This is a planning model that runs once on a CSV export. It is not a live system and it claims no real-world result.
- The model was built blind. The file that documents the planted behaviours was opened only after the model was built, tested and committed. `VALIDATION.md` compares the two.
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
| Interval and probability | From the same blend: a 95 percent interval and the probability that the rep is better or worse than the segment. |
| Cycle ratio | Time in each stage against the typical time for that stage, size band and source. |
| Evidence label | Strong: 25 or more closed deals. Moderate: 12 to 24. Thin: under 12. |
| Bar for a move | At least 12 closed deals and 90 percent probability. 95 percent when the AE has no history in the segment. |
| Sunset candidate | Probability of 80 percent or more that the segment is below the rate its source mix predicts, and bookings per coverage slot under 60 percent of the company figure. |
| Constraints | 2 to 3 segments per AE, at least 2 AEs per kept segment, no AE on all three largest segments, manager teams within 2 slots of each other, at most 6 slot changes. |

## Charts

Heatmap of shrunk win rate by AE and segment. Deal counts are printed in each cell and thin cells are pale and hatched. Only 4 of 27 cells rest on 25 or more closed deals.

![Heatmap of shrunk win rate](reports/charts/heatmap_shrunk_win_rate.png)

Current versus proposed coverage. The proposal makes 4 slot changes out of 20, all between two AEs.

![Current versus proposed coverage](reports/charts/coverage_current_vs_proposed.png)

## Recommendation

1. One exchange, as a trial: Mateusz Krol leaves Field Services Mid-Market (0 wins in 19 closed deals, 97 percent probability of being below the segment). Sofie Dahl takes it, and Mateusz Krol takes over Healthcare Mid-Market so both keep their segment counts.
2. Healthcare Mid-Market is the only sunset candidate: 1 win in 28 closed deals and 4 percent of company bookings per slot. The model recommends cutting it from 3 AEs to 2 and pausing outbound, not closing it. A full sunset would forgo about EUR 13,000 of observed bookings and wind down about EUR 586,000 of open pipeline.
3. 18 covered cells stay as they are. Hugo Lambert in Retail Mid-Market also clears the bar as below average, but no replacement clears it and dropping him would overload the segment, so it stays.
4. No hire. After the change no segment is short by half an AE. The largest gap is 0.13 AE in Logistics Mid-Market. Healthcare Mid-Market has spare capacity.
5. Expected effect: about EUR 46,000 a year more in new-business bookings, with an 80 percent range of minus EUR 30,000 to plus EUR 162,000. The range includes zero. This is an estimate under stated assumptions, not a promise.

The two-page memo is `reports/COVERAGE_MEMO.md`. The detail is in `reports/PERFORMANCE_TABLES.md`.

## Design decisions and why

- Shrinkage over raw rates. The median cell has 13 closed deals and 1 win. A raw rate there is mostly noise. Shrinking costs some power and removes most false calls.
- A stated bar, not a ranking. The model does not sort AEs and reassign. It changes a slot only when a cell clears the bar, and lists every other cell as "no change" with the reason.
- Evidence labels next to every number. A reader can see a 39 percent raw rate rests on 23 deals, and a 40 percent raw rate rests on 5.
- Moves limited to six slot changes. Each move costs relationships and ramp time.
- A paired exchange, not a free swap. Every AE must keep two or three segments. A strong AE who is already full hands one segment to the weak AE.
- Alternatives to a sunset, costed. A segment can be cut to two AEs, to inbound and partner only, or closed. The memo shows the bookings forgone for each.
- No solver. The constraints are few and a greedy rule can be explained to the managers line by line.
- Everything is generated by one command, so the memo cannot drift from the numbers.

## What broke, and how it was found

Findings from the build and the validation. The change log has the full list.

- The first assignment rule found no valid move. A stronger AE was already at three segments and the weaker AE would have been left with one. The exchange step fixed it.
- The evidence bar was too loose. A permutation test (shuffle deal owners within each segment, which removes any rep effect) showed that at an 80 percent bar the rule flagged about 3 cells by chance and at least one cell in 95 percent of shuffles. At 90 percent it flags 0.7 below and 0.15 above on average (200 shuffles) against 2 and 1 observed. The bar was raised before the answer key was opened.
- The starved-segment test used EUR pipeline and flagged a small-deal segment as starved. It now uses the share of deals created.
- Stability. On the first three quarters (275 deals) the rule proposed no changes, so the exchange is not stable. The sunset flag also covered Retail Mid-Market and Logistics Enterprise on three quarters. Only Healthcare Mid-Market held.
- Sensitivity. The exchange appears in 9 of 12 settings of shrinkage strength and bar. It disappears in 3 (strong shrinkage with a high bar). At the loosest setting (k = 5, 80 percent) the rule proposes 6 changes, which shows how much the bar matters.
- The validation found two weaknesses. The "inferred" evidence tier assumes skill carries across segments, and in the planted data it does not. The segment test compared raw win rates and called Logistics Enterprise weak partly because of its cold-outbound mix. The second was fixed after validation and logged as such. The first stays, labelled, and is a decision for Artem.

## What was cut

- An optimisation solver. A greedy rule is easier to explain and the constraints are few.
- Machine learning. 401 closed deals cannot support it, and nobody could defend its output to a sales manager.
- Account-level territory balancing. It is a different project and would hide the AE-by-segment question.
- A rep-level skill model pooled across segments. It appears only as the inferred tier.

## Tests

75 tests, pytest, in `tests/`.

- Unit tests on tiny hand-made fixtures with hand-computed values: the shrunk rate, the Wilson interval, the mix adjustment, the cycle ratio, the scorecard, each constraint, the assignment (swap, exchange, outright drop, change limit), capacity and load, the impact estimate.
- A test that a thin cell can never trigger a move, on its own or as a replacement.
- Regression tests that pin headline numbers on the committed data: 401 closed deals, cell counts by label, the four slot changes, Healthcare Mid-Market as the only sunset candidate, no hire.
- Report tests: the memo starts with the recommendation, contains no em dash, and every chart link resolves.

## Validation scorecard

`VALIDATION.md` compares the model with the planted behaviours, written after the model was committed.

| Result at the stated bar | Pairs |
|---|---|
| Recovered | 3 |
| Not enough evidence | 13 |
| Wrong | 0 |

16 planted rep-by-segment pairs (10 strong, 6 weak). All 3 cells the model flagged are planted effects in the flagged direction. 6 of the 13 missed pairs have under 12 closed deals. Pooled, the strong pairs won 22.4 percent and the weak pairs 10.0 percent, so the effect is real but mostly invisible cell by cell. The weak segment, Healthcare Mid-Market, was recovered. The model says "not enough evidence" for a true effect rather than stating a wrong one, which is the intended behaviour.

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
