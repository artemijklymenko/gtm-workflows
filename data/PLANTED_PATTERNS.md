# Planted patterns

Each pattern below was put into the data on purpose, through a parameter in `generator_config.yaml`. This file gives the true parameter values, what the committed files show, and the test that checks it. A later analysis can compare its findings with this list.

"Observed" numbers come from the committed files in `out/`. Tests use looser thresholds than the planted values so that normal noise does not fail them. All win rates are for new-business deals created inside the window that have closed (about 400 deals) unless said otherwise.

Parameters are written as `config key: value`.

## 1. Slippage

Deals push their expected close date. Pushes cluster at quarter ends. Pushed deals win less often.

| Parameter | Value |
|---|---|
| `slippage.qe_window_days` | 28. An expected date in the last 28 days of a quarter can be pushed |
| `slippage.p_push_qe` | 0.85. Chance of a push when the date is in that window |
| `slippage.qe_shift_days` | 7 to 35 days after the next quarter starts |
| `slippage.p_push_base` | 0.04. Chance of a push at any other time |
| `slippage.max_pushes` | 4 |
| `win_model.odds_per_push` | 0.15. Odds of winning are multiplied by this for each real slip |
| `win_model.odds_per_late_push` | 0.5. Same for each catch-up push (the rep was too optimistic) |

Observed: 28 percent of closed deals show at least one push in the weekly snapshots. 55 percent of all pushes start from a date in the last 28 days of a quarter, against 32 percent if pushes were spread evenly. Pushed deals won 5.4 percent (111 deals). Never-pushed deals won 18.9 percent (285 deals).

How to find it: compare `expected_close_date` between consecutive Mondays in `deal_snapshots_weekly.csv`. A jump of 7 or more days is a push.

Tests: `test_a_meaningful_share_of_deals_slip`, `test_pushes_cluster_at_quarter_ends`, `test_pushed_deals_win_less_often`. Thresholds: pushed share between 20 and 60 percent; quarter-end share at least 15 points above the calendar share; pushed win rate at least 5 points below.

## 2. Rep forecast behaviour

Alina Rusu (R10) over-commits. Sofie Dahl (R07) sandbags.

| Parameter | Value |
|---|---|
| `forecast_behaviour.ae_profile` | R10 `over_committer`, R07 `sandbagger`, others `default` |
| Over-committer, Negotiation stage | Commit chance 0.92 if the deal will win, 0.90 if it will not (default reps: 0.78 and 0.20) |
| Over-committer, Proposal stage | Commit chance 0.45 / 0.45 (default 0.15 / 0.03) |
| Sandbagger, Negotiation stage | Commit chance 0.06 / 0.04. Best Case 0.35 / 0.30 |
| `forecast_behaviour.ae_estimate_factor` | R10 expects close dates at 62 to 80 percent of the true cycle (too early, so her dates get pushed). R07 at 120 to 145 percent (too late). Default reps 93 to 112 percent |

Observed: of the deals that were ever in Commit and have closed, R10 won 10 percent (59 deals). All other AEs won 69 percent (102 deals). At the Negotiation stage R10 puts 88 percent of snapshot rows in Commit. Other AEs range from 4 percent (R07) to 41 percent. Of R07's wins since 2025-12-01, 94 percent were never in Commit at any snapshot. For the other AEs it is 21 percent.

How to find it: for each AE, the share of Commit deals that win, and the share of wins that were never in Commit.

Tests: `test_over_committer_has_lower_commit_accuracy`, `test_over_committer_commits_more_late_stage_deals`, `test_sandbagger_wins_come_from_best_case_or_pipeline`.

Note: a Commit accuracy of 69 percent for the normal reps is lower than a well-run team would show. It is a side effect of drawing categories per stage. Do not read it as a target.

## 3. Stalled deals

Some deals sit in one stage far longer than normal and rarely close.

| Parameter | Value |
|---|---|
| `stall.rate` | 0.15 of new-business deals |
| `stall.multiplier` | The stalled stage takes 6 to 12 times its usual time |
| `stall.stage_weights` | Qualified 0.25, Solution Fit 0.30, Proposal 0.30, Negotiation 0.15 |
| `win_model.odds_per_late_push` | Stalled deals also get late pushes, because the rep did not plan for the stall |
| `win_model.stalled_odds` | 0.05. Odds of winning are multiplied by this |

Observed: 15 closed deals have a stage longer than five times its usual time (usual = stage median x size band x source factor). They won 6.7 percent. The other 386 won 15.3 percent. 37 of the 236 open deals on 2026-11-30 have sat in their current stage for more than five times the usual time.

Many stalled deals are still open at the end of the window, because they take so long. That is why the closed group is small.

Tests: `test_some_open_deals_sit_far_too_long_and_such_deals_rarely_close`. Thresholds: at least 8 flagged closed deals, win rate below 0.6 of the others, at least 10 open deals past five times the usual time.

## 4. Rep x segment fit

Every AE has a win multiplier (on the odds) and a cycle multiplier (on stage times) for every segment, including segments they do not cover. Values other than 1.0 are in `ae_skill.overrides`.

| AE | Segment | Win | Cycle | Covered? |
|---|---|---|---|---|
| R04 Jonas Weiler | Logistics MM | 2.5 | 0.75 | yes (strong) |
| R04 | Field Services MM | 2.0 | 0.8 | no (strong, overflow) |
| R05 Lucia Ferrer | Field Services MM | 2.5 | 0.75 | yes (strong) |
| R05 | Logistics Enterprise | 0.33 | 1.35 | yes (weak) |
| R05 | Healthcare MM | 2.0 | 0.85 | no (strong, overflow) |
| R06 Mateusz Krol | Field Services SMB | 2.5 | 0.75 | yes (strong) |
| R06 | Field Services MM | 0.33 | 1.35 | yes (weak) |
| R06 | Logistics MM | 0.33 | 1.35 | no (weak, overflow) |
| R07 Sofie Dahl | Retail MM | 2.0 | 0.8 | yes (strong) |
| R07 | Field Services SMB | 0.5 | 1.25 | yes (weak) |
| R08 Niamh Gallagher | Field Services MM | 2.5 | 0.75 | yes (strong) |
| R08 | Logistics MM | 0.33 | 1.35 | yes (weak) |
| R09 Pieter van Dalen | Logistics Enterprise | 2.5 | 0.75 | yes (strong) |
| R09 | Field Services SMB | 2.0 | 0.8 | no (strong, overflow) |
| R10 Alina Rusu | Retail MM | 1.8 | 0.85 | no (strong, overflow) |
| R11 Hugo Lambert | Retail MM | 0.33 | 1.35 | yes (weak) |

Other pairs are 1.0 or a mild value (see the config). `flow.overflow_share` is 0.10: that share of new deals goes to an AE from `flow.overflow_ae` who does not cover the segment. Observed overflow share: 11 percent.

The current assignment is not the best in three segments. Logistics Enterprise is covered by R04, R05 and R09, and R09 is the strong one (R05 is weak). Field Services MM is covered by R05, R06, R08 and R10, and R05 and R08 are strong (R06 is weak). Logistics MM is covered by R04, R08 and R11, and R04 is strong (R08 is weak). Overflow deals show the same effect from outside the assignment but are too few to test.

Observed: the six strong pairs won 23.3 percent (133 deals). The five weak pairs won 10.5 percent (95 deals). R05 and R06 in their strong segments (Field Services MM, Field Services SMB) won 28.3 percent (46 deals). In their weak segments (Logistics Enterprise, Field Services MM) they won 3.8 percent (26 deals). Median time in a finished stage, as a share of the usual time for that stage, size band and source: 0.72 for strong pairs, 1.34 for weak pairs.

Cells with one AE in one segment hold 7 to 30 closed deals. Single-cell win rates are noisy. For example R09 in Logistics Enterprise shows 7 percent on 14 deals in the committed data, below its planted strength. Pool pairs, as the tests do.

Tests: `test_strong_pairs_win_more_than_weak_pairs`, `test_strong_pairs_move_through_stages_faster_than_weak_pairs`, `test_the_best_rep_for_a_segment_is_not_always_the_one_assigned`, `test_one_ae_is_much_stronger_in_one_segment_than_another`, `test_some_deals_are_handled_by_an_ae_who_does_not_cover_the_segment`.

## 5. One weak segment

Healthcare Mid-Market gets little pipeline and wins rarely, while three of eight AEs carry it.

| Parameter | Value |
|---|---|
| `flow.segment_share` | Healthcare MM 0.05. Others 0.14 to 0.21. Equal share would be 0.167 |
| `win_model.base_win_rate` | Healthcare MM 0.03. Others 0.12 to 0.19. Source, rep and account-fit multipliers then move the real rates |
| Coverage | R07, R10 and R11 cover it (3 of 8 AEs, 3 of 20 coverage slots) |

Observed: 8.7 percent of new in-window deals are Healthcare MM (share is above the planted 5 percent because other segments run out of free accounts and skip deals). It won 3.6 percent (28 closed deals). All other segments won 15.8 percent.

Tests: `test_healthcare_mid_market_is_the_weak_segment`. Thresholds: share below 11 percent, at least 20 closed deals, win rate below half of the rest.

## 6. Source effects

Inbound converts better than cold outbound. Partner deals are larger and slower.

| Parameter | Value |
|---|---|
| `win_model.source_odds` | inbound 2.0, outbound_sdr 0.45, partner 1.1 |
| `stage_timing.loss_stage_weights` | Outbound deals die early (Discovery 0.30, Qualified 0.30). Inbound dies later (Solution Fit to Negotiation 0.25 each) |
| `stage_timing.source_factor` | inbound 0.85, outbound_sdr 1.10, partner 1.45, expansion 0.55 |
| `deal_config.partner_seat_multiplier` | 1.35. Partner deals have 35 percent more seats |

Observed: win rate inbound 23.8 percent (193 deals), outbound 5.0 percent (161), partner 12.8 percent (47). Share reaching Qualified: inbound 94 percent, outbound 74 percent, partner 89 percent. Median amount: inbound 20,544, outbound 24,000, partner 32,232. Median stage time against the table medians: inbound 0.73, outbound 1.03, partner 1.33.

Tests: `test_inbound_converts_better_than_outbound`, `test_partner_deals_are_larger_and_slower`.

## 7. Account fit (for AI account scoring)

Account attributes change the odds of winning, so a model can learn them.

| Parameter | Value |
|---|---|
| `win_model.fit_odds.tooling` | spreadsheets 1.2, legacy_scheduling_software 1.1, none 0.9, in_house_tool 0.85, competitor_tool 0.75 |
| `win_model.fit_odds.hiring_field_staff` | 1.3 if the account is hiring field staff |

No test checks this pattern. Effects of this size are small next to the other patterns in about 400 closed deals.

## 8. Customer health

Usage falls, invoices are paid late and tickets spike before churn or downgrade. A few high-ARR customers are at risk without any noise.

Each customer has a hidden profile: healthy, growing, loud at-risk or quiet at-risk. It is not written to any file.

| Parameter | Value |
|---|---|
| `customers.risk.loud_share_renewing_in_window` | 0.50 of customers whose contract renews inside the window are loud at-risk. 0.08 for the rest |
| `customers.outcome_at_renewal.loud_at_risk` | churn 0.65, downgrade 0.28 at renewal. Healthy: churn 0.03, downgrade 0.06 |
| `health.loud` | Usage falls to 40 to 55 percent of its normal level over the last 4 months before the event |
| `health.tickets` | Ticket rate x 3.5 in the last 3 months before the event |
| `health.late_days` | 70 percent of the last 4 months show 8 to 40 days late (normal: 12 percent show 1 to 6) |
| Executive contact | Loud customers get no executive contact in the last 5 months. Average gap for healthy customers is 75 days |
| Survey | Loud customers score about 5.0 in the last 5 months (normal 8.2) |
| `customers.risk.quiet_count` | 6. Drawn from the top quarter by ARR, renewing within 150 days after the window, with at least 270 days of history |
| `health.quiet` | Usage falls to 62 to 75 percent of normal over 6 months. Tickets x 0.8. Late days 3 to 12 in 20 percent of months. Only a kick-off executive contact. Survey scores stay near 7.4 |

Observed (customers that churned or downgraded, 13 with at least five months of data, against 14 customers that renewed in the window): usage drop (best three months minus last two) 0.34 against 0.07. Average days late over the last three months 18.6 against 0.6. Ticket spike (last three months against the customer's own earlier average) 3.0 against 1.0. Statuses: 116 active, 11 churned, 4 downgraded. A search for active top-quarter customers with usage falling by more than 12 points and no ticket spike or late payment finds 3 of the 6 planted quiet customers.

Only customers whose contract renews inside the window (and month-to-month customers) can churn. That is why events are few.

Tests: `test_usage_late_payment_and_tickets_move_before_churn_or_downgrade`, `test_a_few_high_arr_customers_are_quietly_at_risk`.

## 9. Solution demand

| Parameter | Value |
|---|---|
| `solution_requests.solutions[].popularity` | Payroll export 12, Route optimisation 10, SMS notifications 9, Single sign-on 7, Custom report builder 7, and so on down to ERP connector 0.3 |
| Every solution | The first 15 requests give each solution one request, so none has zero |
| Offline mobile mode | `popularity` 2.5 and `risk_skew` 18. At-risk customers are 18 times more likely to ask for it |
| Custom branding themes | `effort` 1, `value_to_us` 1, `popularity` 8. Cheap to build and low value, yet asked for a lot |
| `solution_requests.at_risk_weight` | 1.5. At-risk customers make 50 percent more requests overall |
| `value_to_us` | Solution value, plus 1 for customers in the top quarter by ARR |

Observed: Payroll export has 37 requests from 31 customers (2.7 million EUR of booked ARR). Route optimisation has 29 from 27. Four solutions (Customer self-service booking portal, Fleet telematics integration, ERP connector, Time-off calendar sync) have 3 or 4 customers each. 61 percent of Offline mobile mode requests come from at-risk customers, against 20 percent of all requests. Custom branding themes has effort 1, an average `value_to_us` of 1.4 and 16 requests.

At-risk here means churned, downgraded or usage falling by more than 10 points, which is what an analyst can see. A solution wanted mostly by at-risk customers looks cheaper to ignore by request count and more valuable once the ARR at risk is counted.

Tests: `test_some_solutions_are_wanted_by_many_customers_and_some_by_one_or_two`, `test_one_solution_is_wanted_mostly_by_at_risk_customers`, `test_one_solution_is_cheap_to_build_but_low_value`.

## 10. Quote exceptions

Most quotes are clean. A minority are not. Terms and discounts come from the deal. The counts below are fixed in config.

| Exception | How it is planted |
|---|---|
| Long payment terms (Net 45 or Net 60) | `deal_config.payment_terms_mix`. 15 of 150 quotes are Net 45 and 4 are Net 60 |
| 36-month term | `deal_config.contract_term_mix`. 3 quotes |
| 24-month term and month-to-month | 9 and 7 quotes |
| Deep discount (30 to 40 percent) | `deal_config.deep_discount_share` 0.08. 12 quotes |
| Missing payment terms | `quotes.missing_payment_terms_count` 6 |
| Extra quote-level discount (3 to 10 percent) | `quotes.quote_level_discount.count` 9 |
| Credit (negative recurring line, 1 to 2.5 percent of list) | `quotes.credit.count` 5 |

Quote annual list values split 64 / 62 / 24 across the three bands (up to 20,000; 20,001 to 75,000; above 75,000).

Tests: `test_quotes_have_realistic_exceptions`, `test_quote_annual_list_values_cover_three_bands`, `test_quote_line_maths`, `test_quote_totals_come_from_lines`.

## Seed sensitivity

The committed files use seed 20251201. All tests pass on it. The same parameters were also run on seeds 1 to 40 (not committed). On 26 of 40 seeds every test passes. The failures were all in a handful of small-sample tests: Healthcare MM sample size (4 seeds), the quiet at-risk search (4 seeds), the share of clean quotes (3 seeds), the Offline mobile mode share (2 seeds), single rep comparisons (2 seeds) and the many-or-few customers per solution check (1 seed). The headline patterns (slippage, rep forecast habits, stalled deals, source effects, churn signals) held on every seed. So a pattern that fails to show up in a small slice is normal. Slice by pooled groups, as the tests do.
