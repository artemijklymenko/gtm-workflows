# Validation against the answer key

Written after the build was committed (commit "Add evaluation set, report, demo, regression tests and examples"). `data/PLANTED_PATTERNS.md` was opened only then. No weight, threshold or prompt was tuned to the key. The one later change to the rubric was a leak fix requested by an independent review (see "Post-validation changes"). The additions are `validation_power.py` (a simulation helper) and its tests.

## What was planted for account fit
Section 7 of the answer key lists two account-fit effects, both on the odds of winning:

| Attribute | Planted odds multiplier |
|---|---|
| Tooling: spreadsheets | 1.2 |
| Tooling: legacy scheduling software | 1.1 |
| Tooling: none | 0.9 |
| Tooling: in-house tool | 0.85 |
| Tooling: competitor tool | 0.75 |
| Hiring field staff: yes | 1.3 |

Field workers, number of sites, field-worker share, company size within segment and country have no planted effect on winning. The key itself says: "Effects of this size are small next to the other patterns in about 400 closed deals." Other planted effects (source, rep by segment, slippage, stalls, a weak segment) also move win rates and act as noise here.

## Planted versus derived (rubric from the 200 pre-cut-off deals)

| Attribute value | Planted direction and size | Derived points | Verdict |
|---|---|---|---|
| Tooling: spreadsheets | up, small (1.2) | +3 | direction right |
| Tooling: competitor tool | down, moderate (0.75) | -5 | direction right |
| Tooling: legacy scheduling software | slightly up (1.1) | -11 (2 wins vs 5.45 expected) | wrong direction, and the largest number in the rubric |
| Tooling: none | slightly down (0.9) | 0 (effect too small) | consistent |
| Tooling: in-house tool | slightly down (0.85) | 0 (guard: only 18 deals) | guard held; its raw 6 wins vs 1.95 expected points the wrong way |
| Hiring field staff: yes | up (1.3) | 0 (effect too small: 8 wins vs 7.46 expected) | missed |
| Field workers, sites, field-worker share | none | 6 nonzero values of +4 to -4 | spurious |
| Company size within segment | none | low +2, mid -3 | spurious, small (after the size cut points were computed from training accounts only; before that all were 0) |

In total 8 of the rubric's 11 nonzero point values sit on attributes with no planted effect.

So of the three attribute values with a planted effect and enough data to score, two had the right sign and one had the wrong sign by a wide margin. The hiring effect was not recovered.

On all 401 closed deals (diagnostic only; the shipped rubric does not use it), wins against expected wins at segment rate were: spreadsheets 12 vs 15.0 (ratio 0.80), competitor tool 11 vs 12.5 (0.88), legacy 14 vs 14.9 (0.94), in-house 12 vs 6.1 (1.97), hiring yes 17 vs 22.0 (0.77). Adjusting for segment and source together gives similar ratios (spreadsheets 0.80, hiring yes 0.83, in-house 1.69). The planted effects do not show up in this sample, and some point the other way.

## Is the observed result consistent with effects this size?
`validation_power.py` redraws every outcome 2000 times with the planted multipliers applied, keeping each segment's observed win rate (seed 11; output below is from that run).

A perfect scorer that knows the planted multipliers, on the 201 later deals (its tier A has 72 deals, tier C 71):
- mean AUC 0.582 (5th to 95th percentile 0.492 to 0.674);
- mean A-minus-C gap +7.9 points (5th to 95th percentile -1.6 to +17.9);
- tier A beat tier C with z above 1.96 in 27% of runs;
- its AUC was below 0.5 in 6% of runs.

The observed results are rubric AUC 0.45 (interval 0.36 to 0.56) and A-minus-C -2.6 points. Both are below the perfect scorer's 5th percentile (AUC 0.49, gap -1.6 points). A rubric with no real signal would be expected to land near 0.50 and 0, so the point estimate is a little worse than no signal, though the rubric's own wide interval includes 0.5 and zero. The result is inconclusive, with the point estimate unfavourable. The segment-only baseline's AUC of 0.59 is close to the perfect scorer's mean of 0.582. That is a coincidence of this sample, not a sign that segment explains more than account fit.

Noise in deriving the rubric (200 training deals, planted effects present, 2000 runs):
- spreadsheets: points between -4 and +9 (5th to 95th percentile); positive in 66% of runs, negative in 13%;
- competitor tool: -13 to +3; negative in 71%;
- legacy: -6 to +7; a result at or below -11 occurred in 0.9% of runs;
- hiring yes: -4 to +8; positive in 62%, negative in 13%;
- in-house tool: always 0, because training never has 25 deals with it.

Findings:
1. Even a perfect scorer would show a gap that is often inside the noise at this size. The planted effects are too small to recover reliably from about 200 training deals and test on 200 more. That is a real finding about fit scoring on a few hundred deals.
2. The rubric's -11 for legacy software is unlikely under the planted truth (0.9% of runs). It may be a rare draw, or the real data may carry more noise than the simulation, which includes only the planted fit effects and not source, rep, slippage and stalls. This cannot be settled from one dataset.
3. The observed rubric result (AUC 0.45) is below what a perfect scorer would usually get, which is consistent with the rubric also fitting noise (it cannot prove it). Eight of eleven nonzero point values are on attributes that carry no planted signal.
4. The segment-only baseline had the higher AUC on later deals (paired difference, segment-only AUC minus rubric AUC, so positive means segment-only is higher: +0.14, 95% interval +0.01 to +0.26; the baseline was picked after seeing the rubric result, and its own AUC interval includes 0.5). Segment effects are large and planted in several places, so this fits.

## Win rate shift between the periods
Training deals (closed before 2026-07-01): 23 won of 200, 11.5%. Later deals: 37 won of 201, 18.4%. The overall rate is higher later. AUC and the tier A versus tier C comparison are made inside the later period and do not depend on its overall rate, so the shift does not affect them. Any step that used an expected number of wins carried over from training would be affected. The code has no such step. Expected wins are computed inside the training deals only, to set points, and the within-segment check in the report uses the later deals' own segment rates. The segment-only baseline carries training segment win rates over, but only as a ranking score, which a uniform shift does not change. The shift itself is not explained here.

## What this does and does not say about the design
- The design choices held up: the segment-adjusted derivation did not simply re-learn segment, the small-sample guard stopped the in-house tool from getting points, the time split exposed the in-sample optimism, and the report states the null result.
- The weakness is the amount of data. With 60 wins in all, a rubric with six attributes and about 25 values has too many free numbers.
- Not done, because it would be tuning to the answer key: dropping the attributes with no planted effect, raising or lowering the guard, or changing the cut-off date. If the owner wants a simpler rubric (tooling and hiring only), that is a decision to make and re-test, and it would be logged here as a post-validation change.

## Post-validation changes
Review fix 5 (not tuning to the key): the size-in-segment cut points had been computed from every account, including accounts first seen after the cut-off. They now use accounts in the training deals only. The rubric was re-derived. Changes: tier A cut-off 2 to 1; size within segment now has +2 and -3 (was all 0); later-deal results moved from tier A 14.0% (7/50) and tier C 18.5% (15/81), AUC 0.46 (0.36 to 0.57), gap -4.5, to tier A 15.0% (9/60) and tier C 17.6% (15/85), AUC 0.45 (0.36 to 0.56), gap -2.6. Tooling and hiring points did not change, and the `validation_power.py` output below is identical before and after. Added earlier: `validation_power.py`, `tests/test_validation_helpers.py`.

## Raw output of `python validation_power.py`
```
ORACLE on 201 later deals (tier A n=72, C n=71), 2000 simulations
  mean AUC 0.582 (5th-95th pct 0.492-0.674)
  mean A-minus-C gap +7.9 pp (5th-95th pct -1.6 to +17.9)
  share of runs where A beats C with z>1.96: 27%
  share of runs where the oracle AUC is below 0.5: 6%
RUBRIC RE-DERIVED on 200 training deals, 2000 simulations, points per value
  current_tooling=spreadsheets: mean +2.9, 5th-95th pct -4 to +9, positive 66%, negative 13%, zero 20%
  current_tooling=legacy_scheduling_software: mean +0.8, 5th-95th pct -6 to +7, positive 47%, negative 26%, zero 27%
  current_tooling=none: mean -1.2, 5th-95th pct -9 to +5, positive 28%, negative 43%, zero 29%
  current_tooling=in_house_tool: mean +0.0, 5th-95th pct +0 to +0, positive 0%, negative 0%, zero 100%
  current_tooling=competitor_tool: mean -4.2, 5th-95th pct -13 to +3, positive 12%, negative 71%, zero 18%
  hiring_field_staff=yes: mean +2.3, 5th-95th pct -4 to +8, positive 62%, negative 13%, zero 25%
  share of runs with legacy points <= -11 (as observed): 0.9%
OBSERVED on all closed deals (wins / expected wins at segment rate, n):
  current_tooling=competitor_tool: 11/12.46, n=86, ratio 0.88
  current_tooling=in_house_tool: 12/6.09, n=40, ratio 1.97
  current_tooling=legacy_scheduling_software: 14/14.9, n=97, ratio 0.94
  current_tooling=none: 11/11.54, n=77, ratio 0.95
  current_tooling=spreadsheets: 12/15.02, n=101, ratio 0.80
  hiring_field_staff=no: 43/38.02, n=253, ratio 1.13
  hiring_field_staff=yes: 17/21.98, n=148, ratio 0.77
```
