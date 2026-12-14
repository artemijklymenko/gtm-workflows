# Change log

One entry per piece or fix, in order.

## 1. Design page
Wrote DESIGN.md before any code. First draft had bands at 65 / 45.

## 2. Loader and health components (pieces a and b)
Added the loader, config.yaml, and `health.py` with the six components, the weighted score, bands, confidence, reasons and the silent decline flag.
- Tests: 30 unit tests on hand-made fixtures, including missing survey (score lies between survey=0 and survey=100), the quiet decline case (green band but flagged), and a no-lookahead test (rows after the scored month do not change the result).
- Learned: with the first-draft cut points (65 / 45) only 8% of customer-months were red and 15% amber. DESIGN.md said about one in six. Cut points were moved to 70 / 55 (13.5% red, 14.7% amber) by looking at the spread of scores only. Churn outcomes were not used. DESIGN.md was updated to match.
- Annotation, 2026-11-30: the claim "using the spread of scores only" and "churn outcomes were not used" is withdrawn. It cannot be verified, because the first results were seen before the cut points were moved. See entry R4. The entry above is left as it was written.
- Learned: the monthly usage trend value is very noisy (range -45% to +125%), so each value is capped at +/-15% before averaging.

## 3. Backtest (piece c) and the onboarding fix
Added `backtest.py`: band one, two and three months before each churn or downgrade and before each renewal, lead time (earliest red month in the six months before the event), a usage-share-only baseline with alert volume matched to the composite, and an AUC (chance an event customer scores lower than a non-event customer).
- Tests: hand-computed hit rates, lead time, false-alarm rate, AUC, baseline matching, and a no-lookahead test (bad months after the scored month do not change the band).
- What broke: the first heatmap and at-risk list showed a EUR 166k customer in red with two months of history. Looking at the largest customers showed that every new customer ramps from about 30% usage share to about 75% over three to four months. A raw usage score turns every new customer red. It also pulls the "earlier level" down, so the silent decline check could never fire for a customer that ramped and then slid.
- Fix: onboarding rule (usage share and trend left out in the first 3 months after contract start; silent decline reference uses only post-onboarding months). This was found from looking at the data, not from churn outcomes. Churned and downgraded customers were all past month 12 of their contract, so the rule did not change who is an event.
- What broke in the comparison: the first baseline had no onboarding rule, so it looked much worse than it should (hit rate at one month 27% red, AUC 0.74). That was unfair. The baseline now gets the same rule. Its AUC is 0.90 against 0.95 for the composite. The composite still wins, by less.
- Band shares after the fix: 11% red, 7% amber, 82% green of customer-months. Cut points were not changed again.
- Heatmap (piece d, part 1) and at-risk list code added in the same commit.

## 4. Request priority and solution roll-up (piece e)
Added `priority.py` (two lenses, roll-up with revenue counted once per customer per solution, mix, recommendation) and `pipeline.py` (one call that builds every table).
- Tests: 12 on tiny fixtures with hand-computed values: retention rises with risk while expansion falls, silent decline weight, effort divisor, eligibility (churned and Declined out), revenue once per customer per solution (EUR 150,000, not 200,000), totals across solutions not additive, mix, recommendation, and a popular low-value request not outranking one valuable customer.
- What broke: in the first real run "Custom branding themes" (effort 1, average value score 2.0, 10 customers) came fifth for "build now" only because dividing by effort 1 lifts it and the top-5 rule always fills five slots. Fix: a value floor in config (`min_value_score` 2.5). Below it a solution is "Backlog" however cheap. This follows the design page's risk "a popular low-value request crowding the list". It was added before the answer key was opened.
- Learned: expansion scores are 5 to 50 times larger than retention scores because most revenue is healthy. That is why each lens is scaled to its own best solution before mixing.

## 5. Charts, reports and run command (pieces f and g)
Added the bubble chart (one bubble per solution), the stage funnel, a request-count grid, `reports.py`, and `run.py`. Reports are written to `reports/`, charts to `reports/charts/`.
- Tests: 6 regression tests pin headline numbers from the committed data (131 customers, 16 at-risk, backtest hits 15/12/9, AUC 0.955 and 0.896, 183 ranked requests, top solutions by lens).
- What broke: the first bubble chart put 15 text labels on top of overlapping bubbles and was unreadable. Fix: solution ids inside the bubbles and a key on the right. A second bug: the legend bubbles were drawn at the wrong size (point area used as diameter).
- What broke: the first report draft said "every churn and downgrade happened at a contract renewal date" before it was checked. One of 15 (C0024) did not. The report now computes the count.
- Reworded the "decline" reason: "Only EUR 339,888 behind it" read oddly for two large customers. It now says "Thin demand".
- Learned: "build now" has 4 entries, not 5, because the value floor and the decline floor remove solutions before the top-5 rule applies.

## 6. Validation and README
Read `data/PLANTED_PATTERNS.md` after the build was committed and wrote VALIDATION.md and README.md. No code or config was changed between the last build commit and the validation commit (the git diff shows only VALIDATION.md). The key was already in the repository, so "read only afterwards" cannot be proven from the history.
- Learned from the key: the silent decline flag never fired for a customer who was not already red, and the EUR 50,000 floor sits above the start of the top ARR quarter (EUR 40,128). An experiment with a EUR 40,000 floor (not committed) flags one more amber customer, C0052, and no green customer. The floor stays at 50,000 and is listed as a decision.
- Learned from the key: revenue at risk per solution leaves out churned customers, which understates Offline mobile mode (20% shown against 61% of requests from at-risk customers).

# Changes after the independent review

An independent review of the finished build led to the fixes below. Each is one commit. Numbers come from a run after that fix.

## R1. The backtest is no longer presented as proof
- Added a "Why this is easier than real life" paragraph to HEALTH_REPORT.md and the README (planted signals, 16-customer survivor group, expect fewer catches and more false alarms). The score ranges in it are computed in code.
- Removed the general claim "Health turns red months before customers leave" and "Leavers turn red months before they go". The heatmap title is now computed: "In this data, 15 of 15 customers that left or downgraded were red the month before".
- Added alert volume next to the hit rate (before: not shown). Now: 8.6 red customers per month on average (highest 19), 2.8 new reds per month (highest 9), 27 of 131 customers ever red, of which 15 ended in a churn or downgrade, 2 renewed and 10 are still open. 36 of 103 red customer-months (35%) were followed by a churn or downgrade within three months. Hit rates are unchanged (15/15, 12/14, 9/13).

## R2. The at-risk list separates open alerts from history
- Added a status column: open (renewal still ahead), already downgraded, renewed and red again. The list leads with open alerts.
- Before: one list of 16 red customers sorted by ARR, with two renewed and four already downgraded mixed in. Now: 10 open, 2 renewed and red again, 4 already downgraded. The report headline says "only 10 are open alerts".
- "Renewed" means a renewal date has passed since contract start. It does not say whether the customer was red before or after that renewal.
- Tests: new tests/test_atrisk.py on a seven-customer fixture. The regression test now pins 10 / 2 / 4.

## R3. "Too new to score"
- New state: a customer inside the onboarding window, or with data for under 50% of the total weight (`health.too_new.min_weight_available`), gets no band. It is left out of band counts, listed in its own table with what is known so far, and drawn as a hatched N cell in the heatmap. In the priority lenses it carries retention weight 0 (no evidence of risk) and expansion weight 0.5 (not called healthy yet); this is a choice and an open decision.
- Before: 97 green, 7 amber, 16 red of 120. Now: 74 green, 6 amber, 15 red, 25 too new to score. The red customer that left is C0124, a customer in its first month (EUR 8,554) that one low survey and a late invoice had turned red. 25 customers are in the window; none is excluded by the weight rule alone, because the onboarding rule already drops usage weight to 40% or less.
- Backtest: event hit rates unchanged (15 of 15, 12 of 14, 9 of 13), AUC unchanged (0.955 and 0.896). The usage-only baseline is matched to the composite on non-too-new rows, so its cut points moved (red below 60% usage, was 61%) and its hits are now 14, 10, 4 (were 14, 11, 6). Red customer-months fell from 103 to 99. One renewed customer was too new to score one month before its renewal, so the renewed false-alarm rate is now 1 of 15 (was 1 of 16).
- Side effect, reported not hidden: with new customers no longer counted as healthy or at risk, the retention lens is now led by Customer SMS notifications (was Offline mobile mode) and ERP connector (3 customers) enters the top 5 "build now" list, which becomes 5 entries instead of 4. This shows the fragility of the top-N rule; fix 8 replaces it.
- Tests: two-component onboarding customer gets no band; one late invoice cannot turn an onboarding customer red; the weight threshold works after onboarding; a settled customer still gets a band; too-new weights in the lenses.

## R4. Band cut points, stated honestly
- Kept 70 / 55 (no re-tuning). Removed "never from churn outcomes" from DESIGN.md, README.md and the report caveat. The text now says the cut points were first 65 / 45, were changed once after first results, and are not a clean out-of-sample setting. The CHANGELOG entry 2 and the other pre-review entries are left as written.
- Added a generated sensitivity table (60 / 40, 65 / 45, 70 / 55, 75 / 60). Events red at 1 / 2 / 3 months before: 60/40 gives 15, 8, 2; 65/45 gives 15, 8, 6; 70/55 gives 15, 12, 9; 75/60 gives 15, 14, 10 (of 15, 14, 13). Renewed customers wrongly red at 1 / 2 / 3 months: 0, 0, 0; 0, 0, 1; 1, 2, 1; 2, 2, 1. Robust: the one-month result (15 of 15 under every setting). Moves: two and three months. 70 / 55 is not the best of the four at two and three months (75 / 60 catches more); higher cut points catch more and raise more false alarms.
- "About one customer-month in seven is red" replaced by the measured shares: 14.7% of banded customer-months (99 of 673) and 10.4% of all 955. In the first run 13.5% of months were red, so the old sentence was true then and stopped being true after the onboarding rule; it is true again only for months that have a band.
- DESIGN.md now describes a clean procedure (a rule fixed in advance such as the number of red accounts one CSM can work, or calibrate on the first half of the window and test on the second) and lists it as an open decision.

## R5. A fair baseline, and an honest answer on the composite
- Added a second baseline, usage share plus trend (the composite's own weights for those two components, rescaled). Both baselines are matched to the composite on alert volume on the same rows (customer-months that have a band), with cut points computed only from months up to the month being scored (expanding window). The old baseline used cut points from all months, which was a lookahead.
- Hits, red 1 / 2 / 3 months before (of 15 / 14 / 13): composite 15, 12, 9. Usage alone 14, 10, 3 (was 14, 10, 4 with the lookahead cut points). Usage plus trend 15, 14, 6. False alarms on renewed customers (of 15, 15, 13): composite 1, 2, 1; usage alone 1, 1, 1; usage plus trend 1, 1, 2.
- Realised red customer-months: composite 99, usage alone 97, usage plus trend 106 of 673. A no-lookahead cut cannot match month by month exactly; usage plus trend had 7 more alarms.
- AUC with a 95% bootstrap interval (1000 resamples of customers, fixed seed): composite 0.955 (0.928 to 0.979), usage alone 0.896 (0.836 to 0.946), usage plus trend 0.939 (0.901 to 0.969). Composite minus usage plus trend: +0.016 (-0.001 to +0.036), which includes zero.
- The "Yes" verdict was replaced by text generated from these numbers. The reviewer's finding is confirmed: the fairer baseline ties or beats the composite at one and two months, the composite's edge at three months is 3 customers (9 against 6 of 13), and the AUC difference is not distinguishable from zero. The composite's value on this data is earlier warning at three months from invoices and executive silence, on a very small sample.
- Tests: baseline volume matching on the same rows, too-new rows left out, no lookahead (later months do not change earlier baseline bands), usage plus trend weights, bootstrap reproducibility, cut point sensitivity.

## R6. What counts as "already built", and who is still waiting
- New rule in config: a solution is released only if at least `min_built_requests` (2) requests are at stage Built. Sold never counts. Exactly one Built request gives "Verify release status". The old rule was "any request Built or Sold".
- Customers whose own request is Built or Sold are removed from "customers still waiting" and from the demand scores for that solution, and shown in an "Already have it" column. Requests ranked: 170 of 220 (was 183); 13 more left out because the customer already has the solution.
- Recommendations before: sell what is built = Payroll export, SMS notifications, Single sign-on, Custom report builder, Multi-language mobile app, Skills and certification tracking (6). After: sell = SMS notifications (5 requests at Built) and Single sign-on (4). Verify release status = Payroll export, Skills and certification tracking, Multi-language mobile app, Custom report builder (one Built request each). Four of the six "sell" calls rested on one Built request; the reviewer said three of six, and the run counts four with exactly one Built request.  Waiting customers: SMS 11 (was 15), Single sign-on 10 (was 14), Payroll export 26 (was 27).
- Build now list unchanged from fix 3 (five entries, includes ERP connector). Retention lens leader is Offline mobile mode again (21,938 against 19,056 for SMS notifications).
- Tests: Sold alone never counts, one Built request is "verify", two is released, threshold read from config, customer with own Built or Sold request removed from waiting and from the scores.

## R7. Never auto-decline in three cases
- A solution under the decline line is now labelled "Validate with the account owner", with the reason, if (a) a request for it is Committed, (b) a requesting customer holds at least `decline_large_customer_arr_eur` (100,000 EUR, a typed figure and an open decision), or (c) its mix is within `decline_margin` (0.05) of the decline line.
- Before: Decline = Fleet telematics, Time-off calendar sync, Booking portal (3). After: Decline = none; Validate = Fleet telematics (a requesting customer holds EUR 332,880), Time-off calendar sync (a requesting customer holds EUR 167,908, and that customer is too new to score), Booking portal (a request is already Committed, as the reviewer found).
- Tests: one each for Committed, large customer (at and below the threshold), near the line (inside and outside the margin), plain low-demand still declined, and the roll-up fields.

## R8. A hurdle and a budget replace "top N"
- Build now = mix at least `priority_hurdle_mix` (0.15) AND value score at least `min_value_score` (2.5, now stated as a deliberate second gate) AND inside `effort_budget` (12 effort points), taken in mix order, stopping at the first that does not fit. Clears both hurdles but not the budget: "Next". `build_top_n` is removed. The 0.15 and 12 are typed choices and open decisions.
- Before (fix 7 run): build now = Offline mobile mode, Shift swap marketplace, Route optimisation, Overtime and labour-law alerts, ERP connector (5, 18 effort points). After: build now = Offline mobile mode, Shift swap marketplace, Route optimisation (4 + 3 + 5 = 12 points); next = Overtime and labour-law alerts (mix 0.18); ERP connector (mix 0.14, a Committed request exists) falls to backlog, 0.01 under the hurdle.
- Sensitivity table (12 settings, one choice changed at a time): Shift swap marketplace is build now in 12 of 12. Offline mobile mode and Route optimisation in 11 of 12 (Offline mobile mode drops out under expansion only; Route optimisation drops to next at a budget of 8). Overtime and labour-law alerts in 3 of 12 (budget 15 and 20, and expansion only). So only one of three build-now calls is robust to these choices.
- Two modelling limits are stated in the report: effort is an ordinal 1 to 5 scale used as a ratio, and "value to the company" may already reflect customer size, so revenue can count twice in the expansion lens.
- Tests: hurdle, value gate, budget order and stopping rule, empty build-now allowed, sensitivity changes one choice at a time.

## R9. The silent decline flag, redefined (POST-VALIDATION change)
This change was made after the independent review and with knowledge of the answer key. It is not a blind result.
- Reason: the design said the check was for "high-revenue customers", but the build used a typed EUR 50,000 floor that was never derived from the data. The definition now follows the design's wording: a large account is in the top quarter of customers under contract by revenue, computed from the data each month (`silent_decline.top_share` 0.25, no typed amount). The 12% fall and six months of history are unchanged.
- The old floor never caught anyone the score had not already caught. The key showed that C0003, C0045 and C0052 sat below it (the top quarter started at EUR 40,128 in 2026-11).
- Before: flagged at some point 3 customers (C0007, C0017, C0018); flagged now 1 (C0007), already red. After: flagged at some point 6 (C0003, C0007, C0017, C0018, C0045, C0052); flagged now 4 (C0003, C0007, C0045, C0052), of which 1 was not already red: C0052 (Marlow Stores, EUR 44,939, amber since August). The at-risk list grows from 15 to 16.
- False alarms cannot be measured on this data: no flagged customer has yet reached a renewal date after being flagged (two churned, four renew in 2027). The report says it will fire on rollouts that settle and on seasonal dips.
- Labelled "second opinion for large accounts" in reports and charts. VALIDATION.md lists this as a post-validation change.
- Tests: threshold is the top quarter; only the top quarter is checked and the threshold moves with the data; regression pins the four flagged customers and that only C0052 was not red.

## R10. Requests from customers who already left
- Added per-solution columns: requests from churned customers, how many were still Open, Qualified or Committed when the customer left, churned customers, booked ARR of those customers (once per customer per solution), and the share of all requests that came from customers lost or at risk (churned, downgraded, red now or second opinion flagged). Shown in a new table in SOLUTION_PRIORITY.md and in the retention discussion. They are evidence, not part of any score.
- Offline mobile mode: 6 of its 18 requests came from 5 churned customers with EUR 224,575 booked ARR, 5 of the 6 still open when the customer left. 61% of its requests came from customers lost or at risk, against 20% across all requests (the key's definition gives the same 61%). Before: the report showed only 18% at risk (current customers) for this solution.
- Next largest: Route optimisation 3 requests from 3 churned customers (EUR 179,784), Single sign-on 1 customer with EUR 103,421, Fleet telematics 1 request from that same EUR 103,421 customer.
- Tests: churned requests and booked ARR counted once per customer, open count, lost-or-at-risk share, ranking unchanged.

## R11. Tests the reviewer found missing
- Added assertions for: the at-risk list honours the second opinion flag (a green flagged customer is listed, a green unflagged one is not) and never lists a churned customer; revenue at risk includes flagged customers and they get the 0.6 retention weight; churned customers are excluded from the ranking, the customer count and the scores; the history function filters out future rows (and sorts); the built rule (added in R6).
- Test count: 94 (was 89 before this fix, 61 at the start of the review).

## R12. Charts
All four PNGs were opened before and after the changes and checked by eye.
- Bubble chart: size and shape legends moved out of the plot into a key panel on the right, drawn in points so legend circles have room and no text overlaps them; key lines are no longer truncated and nothing touches the colour bar; overlapping squares and diamonds are moved apart sideways (y, the value score, stays exact); small bubbles carry their id beside them. Diamonds mark "verify release status". Title computed from the data.
- Heatmap: legend words now match the colours (healthy, watch, at risk, with score ranges and the letters kept); full customer names with ids, no cut names (the figure is wider); too-new cells hatched with N; footnote says rows were chosen (15 of 15 leavers shown, 45 rows of 131 customers); title states what this data shows.
- Request grid: title now computed from the data ("17 of 25 grid cells", was a fixed "25"); text colour chosen by contrast on each cell.
- Stage chart: renamed from stage_funnel.png to stage_bars.png because it is a stacked bar, not a funnel; every segment is labelled, each bar has a total, and each stage has its own hatch pattern as well as its colour.
- Not fixed: none known. The heatmap is long (45 rows) by design.

## R13. Docs honesty and tidy-up
- Replaced "blind" and "answer key opened only after the build" (README, VALIDATION.md, entry 6) with wording that can be checked: the analysis was written without consulting the key; this cannot be proven from the git history because the key was already in the repository; no code or config changed between the last pre-validation commit (ae7a601) and the validation commit (241f7b5, which added only VALIDATION.md); later changes are listed as post-validation (R9) or review fixes.
- DESIGN.md: header now says it was edited after it was first written; a dated Amendments section lists every later change, including the two made during the build (cut points 65/45 to 70/55, onboarding rule); "11 churn events" corrected to 15 events (11 churned, 4 downgraded); mermaid labels with colons, commas, slashes or parentheses are quoted; Open decisions list rewritten.
- Revenue non-additivity is now stated under every table that shows revenue per solution (recommendation, both lens tables, churned-customer table).
- Restored the alert volume table, which fix 5 had dropped by accident; a regression test now checks that the reports keep the sections the review asked for.
- Dead code removed: `alert_levels`, `is_flagged`, the unused `any_alert` fields, the unused `health_now` parameter of `eligible_requests`, `band_counts`, `effort_offsets`, `quantile`, `baseline_band_fn`, and the config options `build_top_n`, `built_stages` and `min_arr_eur`.
- README rewritten (about 130 lines) from the real findings, in neutral voice.
- Tests: 95 passed.

## R14. Consistency pass (documents against current code and numbers)
Numbers come from a run after the fixes.
- VALIDATION.md is now written by `run.py` (`health_priority/validation.py`), so its numbers cannot go stale. Before, it still called the four thin solutions "Decline" (none is declined now), gave a false-alarm figure of 6% (now 7%, 1 of 15), gave 33 requests from 27 customers for Payroll export (now 32 from 26 after the "already has it" rule), said the large-account flag fired for one customer (now 4 now, 6 at some point), and set the composite at three months (69%) against "usage alone" with a 46% figure that belongs to usage plus trend (usage alone is 23%). The section on what changed after the answer key was read is kept. A regression test compares the committed file with the generated text.
- Entry 2 above carries an annotation withdrawing the "spread of scores only" claim.
- README and DESIGN workflow diagrams: "validate with the account owner" is no longer shown as a decline, outcomes are separate nodes, and the stage write-back is marked as planned, not built (no code writes stages back). Labels with colons, commas, slashes or parentheses are quoted.
- README: tuning `config.yaml` keeps the unit tests passing. Three regression tests pin headline numbers and fail on any weight change, by design; they are updated on purpose when a setting changes.
- Large account for the second opinion check now uses current ARR (booked ARR only for churned customers, which have no current ARR), the same revenue as the at-risk list and both lenses. Flagged set before and after: the same. Now: C0003, C0007, C0045, C0052. At some point: C0003, C0007, C0017, C0018, C0045, C0052. The threshold in 2026-11 stays EUR 40,128. No number in the documents changed. Test: `scoring_revenue` uses current ARR for a downgraded customer.
- "What is left out" in SOLUTION_PRIORITY.md is a table in a fixed order (Declined, Sold, churned customer, already has it); each request is counted once and the rows add up to 220. Before, it showed 0 Sold because the "already has it" check ran first, and Declined was 14 against 15 in the stage chart because one declined request of a churned customer was counted under churned. Now: Declined 15, Sold 6, churned 16 (was 19), already has it 13 (was 17), ranked 170. The ranked set is unchanged. Tests: the breakdown sums to the total on a fixture and on the real data, and the stage counts equal the chart's.
- DESIGN.md section 5 now lists Sold among the stages left out of the demand scores, as the config does.
- New watch list in HEALTH_REPORT.md after the open alerts: amber customers that are scored, have a renewal ahead and are not already on the at-risk list, sorted by ARR, with the reasons for amber and the points above the red line. Now 5 customers, EUR 165,076 ARR. Test on a small fixture.
- Heatmap: a one-line note under the title says the data is synthetic with strong planted signals and a real version should catch fewer.
- "For Artem" phrasing replaced by "open decision" or "owner to confirm".
- Tests: 101 passed.

## R15. README restructured for a first-time reader (2026-12-06)
- What moved: the README now opens with what the build does for a revenue team, then the workflow diagram, then a short "Limits" block, then five findings in plain words. A one-line limits summary sits above the diagram so the main limits are within the first 30 lines. The old "Status" section became the "Limits" block (data, no CRM, small samples, review history) and the answer-key sentence was replaced by a link to `VALIDATION.md` and to the top-level README. The closing line "Built with an AI coding assistant..." was removed, because it now appears once in the top-level README.
- What was reworded: "AUC" and "ARR" are now explained in a few words where they first appear lower down, and the long paragraph on the second-opinion check was split in two. No text was dropped.
- Doc tests: none pins the README, so none changed.
- No number, result, rule, config value or generated file changed.

## Company rename
Renamed the invented company; the earlier name turned out to belong to a real business.

## R16. README accuracy pass after the restructure (2026-12-06)
- Reworded: "A simpler score does almost as well" is replaced by the counts at each horizon, from `VALIDATION.md` and `reports/HEALTH_REPORT.md`: on this data usage plus trend matched the full score at one month (15 against 15 of 15), caught more at two months (14 against 12 of 14) and fewer at three (6 against 9 of 13).
- Restored in Limits: the answer-file bullet (the first analysis was written without consulting the answer file, which cannot be proven from the git history). The sentence about the independent review moved below "What it found".
- Moved: "Limits" (5 bullets) now sits above the diagram. The "Limits in short" line is gone. The last Limits bullet links the glossary.
- Doc tests: new file `tests/test_docs.py` (2 tests, so the suite is 103 and the README says so) pins the page pattern (no "Limits in short" line, "## Limits" with 3 to 5 bullets inside the first 30 lines and above the diagram, glossary link last, opener with no figures, at most 6 findings) and the three-horizon comparison. Entry R15 said no doc test pinned the README; that is still true of the older tests, and these are new.
- No number, rule, config value or generated file changed.

## R17. Final accuracy pass (2026-12-06)
- Added to "What it found", after the simpler-score comparison: the full score's two-month and three-month counts move with where the red and amber cut points are set (8 to 14 of 14 and 2 to 10 of 13 across the four settings in `reports/HEALTH_REPORT.md`), and those cut points were moved after the first results were seen (entry R4).
- No test changed. No number, rule, config value or generated file changed.

## R18. Open request from a customer with no current health result (2026-12-14)
- Fixed: the run stopped with `KeyError: 'C0022'` in `priority.rollup` when a customer under contract had a ranked request but no health result for the as-of month (the latest month row missing, no health rows at all, or rows that stop early). Reproduced on temporary copies of the input for all three cases. Churned customers were never affected: their requests are left out as "churned customer".
- Behaviour: the request stays in the ranking, because the customer is still under contract and the demand is real. It takes the too-new weights (retention 0, expansion 0.5, the same rule as a customer too new to score). `reports/SOLUTION_PRIORITY.md` then names the customers and the number of requests under "What is left out". The line appears only when such a request exists, and the existing "Stale inputs" check in the health report still lists the customer.
- Tests: `tests/test_stale_requests.py` (three input cases, the weights, the other reports, churned customers, and the committed data). No number or generated file changed on the unmodified data.
