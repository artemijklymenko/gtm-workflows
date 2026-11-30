# Segment performance and coverage model: design

Written before any code. Every threshold named here lives in `config.yaml`. Any change after the build is logged in `CHANGELOG.md`.

## 1. The problem in three lines
A VP Sales and a CEO ask once or twice a year: which AEs should cover which segments, which segments are not earning their coverage, and what that does to hiring.
One AE in one segment closes 7 to 30 deals a year, so a raw win rate is mostly noise. Reassigning territories on raw rates makes confident, wrong calls.
This model makes the call only where the evidence supports it, and says "keep and re-check next quarter" everywhere else.

## 2. The workflow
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

## 3. Measures
- **Which deals count.** `cohort = in_window` only. `pre_window` deals are survivors (lost deals before 2025-12-01 are missing), so they would inflate win rates. `legacy_customer` rows are single historic wins. Closed means won or lost. Open deals feed pipeline and capacity only.
- **New business versus expansion.** Win rate, cycle and mix use new business (`inbound`, `outbound_sdr`, `partner`). Expansion deals win far more often and would flatter whoever owns the installed base. Expansion bookings are reported separately.
- **Off-territory deals.** About 11 percent of deals sit with an AE who does not cover the segment. They count in that AE's cell for that segment. They are also the only direct evidence about an AE outside their current segments.
- **Win rate.** Wins divided by closed deals, new business, by close date inside the window.
- **Cycle ratio.** For each closed deal, time spent in each stage is compared with the median time in that stage for deals of the same size band (terciles of deal amount) and source. The ratio is actual days divided by typical days, summed over a rep's deals. 1.0 is typical. A rep working larger or slower deal types is compared with the same types.
- **Average deal size.** Mean amount of won new-business deals.
- **Bookings.** Sum of won amounts, new business, annual recurring EUR.
- **Pipeline generated.** Amount at creation of new-business deals created in the window (first stage-history row). The data has no AE-sourced flag, so this is pipeline created in the cell, not pipeline the AE created. The memo says so.
- **Mix adjustment.** Inbound deals win far more often than SDR outbound. Each deal gets an expected win probability: segment win rate times a source factor (source rate divided by company rate), rescaled so a segment's expected wins equal its actual wins. A rep's wins are scaled by (deals times segment rate) divided by expected wins, so the rep is judged as if they had the segment's average mix. Cost: three source types over a 20-deal cell means the source factor is estimated company-wide, not per segment, and the adjustment adds estimation noise. It is reported next to the unadjusted rate so the effect is visible.

## 4. Evidence strength
**Shrunk win rate.** The rep's rate is blended with the segment's rate as if the segment had contributed `k` extra deals at its own average. With k = 15, a rep with 15 closed deals gets half rep, half segment. With 45 deals, three quarters rep. With 5 deals, a quarter rep. A sales leader reads it as "how much would you trust this rate if you had seen 15 more average deals".
**Interval.** The posterior from the same blend gives an interval and a probability that the rep's true rate is above (or below) the segment rate. Raw Wilson intervals are shown too.
**Label.** Strong: 25 or more closed deals in the cell. Moderate: 12 to 24. Thin: under 12.
**The bar for a move.** A cell needs at least 12 closed deals, and at least 80 percent probability that the rep is better (to be added) or worse (to be dropped) than the segment average after shrinkage. Moves into a segment where the AE has no direct history need rep-level evidence at 90 percent and are labelled "inferred". Anything below the bar is "keep and re-check next quarter". A thin cell can never trigger a move on its own (tested).

## 5. Segment scorecard and sunset rule
Per segment: pipeline share, coverage-slot share, shrunk win rate against the company, bookings, bookings per coverage slot, pipeline per slot, cycle ratio.
**Candidate for reduction** only if both hold: win rate is below the company rate with 80 percent probability, and bookings per slot are under 60 percent of the company figure.
**Starved, not bad:** low pipeline share but a win rate at or above company. The action is pipeline generation, not sunset.
**Alternatives, costed in plain terms:** (a) full sunset: bookings forgone equal the segment's bookings, all slots freed; (b) inbound and partner only: keep the bookings from those sources, stop SDR outbound; (c) fewer AEs (one instead of three): bookings retained scale with capacity left, the rest of the slots freed. Costs use observed bookings, not forecasts.
**Accounts and open deals:** open deals finish with their current owner. Customers stay with their CSM; expansion goes to a named AE. Prospects move to inbound routing or nurture. No account is orphaned.

## 6. Constraints on the proposed map
- Each AE covers 2 to 3 segments.
- Each kept segment has at least 2 AEs.
- No AE covers all three of the largest segments (by pipeline).
- Manager teams stay balanced: coverage slots per team differ by at most 2.
- Limit of 6 slot changes in total (one add or one drop is one change; a swap is two) and at most 2 changes per AE.

Assignment is a plain greedy rule, explainable step by step: (1) list drop candidates that clear the bar, strongest first; (2) for each, find the best replacement that clears the bar and satisfies the constraints; (3) apply the pair if every constraint still holds; (4) stop at the move limit. Everything else goes to the "no change: evidence too thin" list.

## 7. Expected impact
Next year's deal flow is assumed equal to the last twelve months' closed new-business count per segment, split evenly among the segment's AEs. Expected wins are computed under the current and proposed maps using shrunk rates. The range comes from 2,000 draws from each cell's posterior (same draw for both maps). Reported as the median difference and an 80 percent interval, in wins and EUR. Assumptions: flat deal flow, equal split of deals, a newly added AE performs at the segment average unless evidence says otherwise, no ramp loss. Not a promise.

## 8. Capacity and hiring
Capacity per AE is the 75th percentile of open new-business deals held in the weekly snapshots (a load already shown to be workable). It is split evenly across the segments the AE covers. Segment demand is average open new-business deals across the 52 weeks. Load above 110 percent is over-covered demand (under-covered supply), below 60 percent is spare capacity. A hire is suggested for a segment only if the shortfall is at least half an AE after the proposed map. Otherwise "no hire".

## 9. What breaks first, and how it is found
Small samples (shrinkage, labels). Deal mix (adjustment, compare raw and adjusted). A strong rep handed the best accounts (check account size and tier mix of the cell). A new rep still ramping (start dates in the table; cells for reps under 12 months flagged). Segment definitions shifting (size band checked against employee counts). Survivorship (pre-window excluded). A segment small because starved of pipeline (starved test). Right-censoring: closing by a cutoff favours fast deals (stability check names it). The stability run and the sensitivity grid are the tools that show which calls are fragile.

## 10. What was cut and why
An optimisation solver: the constraints are few and a greedy rule can be explained to managers line by line. Machine learning: 463 closed deals cannot support it and nobody could defend its output. Account-level territory balancing: it is a different project (account scoring, geography) and would hide the AE-by-segment question. Also cut: a rep-level skill model pooled across segments (used only as the "inferred" evidence tier).

## 11. Open decisions (owner to confirm)
Shrinkage strength (k = 15; the data fit 5 to 20). Labels 25 and 12. Evidence bar (95 percent, set by the false-flag rule in amendment 10) and minimum 12 closed deals. The leave-one-out comparator. Whether a rep-level record should ever count as evidence (none does now). The weak-segment action: cut to two AEs, or wait one more quarter. Sunset: 80 percent probability and 60 percent of company bookings per slot. Constraints in section 6, including the 6-change limit, which matter only for the optional line. What would settle each watch cell: about 12 more closed deals, judged on new deals only. Stability cutoff after the third window quarter. New business only for rates.

## Amendments after the build (details in CHANGELOG.md)
- Starved test uses the share of deals created, not EUR pipeline (entry 3).
- Capacity counts all open deals, including expansion (entry 4).
- Evidence bar raised from 80 to 90 percent (95 percent for an AE with no history in the segment) after a permutation null test (entry 5).
- Added: exchange step and outright drop in the assignment rule; a fourth alternative (reduce to two AEs); a null test.
- Segment win-rate test compares with the rate the segment's source mix predicts (entry 8, after validation).

## Amendments after the independent review (2026-11-30)
- Amendment 1 (Fix 1): the default output is "no rep moves this cycle". The inferred tier (a rep-level record used to add an AE to a segment with no history) and the knock-on exchange were removed. Rep-level records are shown for context only and must hold after the rep's best cell is removed. New default: no rep moves, the segment-level action, a watch list with counter-evidence and the closed deals still needed, and an optional line for managers. The relocation rule stays as a check that asks whether any relocation satisfies every constraint on its own. Slot arithmetic is stated as dropped, added and unchanged.
- Amendment 2 (Fix 2): probabilities use the exact Beta distribution (a small incomplete-beta routine, tested against hand-checked values and numerical integration), not a normal approximation. Each rep is compared with the segment's other reps (leave-one-out), not the whole segment. The null test runs the same method and adds move-level rates: any watch-list entry, any removal-side flag, any slot change from the full rule. Added a likelihood scan over the shrinkage strength (`reports/SHRINKAGE_NOTE.md`), a check that removes the colleague who helps a flag most, and a mature-cohort check (deals created on or before 2026-03-31). The closed sample excludes open deals and so leans toward faster deals; the memo states this once.
- Amendment 3 (Fix 3): the sensitivity grid is rebuilt on what still matters: shrinkage strength, evidence bar, minimum closed deals, and the comparator (72 settings). It reports how many settings flag each cell. The earlier grid did not vary the inferred bar although the text said it did; that tier no longer exists. `VALIDATION.md` is generated entirely from the run and the key's table; no sentence about a removed exchange is hand-written.
- Amendment 4 (Fix 4): "pause SDR outbound" removed. In Healthcare Mid-Market outbound won 1 of 13 (above the company outbound rate) and inbound won 0 of 14 where about 3 were expected, so the anomaly is inbound conversion. Loss reasons (`loss_reason`, unused before) are added as evidence on whether the segment is bad or starved. The alternatives table has two rows (full sunset; reduce to the minimum for a kept segment) and costs only bookings won by AEs who cover the segment; the one won deal was won by an AE who does not. Open pipeline is weighted by a win-rate range, not shown raw. Freed capacity points to the segments with the largest positive gap and stays a manager decision. Every euro figure for a watch segment states the number of won deals behind it.
- Amendment 5 (Fix 5): the hiring call is removed (section 8 above no longer applies). Capacity is calibrated on each AE's own load in the same year, so loads sit near 1 by construction, and a small deal counts the same as a large one. The capacity table stays as descriptive context, and the memo says what a hiring call would need. The impact estimate applies only to the optional line: point value and median with one sentence on why they differ, the 80 percent range, and what is not included. Flow uses closed deals only and is therefore understated.
- Amendment 6 (Fix 7): cut what no decision uses. The cycle ratio (stage-time comparison, size bands) and the average-deal-size shrinkage are removed from the code, tables and config; sections 3 and 4 above still describe them as originally designed. The Wilson interval (a second interval beside the Beta interval), the pass-through wrappers and two rows of the alternatives table are removed. The cell analysis and the relocation rule are split into named steps. Kept: a shrunk rate with an honest interval, a null test, one segment-level finding, the constraints, and a default of doing nothing without evidence.
- Amendment 7 (Fix 8, 2026-11-30): charts follow the new default. Evidence is a separate bar on the heatmap, flagged cells are outlined, the coverage chart shows no rep moves and one segment going from 3 AEs to 2, the scorecard states won deals beside every figure, and the impact chart covers the optional line only.
- Amendment 8 (Fix 9, 2026-11-30): the memo and README are rewritten around the default recommendation (five short items on the first screen, uncertainty stated once in the evidence section). The workflow diagram above is updated: no capacity and hiring box, no proposed map. Section 11 is renamed "Open decisions (owner to confirm)" and lists the choices the review left open. Sections 3, 4, 5, 8 and 9 still describe the first build in places (cycle ratio, inferred tier, hiring); amendments 1 to 7 override them.
- Amendment 9 (Fix 10A, 2026-11-30): the comparison treats both rates as uncertain. The rep's true rate comes from the rep's own deals blended with a prior. The other reps' pooled true rate comes from their deals plus 10 pseudo-deals at the company rate. The flag probability is the chance that the first is above (or below) the second, found by numerical integration over the two Beta distributions.
- Amendment 10 (Fix 10B, 2026-11-30, rule written before the selection run): the evidence bar is no longer chosen by judgement. Rule: the bar is the lowest of 0.80, 0.90, 0.95 and 0.975 at which shuffling deal owners within each segment (400 shuffles per seed, seeds 7 and 8, average of the two) flags no more than 0.5 cells per run on average, below plus above, among cells with at least 12 closed deals. That is at most one chance flag every two planning cycles. If no candidate meets the target the strictest is used and the memo says so. The rule is in `config.yaml` (`bar_selection`) and the result is recorded in `reports/PERFORMANCE_TABLES.md`. This replaces the earlier bar of 0.90, which was chosen after a first null test (changelog entry 5).
- Amendment 11 (Fix 10C, 2026-11-30): the weak-segment test counts the uncertainty in the rate that the segment's source mix predicts (standard error about 1.7 points). Healthcare Mid-Market stays a sunset candidate (93.8 percent against the 80 percent test). Logistics Enterprise falls to 79.7 percent and is no longer on the watch status.
- Amendment 12 (Fix 10D, 2026-11-30): probabilities are shown as ">99%" or "<1%", never 100 or 0 percent. The memo states the shuffle flag rate next to the watch list and says when the list is not distinguishable from chance. With the 95 percent bar chosen by amendment 10, the watch list holds one cell and the optional line is empty. One year of data supports a segment-level finding and no rep-level finding; the per-cell table is description only.

