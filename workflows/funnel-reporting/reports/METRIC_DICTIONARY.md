# Metric dictionary

Every figure in the weekly pack is produced by one function named here. Each metric has exactly one definition. Win rate exists in two named forms, by count and by value, and neither is ever called just "win rate". This file is generated from `metrics.yaml`.

## Opportunities created (`opportunities_created`)

| | |
|---|---|
| Definition | Number of new-business deals created in the period. |
| Population | Deals with cohort in_window and source inbound, outbound_sdr or partner. |
| Anchored on | created_date |
| Left out, and why | Expansion deals (sold to existing customers, no channel spend). Pre-window and legacy rows (survivors, no lost counterpart). |
| Unit | count |
| Owner | RevOps Lead |
| Function | `funnelpack.metrics.opportunities_created` |

## Pipeline created (`pipeline_created`)

| | |
|---|---|
| Definition | Annual recurring amount on the first stage-history row of the deals created in the period. |
| Population | Same as opportunities_created. |
| Anchored on | created_date |
| Left out, and why | Later revisions of the amount, so an old month never moves. Expansion deals. |
| Unit | EUR |
| Owner | VP Sales |
| Function | `funnelpack.metrics.pipeline_created` |

## Stage-to-stage conversion (`stage_conversion`)

| | |
|---|---|
| Definition | Deals that reached the next stage divided by deals that reached this stage. "Reached" is the highest stage ever recorded, so a skipped or repeated stage cannot push a figure past 100 percent. The last step is Negotiation to Closed Won. |
| Population | New-business deals in mature creation months only. |
| Anchored on | creation month (cohort) |
| Left out, and why | Immature creation months (the function refuses them). Closed Lost is an exit, not a stage. |
| Unit | share |
| Owner | Sales Manager |
| Function | `funnelpack.metrics.stage_conversion` |

## Win rate (by count) (`win_rate_count`)

| | |
|---|---|
| Definition | Won deals divided by all deals created in the cohort. A deal that is still open counts as not won. |
| Population | New-business deals in mature creation months only. |
| Anchored on | creation month (cohort) |
| Left out, and why | Immature creation months (the function refuses them). Expansion deals. Open deals are not removed from the denominator, so a stale open deal acts as a loss, as the company's 120-day rule would treat it. |
| Unit | share |
| Owner | VP Sales |
| Function | `funnelpack.metrics.win_rate_count` |

## Win rate (by value) (`win_rate_value`)

| | |
|---|---|
| Definition | Amount of won deals divided by amount of all deals created in the cohort. Amount is the latest amount on the deal. |
| Population | The same deals as win_rate_count. |
| Anchored on | creation month (cohort) |
| Left out, and why | As win_rate_count. Compare the two only on the same cohorts. |
| Unit | share |
| Owner | Head of Finance |
| Function | `funnelpack.metrics.win_rate_value` |

## Cohort won share by age (`cohort_won_share`)

| | |
|---|---|
| Definition | Deals created in a month that were won by the end of a later month, divided by deals created in that month. Not a win rate. It exists for the cohort table and for showing why an immature cohort looks poor. |
| Population | New-business deals of one creation month. |
| Anchored on | creation month and age in months |
| Left out, and why | Ages that have not happened yet (blank). |
| Unit | share |
| Owner | RevOps Lead |
| Function | `funnelpack.metrics.cohort_won_share` |

## Average deal size (`average_deal_size`)

| | |
|---|---|
| Definition | Mean annual recurring amount of won deals. |
| Population | New-business deals won in the period. |
| Anchored on | close_date |
| Left out, and why | Open and lost deals. Expansion deals. |
| Unit | EUR |
| Owner | Head of Finance |
| Function | `funnelpack.metrics.average_deal_size` |

## Sales cycle length (`sales_cycle_days`)

| | |
|---|---|
| Definition | Median days from creation to close of won deals. |
| Population | New-business deals won in the period. |
| Anchored on | close_date |
| Left out, and why | Open and lost deals. A median, because a few long deals dominate a mean. |
| Unit | days |
| Owner | Sales Manager |
| Function | `funnelpack.metrics.sales_cycle_days` |

## Pipeline coverage against quota (`pipeline_coverage`)

| | |
|---|---|
| Definition | Open pipeline with an expected close date in the next calendar quarter divided by one quarter of the annual quota. |
| Population | All open deals, every source and cohort, because every open deal competes for the same quota. |
| Anchored on | expected close date, as entered by the rep |
| Left out, and why | Nothing else. The quota file has no figures for next year, so this year's quota carries forward (an assumption). |
| Unit | ratio |
| Owner | VP Sales |
| Function | `funnelpack.metrics.pipeline_coverage` |

## Sales velocity (`sales_velocity`)

| | |
|---|---|
| Definition | Opportunities created per day, times win rate by count, times average deal size, divided by median cycle days. |
| Population | Opportunities, deal size and cycle from the period. Win rate from the pooled mature cohorts. |
| Anchored on | mixed (created_date, close_date, creation month) |
| Left out, and why | Mixes date anchors, so it has no change call of its own. Its inputs each have one. |
| Unit | EUR per day |
| Owner | RevOps Lead |
| Function | `funnelpack.metrics.sales_velocity` |

## Source mix (`source_mix`)

| | |
|---|---|
| Definition | Share of opportunities created by source. |
| Population | Same as opportunities_created. |
| Anchored on | created_date |
| Left out, and why | Expansion, which is not a channel. |
| Unit | share |
| Owner | Marketing Lead |
| Function | `funnelpack.metrics.source_mix` |

## Cost per opportunity (`cost_per_opportunity`)

| | |
|---|---|
| Definition | Channel spend divided by opportunities created from that source, over the same months. |
| Population | Mature creation months where the source has exactly one valid spend row. |
| Anchored on | creation month |
| Left out, and why | Months with a missing, repeated-with-different-value, negative or non-numeric spend row. Sales and SDR pay, tools and overhead are not in the spend file, so this is channel cost and not fully loaded acquisition cost. |
| Unit | EUR |
| Owner | Marketing Lead |
| Function | `funnelpack.metrics.cost_per_opportunity` |

## Cost per won deal (`cost_per_won_deal`)

| | |
|---|---|
| Definition | The same spend divided by deals won from those creation months. |
| Population | As cost_per_opportunity, mature months only so wins are not still arriving. |
| Anchored on | creation month |
| Left out, and why | As cost_per_opportunity, including the channel-only scope. Marked thin below 10 won deals. |
| Unit | EUR |
| Owner | Head of Finance |
| Function | `funnelpack.metrics.cost_per_won_deal` |

## Payback months (`payback_months`)

| | |
|---|---|
| Definition | Cost per won deal divided by the monthly gross profit of an average won deal (average annual amount over 12, times the gross margin in config.yaml). |
| Population | As cost_per_won_deal. |
| Anchored on | creation month |
| Left out, and why | Expansion and churn, and any cost not in the spend file, so payback is shorter than a fully loaded figure would be. The gross margin is an assumption for decision. |
| Unit | months |
| Owner | Head of Finance |
| Function | `funnelpack.metrics.payback_months` |

## Maturity age (`maturity_age_days`)

| | |
|---|---|
| Definition | The 90th percentile of days from creation to close over resolved new-business deals. A creation month is mature when its last day plus this age is on or before the as-of date. |
| Population | Resolved (won or lost) new-business deals. |
| Anchored on | created_date to close_date |
| Left out, and why | Open deals. They are missing from the sample, so the age is biased low. |
| Unit | days |
| Owner | RevOps Lead |
| Function | `funnelpack.metrics.maturity_age_days` |

## Time in stage (`time_in_stage_days`)

| | |
|---|---|
| Definition | Median days spent in a stage over completed passes, from the stage history. |
| Population | New-business deals in mature creation months. |
| Anchored on | stage change timestamps |
| Left out, and why | A pass still in progress. |
| Unit | days |
| Owner | Sales Manager |
| Function | `funnelpack.metrics.time_in_stage_days` |

## Skipped and backward stage moves (`stage_moves_out_of_order`)

| | |
|---|---|
| Definition | Moves that skip a stage, go back, or repeat the same stage, counted from the stage history and shown in the funnel. |
| Population | New-business deals in mature creation months. |
| Anchored on | stage change timestamps |
| Left out, and why | Moves to Closed Lost, which can leave from any stage. |
| Unit | count |
| Owner | RevOps Lead |
| Function | `funnelpack.metrics.stage_moves_out_of_order` |

